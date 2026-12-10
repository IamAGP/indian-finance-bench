from pathlib import Path
import hashlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_records import verify, verify_checksums


class PublicRecordsTests(unittest.TestCase):
    def test_frozen_release(self):
        result = verify(Path(__file__).resolve().parents[1] / "datasets/depth6-60")
        self.assertEqual(result["tasks"], 60)
        self.assertEqual(result["answer_fields"], 226)
        self.assertEqual(result["numeric_derivations_recomputed"], 172)
        self.assertFalse(result["model_evaluation_performed"])

    def test_corruption_and_unlisted_files_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            f = root / "a.txt"
            f.write_text("original")
            (root / "SHA256SUMS").write_text(hashlib.sha256(f.read_bytes()).hexdigest() + "  a.txt\n")
            self.assertEqual(verify_checksums(root), 1)
            f.write_text("changed")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                verify_checksums(root)
            f.write_text("original")
            (root / "unlisted").write_text("extra")
            with self.assertRaisesRegex(ValueError, "every package file"):
                verify_checksums(root)

    def test_traversal_and_duplicate_paths_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "SHA256SUMS"
            manifest.write_text("0" * 64 + "  ../outside\n")
            with self.assertRaisesRegex(ValueError, "unsafe checksum path"):
                verify_checksums(root)
            f = root / "a.txt"
            f.write_text("x")
            entry = hashlib.sha256(f.read_bytes()).hexdigest() + "  a.txt\n"
            manifest.write_text(entry * 2)
            with self.assertRaisesRegex(ValueError, "duplicate checksum path"):
                verify_checksums(root)

    def test_nested_checksum_file_must_be_listed_and_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "extra" / "SHA256SUMS"
            nested.parent.mkdir()
            nested.write_text("nested payload")
            manifest = root / "SHA256SUMS"
            manifest.write_text("")
            with self.assertRaisesRegex(ValueError, "every package file"):
                verify_checksums(root)
            digest = hashlib.sha256(nested.read_bytes()).hexdigest()
            manifest.write_text(digest + "  extra/SHA256SUMS\n")
            self.assertEqual(verify_checksums(root), 1)
            nested.write_text("changed nested payload")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                verify_checksums(root)


if __name__ == "__main__":
    unittest.main()
