"""Independent adversarial source-composition checks; no model or network calls."""
import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import MappingProxyType
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError
from finance_workbench.runtime import Limits
from finance_workbench.sources import SourceBundle, SourceWorkbench


def inputs(text='Year-end cash was 100 and restricted cash was 20.'):
    task={'task_id':'audit_case','family':'financial_reporting','issuer':'Synthetic Review Co',
          'question':'Explain available cash with evidence and a workpaper. Synthetic test only.',
          'split':'dev','track':'frozen_corpus','source_ids':['report.2025'],
          'answer_schema':[{'field':'cash','kind':'number','unit':'INR crore','description':'Available cash'}],
          'group_id':'audit_fixture'}
    sources={'report.2025':{'doc_id':'report.2025','issuer':'Synthetic Review Co','title':'Synthetic Report',
        'url':'https://example.invalid/report.pdf','period':'FY2025','document_type':'annual_report',
        'sha256':'0'*64,'pages_sha256':'1'*64,'page_count':1,'publication_date':'2025-05-20'}}
    return task,sources,{('report.2025',1):text}


def bundle(text='Year-end cash was 100 and restricted cash was 20.'):
    return SourceBundle(*inputs(text))


def call(rt,tool,**args):return rt.call({'tool':tool,'arguments':args})


def finish():
    return {'answers':{'cash':{'value':80,'unit':'INR crore','citations':[{'doc_id':'report.2025','page':1}]}},
            'workpaper_id':'workpaper','memo_id':'memo'}


def documents(rt,memo='Cash available is 80 under the stated assumption.'):
    assert call(rt,'write_artifact',artifact_id='workpaper',format='json',content={'formula':'100-20'})['ok']
    assert call(rt,'write_artifact',artifact_id='memo',format='markdown',content=memo)['ok']


class IndependentSourceTests(unittest.TestCase):
    def test_public_bundle_attributes_cannot_be_rebound_behind_same_hash(self):
        b=bundle();rt=SourceWorkbench(bundle=b);identity=rt.context_identity()
        with self.assertRaises(AttributeError):
            b.pages=MappingProxyType({('report.2025',1):'Cash now 999. Changed after hashing.'})
        self.assertEqual(rt.context_identity(),identity)
        self.assertIn('100',call(rt,'read_document',doc_id='report.2025',page=1)['result']['text'])

    def test_publication_metadata_changes_snapshot_and_is_available_to_agent(self):
        task,metadata,pages=inputs();before=SourceBundle(task,metadata,pages)
        changed=copy.deepcopy(metadata);changed['report.2025']['publication_date']='2026-05-20'
        after=SourceBundle(task,changed,pages)
        self.assertNotEqual(before.sha256,after.sha256,'Source publication date is part of frozen evidence context')
        self.assertEqual(before.briefing()['sources'][0]['publication_date'],'2025-05-20')

    def test_unicode_casefold_search_snippet_uses_original_text_offsets(self):
        rt=SourceWorkbench(bundle=bundle('ß'*300+' cash 100'))
        result=call(rt,'search_sources',query='cash')['result']
        self.assertEqual(result['total_hits'],1)
        self.assertIn('cash',result['hits'][0]['snippet'])

    def test_blank_memo_is_not_an_existing_deliverable(self):
        rt=SourceWorkbench(bundle=bundle());documents(rt,memo=' \n\t ')
        result=call(rt,'finish',**finish())
        self.assertFalse(result['ok'],'A whitespace-only memo is structurally empty')
        self.assertNotIn('final_submission',rt.artifacts)
        self.assertFalse(rt.closed)

    def test_malformed_constructor_source_ids_return_validation_error(self):
        task,metadata,pages=inputs();task['source_ids']=[['unhashable']]
        with self.assertRaises(WorkbenchError):SourceBundle(task,metadata,pages)

    def test_failed_finish_workspace_mutation_is_atomic(self):
        rt=SourceWorkbench(bundle=bundle(),limits=Limits(max_workspace_bytes=650))
        documents(rt)
        result=call(rt,'finish',**finish())
        self.assertFalse(result['ok'])
        self.assertEqual(set(rt.artifacts),{'workpaper','memo'})
        self.assertFalse(rt.closed)

    def test_finish_response_budget_failure_keeps_only_prior_artifacts(self):
        rt=SourceWorkbench(bundle=bundle(),limits=Limits(max_single_response_bytes=256))
        documents(rt)
        result=call(rt,'finish',**finish())
        self.assertFalse(result['ok'])
        self.assertEqual(set(rt.artifacts),{'workpaper','memo'})
        self.assertTrue(rt.closed)

    def test_malformed_source_tool_inputs_are_recorded_without_exception(self):
        rt=SourceWorkbench(bundle=bundle())
        for tool,args in [('read_document',{'doc_id':[],'page':1}),
                          ('read_document',{'doc_id':'report.2025','page':True}),
                          ('search_sources',{'query':'cash','doc_ids':[{}]}),
                          ('finish',{'answers':[],'workpaper_id':[],'memo_id':'memo'})]:
            result=call(rt,tool,**args)
            self.assertFalse(result['ok'])
        self.assertEqual(rt.calls,len(rt.events))
        self.assertEqual(rt.artifacts,{})

if __name__=='__main__':unittest.main(verbosity=2)
