import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from finance_workbench.adapter import REJECTION_PREFIX
from finance_workbench.catalog import catalog
from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError
from finance_workbench.runtime import Limits, canonical, digest

ROOT = Path(__file__).resolve().parents[1]
WRITE = {'tool':'write_artifact','arguments':{'artifact_id':'memo','format':'markdown','content':'Preserve this evidence'}}
LIST = {'tool':'list_workspace','arguments':{}}


def line(request_id, request):
    return (json.dumps({'request_id':request_id,'request':request})+'\n').encode()


class DurableCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.path=Path(self.tmp.name)
        self.db=self.path/'run.sqlite';self.registry=self.path/'pages.json'
        self.registry.write_text(json.dumps([['filing',1]]))
        self.env={**os.environ,'PYTHONPATH':str(ROOT)}

    def tearDown(self):self.tmp.cleanup()

    def cli(self, raw=b'', *, resume=False, extras=(), registry=None):
        return subprocess.run([sys.executable,'-m','finance_workbench','--journal',str(self.db),
            '--run-id','run1','--evidence-pages',str(registry or self.registry),
            '--resume' if resume else '--create',*map(str,extras)],input=raw,capture_output=True,env=self.env)

    def snapshot(self):
        j=Journal(self.db)
        try:return j.snapshot('run1')
        finally:j.close()

    def test_restart_replay_and_new_call_have_durable_state(self):
        first=self.cli(line('call1',WRITE))
        self.assertEqual(first.returncode,0,first.stderr)
        receipt=self.path/'resumed.json'
        again=self.cli(line('call1',WRITE)+line('call2',LIST),resume=True,extras=['--receipt',receipt])
        self.assertEqual(again.returncode,0,again.stderr)
        output=[json.loads(x) for x in again.stdout.splitlines()]
        self.assertEqual(output[0],json.loads(first.stdout))
        self.assertEqual(output[1]['response']['result']['artifacts'][0]['artifact_id'],'memo')
        saved=json.loads(receipt.read_text())
        self.assertEqual(saved['calls'],2)
        self.assertEqual(saved['transport_protocol'],'workbench-jsonl/1')
        self.assertEqual(saved['state']['artifacts']['memo']['content'],'Preserve this evidence')
        self.assertNotIn(str(self.db),receipt.read_text())

    def test_divergent_retry_fails_without_ack_or_mutation(self):
        self.assertEqual(self.cli(line('call1',WRITE)).returncode,0)
        bad=self.cli(line('call1',LIST),resume=True)
        self.assertEqual(bad.returncode,2);self.assertEqual(bad.stdout,b'')
        self.assertIn(b'reused with different arguments',bad.stderr)
        self.assertEqual(self.snapshot()['calls'],1)

    def test_explicit_create_refuses_existing_run_and_resume_refuses_missing(self):
        missing=self.cli(resume=True)
        self.assertEqual(missing.returncode,2);self.assertFalse(self.db.exists())
        self.assertEqual(self.cli().returncode,0)
        again=self.cli(line('later',WRITE))
        self.assertEqual(again.returncode,2);self.assertEqual(self.snapshot()['calls'],0)

    def test_changed_source_registry_refused_but_reordering_equivalent(self):
        self.registry.write_text(json.dumps([['filing',1],['filing',2]]))
        self.assertEqual(self.cli().returncode,0)
        self.registry.write_text(json.dumps([['filing',2],['filing',1]]))
        self.assertEqual(self.cli(resume=True).returncode,0)
        self.registry.write_text(json.dumps([['filing',1]]))
        changed=self.cli(line('call1',WRITE),resume=True)
        self.assertEqual(changed.returncode,2)
        self.assertIn(b'source registry differs',changed.stderr)
        self.assertEqual(self.snapshot()['calls'],0)

    def test_implementation_mismatch_is_fail_closed(self):
        self.assertEqual(self.cli().returncode,0)
        db=sqlite3.connect(self.db)
        config=json.loads(db.execute('SELECT config FROM runs').fetchone()[0])
        config['implementation_sha256']='0'*64;encoded=canonical(config)
        db.execute('UPDATE runs SET config=?,config_sha=?,head_hash=?',(encoded,digest(encoded),digest(encoded)))
        db.commit();db.close()
        result=self.cli(line('call1',WRITE),resume=True)
        self.assertEqual(result.returncode,2);self.assertEqual(result.stdout,b'')
        self.assertIn(b'implementation changed',result.stderr)

    def test_exhausted_run_allows_saved_retry_but_rejects_new_request(self):
        j=Journal(self.db);j.create('run1',known_pages=[('filing',1)],limits=Limits(max_calls=1))
        original=j.call('run1','call1',LIST);j.close()
        replay=self.cli(line('call1',LIST),resume=True)
        self.assertEqual(replay.returncode,0,replay.stderr)
        self.assertEqual(json.loads(replay.stdout)['response'],original)
        new=self.cli(line('call2',LIST),resume=True)
        self.assertEqual(new.returncode,2);self.assertEqual(new.stdout,b'')
        self.assertTrue(self.snapshot()['closed']);self.assertEqual(self.snapshot()['calls'],1)

    def test_malformed_and_duplicate_envelopes_are_committed_and_replayable(self):
        malformed=b'{broken\n';first=self.cli(malformed)
        self.assertEqual(first.returncode,0,first.stderr)
        initial=json.loads(first.stdout)
        self.assertTrue(initial['request_id'].startswith(REJECTION_PREFIX))
        self.assertFalse(initial['response']['ok'])
        again=self.cli(malformed+line('call1',LIST),resume=True)
        self.assertEqual(again.returncode,0,again.stderr)
        self.assertEqual(json.loads(again.stdout.splitlines()[0]),initial)
        self.assertEqual(self.snapshot()['calls'],2)
        duplicates=b'{"request_id":"first","request_id":"second","request":{}}\n'
        result=self.cli(duplicates,resume=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(json.loads(result.stdout)['response']['ok'])
        self.assertEqual(self.snapshot()['calls'],3)

    def test_oversized_input_commits_rejection_closes_and_replays(self):
        raw=b'x'*70000+b'\n';first=self.cli(raw)
        self.assertEqual(first.returncode,0,first.stderr)
        saved=self.snapshot()
        self.assertEqual(saved['calls'],1);self.assertTrue(saved['closed'])
        self.assertEqual(saved['events'][0]['request']['transport_failure']['received_bytes'],65536+258)
        replay=self.cli(raw,resume=True)
        self.assertEqual(replay.returncode,0,replay.stderr)
        self.assertEqual(replay.stdout,first.stdout);self.assertEqual(self.snapshot()['calls'],1)

    def test_malformed_rejection_no_ack_if_commit_fails(self):
        self.assertEqual(self.cli().returncode,0)
        db=sqlite3.connect(self.db)
        db.execute("CREATE TRIGGER stop_update BEFORE UPDATE ON runs BEGIN SELECT RAISE(ABORT,'injected write failure'); END")
        db.commit();db.close()
        failed=self.cli(b'{broken\n',resume=True)
        self.assertEqual(failed.returncode,2);self.assertEqual(failed.stdout,b'')
        self.assertEqual(self.snapshot()['calls'],0)
        db=sqlite3.connect(self.db);db.execute('DROP TRIGGER stop_update');db.commit();db.close()
        success=self.cli(b'{broken\n',resume=True)
        self.assertEqual(success.returncode,0,success.stderr);self.assertEqual(self.snapshot()['calls'],1)

    def test_receipt_no_overwrite_is_checked_before_creation(self):
        receipt=self.path/'existing.json';receipt.write_text('do not overwrite')
        result=self.cli(line('call1',WRITE),extras=['--receipt',receipt])
        self.assertEqual(result.returncode,2);self.assertFalse(self.db.exists())
        self.assertEqual(receipt.read_text(),'do not overwrite')

    def test_reserved_id_invalid_registry_and_no_model_path_tools(self):
        result=self.cli(line(REJECTION_PREFIX+'reserved',LIST))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(json.loads(result.stdout)['response']['ok'])
        self.registry.write_text(json.dumps([['filing',True]]))
        invalid=self.cli(resume=True)
        self.assertEqual(invalid.returncode,2);self.assertEqual(self.snapshot()['calls'],1)
        self.assertEqual({x['name'] for x in catalog()}, {'calculate_model','create_table','query_table','write_artifact','export_table_csv','read_artifact','list_workspace'})

    def test_registry_accepts_public_document_identifiers(self):
        self.registry.write_text(json.dumps([['2filing-report.2025',1]]))
        result=self.cli(line('call1',LIST))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.snapshot()['known_pages'],[['2filing-report.2025',1]])

    def test_transport_and_tool_request_kinds_cannot_share_retry_id(self):
        j=Journal(self.db);j.create('run1')
        try:
            j.call('run1','same',LIST)
            with self.assertRaisesRegex(WorkbenchError,'reused'):
                j.reject_transport('run1','same','invalid JSON transport',b'{bad')
            self.assertEqual(j.snapshot('run1')['calls'],1)
        finally:j.close()

if __name__=='__main__':unittest.main()
