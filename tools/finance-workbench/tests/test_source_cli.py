import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from public_export_fixture import make_public_export

TOOLKIT=Path(__file__).resolve().parents[1]
BENCHMARK=TOOLKIT.parents[1]/'benchmark'
CITE=[{'doc_id':'filing.2025','page':1}]


def line(rid,tool,arguments):
    return (json.dumps({'request_id':rid,'request':{'tool':tool,'arguments':arguments}})+'\n').encode()


class SourceCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.export=self.root/'public';self.task=make_public_export(self.export)
        self.db=self.root/'runs.sqlite'
        self.env={**os.environ,'PYTHONPATH':os.pathsep.join([str(TOOLKIT),str(BENCHMARK)])}

    def tearDown(self):self.tmp.cleanup()

    def run_cli(self,args,raw=b'',env=None):
        return subprocess.run([sys.executable,'-m','finance_workbench',*map(str,args)],input=raw,
            capture_output=True,env=env or self.env,cwd=self.root)

    def args(self,resume=False):
        return ['--public-export',self.export,'--task-id',self.task['task_id'],'--journal',self.db,
                '--run-id','investigation','--resume' if resume else '--create']

    def test_catalog_and_briefing_have_source_context_without_creating_run(self):
        context=['--public-export',self.export,'--task-id',self.task['task_id']]
        cat=self.run_cli([*context,'--catalog']);self.assertEqual(cat.returncode,0,cat.stderr)
        self.assertEqual(len(json.loads(cat.stdout)),10)
        brief=self.run_cli([*context,'--briefing']);self.assertEqual(brief.returncode,0,brief.stderr)
        value=json.loads(brief.stdout)
        self.assertEqual(value['task']['task_id'],'cash_fixture')
        self.assertEqual(value['sources'][0]['publication_date'],'2025-05-20')
        self.assertEqual(len(value['source_snapshot_sha256']),64)
        self.assertFalse(self.db.exists())

    def test_paired_flags_and_exclusive_registry(self):
        registry=self.root/'pages.json';registry.write_text('[]')
        for args in [['--public-export',self.export],['--task-id','cash_fixture'],['--briefing'],
                     ['--public-export',self.export,'--task-id','cash_fixture','--evidence-pages',registry]]:
            result=self.run_cli(args)
            self.assertEqual(result.returncode,2);self.assertEqual(result.stdout,b'')
        self.assertFalse(self.db.exists())

    def test_real_public_loader_investigation_finish_persists_and_retries(self):
        numeric={'inputs':{'cash':{'value':'100','unit':'INR crore','kind':'reported','citations':CITE,'note':'Reported cash'},
                            'restricted':{'value':'20','unit':'INR crore','kind':'reported','citations':CITE,'note':'Reported deposits'}},
                 'formulas':{'available':{'expression':'cash-restricted','unit':'INR crore'}}}
        raw=line('search','search_sources',{'query':'cash'})+line('read','read_document',{'doc_id':'filing.2025','page':1})+line('calculate','calculate_model',numeric)
        first=self.run_cli(self.args(),raw);self.assertEqual(first.returncode,0,first.stderr)
        out=[json.loads(x) for x in first.stdout.splitlines()]
        self.assertTrue(all(x['response']['ok'] for x in out))
        amount=out[-1]['response']['result']['scenarios'][0]['results']['available']['decimal']
        self.assertEqual(amount,'80')
        finish={'answers':{'available':{'value':80,'unit':'INR crore','citations':CITE}},'workpaper_id':'workpaper','memo_id':'memo'}
        raw=line('workpaper','write_artifact',{'artifact_id':'workpaper','format':'json','content':{'formula':'100-20','result':amount}})
        raw+=line('memo','write_artifact',{'artifact_id':'memo','format':'markdown','content':'Available cash is INR80 crore, excluding the stated deposits.'})
        raw+=line('finish','finish',finish)
        receipt=self.root/'receipt.json'
        second=self.run_cli([*self.args(True),'--receipt',receipt],raw)
        self.assertEqual(second.returncode,0,second.stderr)
        state=json.loads(receipt.read_text())
        self.assertTrue(state['closed']);self.assertEqual(state['calls'],6)
        self.assertFalse(state['is_model_evaluation'])
        final=json.loads(state['state']['artifacts']['final_submission']['content'])
        self.assertEqual(final['submission']['answers']['available']['value'],80)
        self.assertEqual(final['deliverables']['memo_id']['sha256'],state['state']['artifacts']['memo']['sha256'])
        retry=self.run_cli(self.args(True),line('finish','finish',finish))
        self.assertEqual(retry.returncode,0,retry.stderr)
        self.assertEqual(json.loads(retry.stdout),json.loads(second.stdout.splitlines()[-1]))

    def test_source_metadata_drift_rejected_before_ack(self):
        first=self.run_cli(self.args(),line('read','read_document',{'doc_id':'filing.2025','page':1}))
        self.assertEqual(first.returncode,0,first.stderr)
        manifest=json.loads((self.export/'manifest.json').read_text())
        manifest['sources'][0]['publication_date']='2026-05-20'
        (self.export/'manifest.json').write_text(json.dumps(manifest))
        changed=self.run_cli(self.args(True),line('next','list_workspace',{}))
        self.assertEqual(changed.returncode,2);self.assertEqual(changed.stdout,b'')
        self.assertIn(b'context identity differs',changed.stderr)
        db=sqlite3.connect(self.db)
        try:self.assertEqual(db.execute('SELECT sequence FROM runs').fetchone()[0],1)
        finally:db.close()

    def test_unitless_public_string_and_set_finish_survive_restart_and_retry(self):
        for kind, value in [('string', 'restricted cash excluded'), ('set', ['restricted deposits'])]:
            with self.subTest(kind=kind):
                self.db=self.root/(kind+'.sqlite')
                self.task['answer_schema'][0].update(kind=kind,unit=None)
                (self.export/'tasks.jsonl').write_text(json.dumps(self.task)+'\n')
                context=['--public-export',self.export,'--task-id',self.task['task_id']]
                brief=self.run_cli([*context,'--briefing'])
                self.assertEqual(brief.returncode,0,brief.stderr)
                self.assertIsNone(json.loads(brief.stdout)['task']['answer_schema'][0]['unit'])
                raw=line('workpaper','write_artifact',{'artifact_id':'workpaper','format':'json','content':{'classification':value}})
                raw+=line('memo','write_artifact',{'artifact_id':'memo','format':'markdown','content':'The stated restricted deposits are excluded.'})
                first=self.run_cli(self.args(),raw)
                self.assertEqual(first.returncode,0,first.stderr)
                finish={'answers':{'available':{'value':value,'unit':None,'citations':CITE}},'workpaper_id':'workpaper','memo_id':'memo'}
                receipt=self.root/(kind+'-receipt.json')
                second=self.run_cli([*self.args(True),'--receipt',receipt],line('finish','finish',finish))
                self.assertEqual(second.returncode,0,second.stderr)
                self.assertTrue(json.loads(second.stdout)['response']['ok'])
                state=json.loads(receipt.read_text())
                self.assertTrue(state['closed']);self.assertEqual(state['calls'],3)
                final=json.loads(state['state']['artifacts']['final_submission']['content'])
                self.assertEqual(final['submission']['answers']['available'],finish['answers']['available'])
                retry=self.run_cli(self.args(True),line('finish','finish',finish))
                self.assertEqual(retry.returncode,0,retry.stderr)
                self.assertEqual(json.loads(retry.stdout),json.loads(second.stdout))

    def test_private_layout_and_private_task_fields_are_rejected(self):
        private=self.root/'private';(private/'data'/'gold').mkdir(parents=True)
        (private/'data'/'gold'/'dev.jsonl').write_text('DO NOT READ')
        result=self.run_cli(['--public-export',private,'--task-id','cash_fixture','--briefing'])
        self.assertEqual(result.returncode,2);self.assertEqual(result.stdout,b'')
        task={**self.task,'gold':{'expected':80}}
        (self.export/'tasks.jsonl').write_text(json.dumps(task)+'\n')
        result=self.run_cli(self.args())
        self.assertEqual(result.returncode,2);self.assertFalse(self.db.exists())

    def test_source_mode_receipt_no_overwrite_precedes_journal_creation(self):
        receipt=self.root/'existing.json';receipt.write_text('preserved')
        result=self.run_cli([*self.args(),'--receipt',receipt],line('read','read_document',{'doc_id':'filing.2025','page':1}))
        self.assertEqual(result.returncode,2);self.assertFalse(self.db.exists())
        self.assertEqual(receipt.read_text(),'preserved')

    def test_missing_optional_core_is_explicit_and_base_mode_still_runs(self):
        env={**os.environ,'PYTHONPATH':str(TOOLKIT)}
        args=[sys.executable,'-S','-m','finance_workbench','--public-export',str(self.export),'--task-id','cash_fixture','--briefing']
        result=subprocess.run(args,capture_output=True,env=env,cwd=self.root)
        self.assertEqual(result.returncode,2);self.assertEqual(result.stdout,b'')
        self.assertIn(b'compatible local india_finance_bench.core',result.stderr)
        self.assertIn(b'No dependency is installed automatically',result.stderr)
        base=subprocess.run([sys.executable,'-S','-m','finance_workbench','--catalog'],capture_output=True,env=env,cwd=self.root)
        self.assertEqual(base.returncode,0,base.stderr);self.assertEqual(len(json.loads(base.stdout)),7)

    def test_in_memory_source_mode_keeps_direct_request_protocol(self):
        raw=(json.dumps({'tool':'read_document','arguments':{'doc_id':'filing.2025','page':1}})+'\n').encode()
        result=self.run_cli(['--public-export',self.export,'--task-id','cash_fixture'],raw)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(json.loads(result.stdout)['ok'])
        self.assertIn('100',json.loads(result.stdout)['result']['text'])
        self.assertFalse(self.db.exists())

if __name__=='__main__':unittest.main()
