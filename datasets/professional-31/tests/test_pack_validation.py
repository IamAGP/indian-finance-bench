"""Standalone validation and tamper controls; no build, downloads or model calls."""
import json
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

DATASET = Path(__file__).resolve().parents[1]
REPO = DATASET.parents[1]


class StandaloneValidation(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.dataset = self.root / 'professional-31'
        shutil.copytree(DATASET, self.dataset, ignore=shutil.ignore_patterns('__pycache__'))
        self.site = self.root / 'installed-packages'
        self.site.mkdir()
        self.metadata = {}
        for package, distribution, version, source in [
            ('india_finance_bench', 'indian-finance-bench-core', '2.0.0rc1+jsonl20261211', REPO/'benchmark/india_finance_bench'),
            ('finance_workbench', 'ifb-professional-workbench', '0.1.0.dev0', REPO/'tools/finance-workbench/finance_workbench'),
        ]:
            if not source.is_dir():
                spec = importlib.util.find_spec(package)
                if spec is None or spec.origin is None:
                    raise RuntimeError('Tests require the source checkout or installed package: ' + package)
                source = Path(spec.origin).parent
            shutil.copytree(source, self.site/package, ignore=shutil.ignore_patterns('__pycache__'))
            info = self.site / (distribution.replace('-', '_') + '-' + version + '.dist-info')
            info.mkdir()
            metadata = info/'METADATA'
            metadata.write_text(f'Metadata-Version: 2.1\nName: {distribution}\nVersion: {version}\n')
            self.metadata[package] = metadata

    def run_validator(self, shadow=None):
        # -I excludes PYTHONPATH, cwd and user site. Only this isolated package installation is added.
        paths = [str(self.site)] if shadow is None else [str(shadow), str(self.site)]
        script = self.dataset/'validate_pack.py'
        code = ('import runpy,sys;'
                'sys.path=[p for p in sys.path if "site-packages" not in p and "dist-packages" not in p];'
                'sys.path[:0]=' + repr(paths) + ';'
                'sys.argv=' + repr([str(script), '--installed-core']) + ';'
                'runpy.run_path(' + repr(str(script)) + ',run_name="__main__")')
        return subprocess.run([sys.executable, '-I', '-c', code], cwd=self.root,
                              capture_output=True, text=True, timeout=30)

    def test_standalone_archive_uses_only_installed_packages(self):
        self.assertFalse((self.root/'tools').exists())
        self.assertFalse((self.root/'benchmark').exists())
        result = self.run_validator()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['tasks'], 31)

    def test_tampered_runtime_and_wrong_distribution_version_fail(self):
        runtime = self.site/'finance_workbench/runtime.py'
        original = runtime.read_bytes()
        runtime.write_bytes(original+b'\n# altered after installation\n')
        changed = self.run_validator()
        self.assertNotEqual(changed.returncode, 0)
        self.assertIn('Workbench implementation differs', changed.stderr)
        runtime.write_bytes(original)
        metadata = self.metadata['finance_workbench']
        metadata.write_text(metadata.read_text().replace('Version: 0.1.0.dev0', 'Version: 0.0.0'))
        wrong_version = self.run_validator()
        self.assertNotEqual(wrong_version.returncode, 0)
        self.assertIn('Installed distribution version differs: ifb-professional-workbench', wrong_version.stderr)

    def test_missing_distribution_and_shadow_module_fail(self):
        shadow = self.root/'shadow'
        shadow.mkdir()
        shutil.copytree(self.site/'finance_workbench', shadow/'finance_workbench')
        mismatch = self.run_validator(shadow)
        self.assertNotEqual(mismatch.returncode, 0)
        self.assertIn('does not belong to the installed distribution: finance_workbench', mismatch.stderr)
        shutil.rmtree(self.metadata['finance_workbench'].parent)
        missing = self.run_validator()
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn('Required installed distribution is missing: ifb-professional-workbench', missing.stderr)

    def test_source_checkout_mode_remains_available(self):
        if not (REPO/'benchmark/india_finance_bench').is_dir():
            self.skipTest('Source checkout mode is only applicable in a source checkout')
        result = subprocess.run([sys.executable, str(DATASET/'validate_pack.py')], cwd=self.root,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['numeric_anchors'], 141)


if __name__ == '__main__':
    unittest.main()
