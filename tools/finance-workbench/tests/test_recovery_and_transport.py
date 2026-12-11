"""Regression coverage for independently discovered boundary/recovery issues."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from decimal import Inexact, ROUND_UP, localcontext

TOOLKIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLKIT))
from finance_workbench.runtime import Limits, Workbench, canonical, digest
from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError


class RecoveryTests(unittest.TestCase):
    def test_explicit_rounding_ignores_ambient_context(self):
        with localcontext() as ctx:
            ctx.rounding=ROUND_UP;ctx.traps[Inexact]=True;ctx.Emax=1;ctx.Emin=-1
            r=Workbench().call({'tool':'calculate_model','arguments':{
                'inputs':{'x':{'value':'1.005','unit':'INR','kind':'assumption','citations':[],'note':'fixture'}},
                'formulas':{'y':{'expression':'x','unit':'INR','rounding':{'places':2,'mode':'half_up'}},
                            'z':{'expression':'1/3','unit':'ratio'}}}})
        self.assertTrue(r['ok'],r)
        self.assertEqual(r['result']['scenarios'][0]['results']['y']['decimal'],'1.01')
        self.assertEqual(r['result']['scenarios'][0]['results']['z']['decimal'],'0.'+'3'*50)

    def test_journal_unicode_rejection_and_large_rejections_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'runs.sqlite'
            j=Journal(path);j.create('run1',limits=Limits(max_request_bytes=128))
            inputs=['\ud800', 'x'*3000, '\ud800'*1000]
            for i,request in enumerate(inputs):
                r=j.call('run1','req'+str(i),request)
                self.assertFalse(r['ok'])
            j.close();j=Journal(path)
            try:
                self.assertEqual(j.snapshot('run1')['calls'],3)
                for i,request in enumerate(inputs):
                    self.assertFalse(j.call('run1','req'+str(i),request)['ok'])
                self.assertEqual(j.snapshot('run1')['calls'],3)
                self.assertTrue(j.call('run1','next',{'tool':'list_workspace','arguments':{}})['ok'])
            finally:j.close()

    def test_rehashed_wrong_response_is_rejected_by_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(Path(tmp)/'runs.sqlite');j.create('run1')
            try:
                j.call('run1','call1',{'tool':'list_workspace','arguments':{}})
                record=j.db.execute('SELECT * FROM events').fetchone()
                envelope=json.loads(record['payload'])
                envelope['event']['response']['result']['tables']=[{'table_id':'invented'}]
                # Recomputing checksums is not enough: the response must agree
                # with execution of the retained request.
                payload=canonical(envelope)
                config_sha=j.db.execute('SELECT config_sha FROM runs').fetchone()[0]
                chain=digest(config_sha+'\n'+payload)
                j.db.execute('UPDATE events SET payload=?,chain_hash=?',(payload,chain))
                j.db.execute('UPDATE runs SET head_hash=?',(chain,))
                with self.assertRaisesRegex(WorkbenchError,'replay'):
                    j.snapshot('run1')
            finally:j.close()

    def test_request_id_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(Path(tmp)/'runs.sqlite');j.create('run1')
            try:
                j.call('run1','call1',{'tool':'list_workspace','arguments':{}})
                j.db.execute("UPDATE events SET request_id='different'")
                with self.assertRaisesRegex(WorkbenchError,'identity'):
                    j.snapshot('run1')
            finally:j.close()

    def test_rejected_transport_preserves_budget_and_previous_state(self):
        w=Workbench(limits=Limits(max_calls=2))
        self.assertTrue(w.call({'tool':'write_artifact','arguments':{'artifact_id':'a','format':'markdown','content':'saved'}})['ok'])
        r=w.reject_transport('invalid JSON transport',b'{broken')
        self.assertFalse(r['ok']);self.assertTrue(w.closed)
        self.assertEqual(w.artifacts['a']['content'],'saved')
        self.assertEqual(w.calls,len(w.events))
        self.assertEqual(w.events[-1]['request']['transport_failure']['received_bytes'],7)
        self.assertEqual(w.response_bytes,sum(e['response_bytes'] for e in w.events))

    def test_cli_transport_errors_are_recorded_before_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name,raw,expected_calls,closed in [
                ('oversized',b'x'*70000+b'\n',1,True),
                ('broken',b'{broken\n'+b'{"tool":"list_workspace","arguments":{}}\n',2,False),
                ('surrogate',b'{"tool":"write_artifact","arguments":{"artifact_id":"a","format":"markdown","content":"\\ud800"}}\n',1,False)]:
                receipt=Path(tmp)/(name+'.json')
                env={**os.environ,'PYTHONPATH':str(TOOLKIT)}
                run=subprocess.run([sys.executable,'-m','finance_workbench','--receipt',str(receipt)],input=raw,capture_output=True,env=env)
                self.assertEqual(run.returncode,0,run.stderr)
                state=json.loads(receipt.read_text())
                self.assertEqual(state['calls'],expected_calls)
                self.assertEqual(len(state['events']),expected_calls)
                self.assertEqual(state['closed'],closed)
                self.assertFalse(state['events'][0]['response']['ok'])
                self.assertEqual(state['state']['artifacts'],{})

if __name__=='__main__':unittest.main(verbosity=2)
