"""Independent regression specifications. Expected to fail before fixes.
No network/model calls; writes only temporary supervisor journals.
"""
import json
import tempfile
import unittest
from decimal import localcontext, ROUND_DOWN, ROUND_UP, Inexact
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from finance_workbench.runtime import Workbench
from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError


def make_table():
    return {'tool':'create_table','arguments':{'table_id':'ledger', 'note':'Independent boundary fixture',
      'columns':{'period':{'type':'text','unit':'period'},'amount':{'type':'decimal','unit':'INR crore'}},
      'rows':[{'period':{'value':'FY25','citations':[{'doc_id':'scope','page':1}]},
               'amount':{'value':v,'citations':[{'doc_id':'amounts','page':2}]}} for v in ['1','0','0']]}}


def table_runtime():
    w=Workbench([('scope',1),('amounts',2)])
    assert w.call(make_table())['ok']
    return w


def aggregate_request():
    return {'tool':'query_table','arguments':{'table_id':'ledger','columns':['amount'],
            'where':[{'column':'period','op':'eq','value':'FY25'}],
            'aggregate':{'column':'amount','op':'mean'},'limit':1}}


class IndependentBoundaryTests(unittest.TestCase):
    def test_escaped_lone_surrogate_returns_recorded_error_and_recovers(self):
        w=Workbench()
        request=json.loads(r'{"tool":"write_artifact","arguments":{"artifact_id":"memo","format":"markdown","content":"\ud800"}}')
        try:
            result=w.call(request)
        except Exception as exc:
            self.fail(f'Malformed Unicode escaped public call boundary: {type(exc).__name__}; calls={w.calls}, events={len(w.events)}')
        self.assertFalse(result['ok'])
        self.assertEqual((w.calls,len(w.events)),(1,1))
        self.assertEqual(w.artifacts,{})
        self.assertTrue(w.call({'tool':'list_workspace','arguments':{}})['ok'])

    def test_table_mean_independent_of_ambient_rounding(self):
        values=[]
        for rounding in [ROUND_DOWN,ROUND_UP]:
            with localcontext() as ctx:
                ctx.rounding=rounding
                values.append(table_runtime().call(aggregate_request())['result']['aggregate']['decimal'])
        self.assertEqual(*values, 'Same request and declared limits must produce same calculation independent of ambient rounding')

    def test_table_mean_does_not_crash_when_ambient_inexact_trap_is_set(self):
        with localcontext() as ctx:
            ctx.traps[Inexact]=True
            w=table_runtime()
            try:
                result=w.call(aggregate_request())
            except Exception as exc:
                self.fail(f'Ambient Decimal exception escaped tool boundary: {type(exc).__name__}; calls={w.calls}, events={len(w.events)}')
            self.assertTrue(result['ok'])

    def test_filtered_aggregate_preserves_selection_provenance(self):
        result=table_runtime().call(aggregate_request())['result']
        refs=result['aggregate']['citations']
        self.assertIn({'doc_id':'scope','page':1},refs,
            'The claimed FY25 mean depends on the period classification as well as amount cells')

    def test_checkpoint_cannot_be_transplanted_between_valid_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(Path(tmp)/'runs.sqlite')
            try:
                j.create('alice');j.create('bob')
                for who in ['alice','bob']:
                    j.call(who,'call1',{'tool':'write_artifact','arguments':{'artifact_id':'memo','format':'markdown','content':who+' evidence'}})
                # Simulate a wrong-run checkpoint restore. Both stored checkpoint
                # bytes and their existing checksum remain individually valid;
                # no event/config/head hash is modified.
                donor=j.db.execute("SELECT checkpoint,checkpoint_sha FROM runs WHERE run_id='bob'").fetchone()
                j.db.execute("UPDATE runs SET checkpoint=?,checkpoint_sha=? WHERE run_id='alice'",tuple(donor))
                with self.assertRaises(WorkbenchError, msg='Valid checkpoint must be bound to its run/event chain'):
                    j.snapshot('alice')
            finally:j.close()

    def test_retry_identity_metadata_is_integrity_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(Path(tmp)/'runs.sqlite')
            try:
                j.create('run1')
                original={'tool':'write_artifact','arguments':{'artifact_id':'memo','format':'markdown','content':'original'}}
                j.call('run1','call1',original)
                # A corrupted request hash must be rejected during load, rather
                # than allowing a false idempotent acknowledgement.
                from finance_workbench.runtime import canonical,digest
                divergent={'tool':'list_workspace','arguments':{}}
                j.db.execute("UPDATE events SET request_sha=? WHERE run_id='run1'",(digest(canonical(divergent)),))
                with self.assertRaises(WorkbenchError,msg='Retry key metadata must be included in the validated event chain'):
                    j.call('run1','call1',divergent)
            finally:j.close()

if __name__=='__main__':unittest.main(verbosity=2)
