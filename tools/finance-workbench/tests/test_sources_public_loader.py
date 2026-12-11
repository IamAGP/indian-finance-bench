"""Exercise the actual optional public harness loader, not a mocked Dataset."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'benchmark'))
from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError
from finance_workbench.sources import SourceBundle,SourceWorkbench
from test_sources_independent import inputs


def exported(root):
    task,metadata,_=inputs()
    sources=[]
    (root/'pages').mkdir()
    for doc,text in [('report.2025','Cash 100 and restricted cash 20.'),('unassigned','UNASSIGNED_SENTINEL_987')]:
        rows=[{'doc_id':doc,'page':1,'text':text}]
        raw=(json.dumps(rows[0])+'\n').encode()
        relative='pages/'+doc+'.jsonl';(root/relative).write_bytes(raw)
        sources.append({**metadata['report.2025'],'doc_id':doc,'pages_path':relative,
            'pages_sha256':hashlib.sha256(raw).hexdigest(),'retrieved_at':'2026-12-11T00:00:00Z',
            'rights_status':'Synthetic test fixture','redistribution_allowed':False,'terms_url':None})
    (root/'manifest.json').write_text(json.dumps({'schema_version':'0.1','snapshot_created_at':'2026-12-11T00:00:00Z',
        'export_kind':'local_agent_input','sources':sources}))
    (root/'tasks.jsonl').write_text(json.dumps(task)+'\n')
    (root/'data'/'gold').mkdir(parents=True)
    (root/'data'/'gold'/'dev.jsonl').write_text('PRIVATE_GOLD_SENTINEL_MUST_NOT_BE_READ')
    return task


class ActualPublicLoaderTests(unittest.TestCase):
    def test_actual_public_loader_never_reads_private_gold_and_scopes_tools(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);task=exported(root)
            original=Path.open
            reads=[]
            def guarded(path,*args,**kwargs):
                self.assertNotIn('gold',path.parts,'Public loader attempted private gold access')
                reads.append(str(path))
                return original(path,*args,**kwargs)
            with patch.object(Path,'open',new=guarded):
                b=SourceBundle.from_public_export(root,task['task_id'])
            self.assertTrue(reads)
            self.assertEqual(b.known_pages,frozenset({('report.2025',1)}))
            rt=SourceWorkbench(bundle=b)
            search=rt.call({'tool':'search_sources','arguments':{'query':'UNASSIGNED_SENTINEL_987'}})
            self.assertEqual(search['result']['total_hits'],0)
            blocked=rt.call({'tool':'read_document','arguments':{'doc_id':'unassigned','page':1}})
            self.assertFalse(blocked['ok'])
            self.assertNotIn('PRIVATE_GOLD_SENTINEL',json.dumps(rt.snapshot()))
            self.assertNotIn('UNASSIGNED_SENTINEL_987',json.dumps(b.briefing()))

    def test_drifted_extracted_page_bytes_are_rejected(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);task=exported(root)
            (root/'pages'/'report.2025.jsonl').write_text(json.dumps({'doc_id':'report.2025','page':1,'text':'Changed cash 999'})+'\n')
            with self.assertRaisesRegex(ValueError,'SHA256 drift'):
                SourceBundle.from_public_export(root,task['task_id'])

    def test_changed_publication_date_fails_journal_resume(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);task=exported(root);b=SourceBundle.from_public_export(root,task['task_id'])
            factory=lambda known_pages,limits:SourceWorkbench(known_pages,limits=limits,bundle=b)
            path=root/'run.sqlite';j=Journal(path,runtime_factory=factory);j.create('run1');j.close()
            manifest=json.loads((root/'manifest.json').read_text())
            manifest['sources'][0]['publication_date']='2026-05-20'
            (root/'manifest.json').write_text(json.dumps(manifest))
            changed=SourceBundle.from_public_export(root,task['task_id'])
            other=lambda known_pages,limits:SourceWorkbench(known_pages,limits=limits,bundle=changed)
            j=Journal(path,runtime_factory=other)
            try:
                with self.assertRaisesRegex(WorkbenchError,'context identity differs'):
                    j.snapshot('run1')
            finally:j.close()

    def test_public_task_with_extra_private_field_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);task=exported(root);task['gold']={'expected':80}
            (root/'tasks.jsonl').write_text(json.dumps(task)+'\n')
            with self.assertRaises(ValueError):SourceBundle.from_public_export(root,'audit_case')

if __name__=='__main__':unittest.main(verbosity=2)
