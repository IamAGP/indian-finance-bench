"""Portable synthetic reconstruction tests; no private fixture or download."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

PACK = Path(__file__).resolve().parents[1]
REPO = PACK.parents[1]
sys.path[:0] = [str(REPO/'benchmark'), str(REPO/'tools/finance-workbench/tests'), str(PACK/'agent-input')]
from public_export_fixture import make_public_export
from india_finance_bench.core import Dataset
from india_finance_bench.grading import Grader


def module(path, name):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
    return value


PREP=module(PACK/'agent-input/prepare_sources.py','synthetic_preparation')
EVAL=module(PACK/'evaluator/prepare_evaluator.py','synthetic_evaluation')


class ReconstructionTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.root=Path(self.temp.name)
        self.fixture=self.root/'fixture';self.task=make_public_export(self.fixture)
        self.packet=self.root/'packet';self.packet.mkdir()
        self.refs=self.root/'refs';self.refs.mkdir()
        self.originals=self.root/'originals';self.originals.mkdir()
        self.pdf=b'%PDF-1.7\nSynthetic integrity test; extraction is mocked.\n'
        (self.originals/'filing.2025.pdf').write_bytes(self.pdf)
        self.text='Cash\u2028is 100. Restricted deposits are 20.\u0085Synthetic statement.'
        self.pages=(json.dumps({'doc_id':'filing.2025','page':1,'text':self.text},ensure_ascii=False)+'\n').encode()
        source=json.loads((self.fixture/'manifest.json').read_text())['sources'][0]
        source.update(sha256=hashlib.sha256(self.pdf).hexdigest(),pages_sha256=hashlib.sha256(self.pages).hexdigest(),pages_path='pages/filing.2025.jsonl')
        lock={'snapshot_created_at':'2026-12-11T00:00:00Z','sources':[source],'reproduction_profiles':{'filing.2025':'raw_sorted_printed_null_ascii'}}
        (self.packet/'source-lock.json').write_text(json.dumps(lock))
        (self.packet/'tasks.jsonl').write_text(json.dumps(self.task)+'\n')
        self.location={'doc_id':'filing.2025','page':1}
        key={'task_id':'cash_fixture','author':'Synthetic test','review_status':'reviewed','review_notes':'Not expert review',
             'derivation':'100-20=80','checks':[{'field':'available','kind':'number','expected':80,'unit':'INR crore','abs_tol':0.01,'weight':1,'required':True,'evidence_policy':'any','evidence':[self.location],'evidence_sets':[[self.location]]}]}
        (self.refs/'references.jsonl').write_text(json.dumps(key)+'\n')
        (self.refs/'workflow_rubrics.jsonl').write_text(json.dumps({'task_id':'cash_fixture','criteria':['Explain restricted deposits.']})+'\n')
        contract={'version':'professional-evaluator/0.1.0-dev','task_count':1}
        for field,path in {'tasks_sha256':self.packet/'tasks.jsonl','source_lock_sha256':self.packet/'source-lock.json','references_sha256':self.refs/'references.jsonl','workflow_rubrics_sha256':self.refs/'workflow_rubrics.jsonl'}.items():
            contract[field]=EVAL.sha(path)
        (self.refs/'contract.json').write_text(json.dumps(contract))
        self.agent=self.root/'agent';self.private=self.root/'private'

    def tearDown(self):self.temp.cleanup()

    def prepare(self):
        with patch.object(PREP,'extract',return_value=(self.pages,1)):
            return PREP.prepare(self.packet,self.agent,self.originals)

    def test_unicode_source_roundtrip_and_private_wrong_answer_control(self):
        self.prepare()
        self.assertEqual(Dataset.load(self.agent,public=True).pages['filing.2025',1]['text'],self.text)
        EVAL.prepare(self.packet,self.refs,self.agent,self.originals,self.private)
        data=Dataset.load(self.private)
        self.assertEqual(data.gold['cash_fixture']['checks'][0]['evidence'][0]['quote'],self.text)
        answer={'task_id':'cash_fixture','answers':{'available':{'value':80,'unit':'INR crore','citations':[self.location]}}}
        self.assertTrue(Grader(data).grade([answer])['all_required_pass'])
        answer['answers']['available']['value']=79
        self.assertFalse(Grader(data).grade([answer])['all_required_pass'])
        self.assertNotIn('quote',(self.refs/'references.jsonl').read_text())

    def test_existing_and_concurrent_destinations_are_preserved(self):
        publish=PREP.publish_noreplace
        def race(stage,destination):
            destination.mkdir();return publish(stage,destination)
        with patch.object(PREP,'publish_noreplace',side_effect=race):
            with self.assertRaises(FileExistsError):self.prepare()
        self.assertEqual(list(self.agent.iterdir()),[])
        with self.assertRaises(FileExistsError):self.prepare()

    def test_verified_cache_reuses_hash_checked_pages(self):
        self.prepare()
        output=self.root/'next'
        with patch.object(PREP,'extract',side_effect=AssertionError('cache should be reused')):
            PREP.prepare(self.packet,output,self.originals,verified_cache=self.agent)
        receipt=json.loads((output/'reproduction-receipt.json').read_text())
        self.assertEqual(receipt['sources'][0]['method'],'verified_cached_extraction')

    def test_reference_drift_fails_without_private_output(self):
        self.prepare()
        (self.refs/'references.jsonl').write_text('{}\n')
        with self.assertRaisesRegex(ValueError,'hash mismatch'):
            EVAL.prepare(self.packet,self.refs,self.agent,self.originals,self.private)
        self.assertFalse(self.private.exists())


if __name__=='__main__':unittest.main()
