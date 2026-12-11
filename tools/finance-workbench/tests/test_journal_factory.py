from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError
from finance_workbench.runtime import Workbench


class ScopedRuntime(Workbench):
    VERSION='test-source-workbench/1'
    def __init__(self, known_pages=(), *, limits=None, source_hash='source_a', adapter_hash='adapter_a'):
        super().__init__(known_pages,limits=limits)
        self.source_hash=source_hash;self.adapter_hash=adapter_hash
    def context_identity(self):
        return {'source_snapshot_sha256':self.source_hash,'adapter_implementation_sha256':self.adapter_hash}
    def _dispatch(self, tool, args):
        if tool=='source_fixture':return {'source_identity':self.source_hash}
        return super()._dispatch(tool,args)


def factory(source='source_a', adapter='adapter_a'):
    return lambda known_pages, limits: ScopedRuntime(known_pages,limits=limits,source_hash=source,adapter_hash=adapter)


class JournalFactoryTests(unittest.TestCase):
    def test_composed_runtime_persists_and_replays_with_same_context(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'run.sqlite'
            j=Journal(path,runtime_factory=factory());j.create('run1',known_pages=[('filing',1)])
            request={'tool':'source_fixture','arguments':{}}
            original=j.call('run1','call1',request);j.close()
            j=Journal(path,runtime_factory=factory())
            try:
                self.assertEqual(j.call('run1','call1',request),original)
                state=j.snapshot('run1')
                self.assertEqual(state['tool_environment'],'test-source-workbench/1')
                self.assertEqual(state['calls'],1)
                self.assertEqual(state['journal']['context_identity']['source_snapshot_sha256'],'source_a')
                self.assertTrue(j.call('run1','call2',{'tool':'write_artifact','arguments':{'artifact_id':'memo','format':'markdown','content':'saved'}})['ok'])
            finally:j.close()

    def test_source_adapter_and_class_changes_fail_closed(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'run.sqlite'
            j=Journal(path,runtime_factory=factory());j.create('run1');j.close()
            for changed in [factory(source='source_b'),factory(adapter='adapter_b'),Workbench]:
                j=Journal(path,runtime_factory=changed)
                try:
                    with self.assertRaises(WorkbenchError):j.snapshot('run1')
                    with self.assertRaises(WorkbenchError):j.call('run1','call1',{'tool':'list_workspace','arguments':{}})
                finally:j.close()
            j=Journal(path,runtime_factory=factory())
            try:self.assertEqual(j.snapshot('run1')['calls'],0)
            finally:j.close()

    def test_transport_rejection_replays_in_composed_runtime(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'run.sqlite';j=Journal(path,runtime_factory=factory());j.create('run1')
            r=j.reject_transport('run1','bad1','invalid JSON transport',b'{bad');j.close()
            j=Journal(path,runtime_factory=factory())
            try:
                self.assertEqual(j.reject_transport('run1','bad1','invalid JSON transport',b'{bad'),r)
                self.assertEqual(j.snapshot('run1')['calls'],1)
            finally:j.close()

if __name__=='__main__':unittest.main()
