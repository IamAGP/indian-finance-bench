"""End-to-end contract checks, without any model calls or private answer keys."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError
from finance_workbench.runtime import Limits
from finance_workbench.sources import SourceBundle, SourceWorkbench, source_catalog


def bundle(text='Consolidated FY25 cash: 120. Restricted deposits: 35.'):
    task = {'task_id': 'example_cash', 'family': 'example', 'issuer': 'Synthetic fixture',
            'question': 'Calculate cash excluding the stated restricted deposits. This is a synthetic tool test.',
            'split': 'dev', 'track': 'frozen_corpus', 'source_ids': ['9-demo.annual'],
            'group_id': 'example', 'answer_schema': [{'field': 'available', 'kind': 'number',
                                                     'unit': 'INR crore', 'description': 'Available cash'}]}
    metadata = {'9-demo.annual': {'doc_id': '9-demo.annual', 'issuer': 'Synthetic fixture',
                'title': 'Synthetic test input', 'url': 'https://example.invalid/fixture',
                'period': 'FY2025', 'document_type': 'fixture', 'page_count': 2,
                'sha256': '0' * 64, 'pages_sha256': '1' * 64}}
    pages = {('9-demo.annual', 1): text, ('9-demo.annual', 2): 'Notes: no other cash items.'}
    return SourceBundle(task, metadata, pages)


def call(runtime, tool, **arguments):
    return runtime.call({'tool': tool, 'arguments': arguments})


def model():
    cite = [{'doc_id': '9-demo.annual', 'page': 1}]
    return {'inputs': {
        'cash': {'value': '120', 'kind': 'reported', 'unit': 'INR crore', 'citations': cite, 'note': 'Cash from fixture'},
        'restricted': {'value': '35', 'kind': 'reported', 'unit': 'INR crore', 'citations': cite, 'note': 'Restricted cash from fixture'}},
        'formulas': {'available': {'expression': 'cash-restricted', 'unit': 'INR crore'}}}


def finish_arguments(value=85):
    return {'answers': {'available': {'value': value, 'unit': 'INR crore',
                'citations': [{'doc_id': '9-demo.annual', 'page': 1}]}},
            'workpaper_id': 'workpaper', 'memo_id': 'memo'}


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.bundle = bundle()
        self.runtime = SourceWorkbench(bundle=self.bundle)

    def deliverables(self, runtime=None):
        runtime = runtime or self.runtime
        self.assertTrue(call(runtime, 'write_artifact', artifact_id='workpaper', format='json',
                             content={'formula': '120-35', 'result': '85'})['ok'])
        self.assertTrue(call(runtime, 'write_artifact', artifact_id='memo', format='markdown',
                             content='Available cash is INR85 crore under the stated restriction.')['ok'])

    def test_end_to_end_investigation(self):
        search = call(self.runtime, 'search_sources', query='cash FY25')
        self.assertEqual(search['result']['hits'][0]['page'], 1)
        read = call(self.runtime, 'read_document', doc_id='9-demo.annual', page=1)
        self.assertIn('120', read['result']['text'])
        result = call(self.runtime, 'calculate_model', **model())
        self.assertEqual(result['result']['scenarios'][0]['results']['available']['decimal'], '85')
        self.deliverables()
        finished = call(self.runtime, 'finish', **finish_arguments())
        self.assertTrue(finished['ok'])
        snapshot = self.runtime.snapshot()
        self.assertTrue(snapshot['closed'])
        self.assertEqual(snapshot['calls'], 6)
        submission = json.loads(snapshot['state']['artifacts']['final_submission']['content'])
        self.assertEqual(submission['submission']['answers']['available']['value'], 85)
        self.assertIn('not_graded', submission['grading_status'])
        self.assertFalse(snapshot['is_model_evaluation'])

    def test_shared_budget_across_source_and_workbench_tools(self):
        rt = SourceWorkbench(bundle=self.bundle, limits=Limits(max_calls=2))
        self.assertTrue(call(rt, 'read_document', doc_id='9-demo.annual', page=1)['ok'])
        self.assertTrue(call(rt, 'calculate_model', **model())['ok'])
        with self.assertRaises(WorkbenchError):
            call(rt, 'list_workspace')
        self.assertEqual(rt.calls, 2)

    def test_scope_errors_consume_budget(self):
        for tool, args in [('read_document', {'doc_id': 'other', 'page': 1}),
                           ('search_sources', {'query': 'cash', 'doc_ids': ['other']})]:
            self.assertFalse(call(self.runtime, tool, **args)['ok'])
        self.assertEqual(self.runtime.calls, 2)

    def test_source_and_schema_content_bound_to_identity(self):
        self.assertNotEqual(bundle().sha256, bundle('Changed cash: 999').sha256)
        task = self.bundle.task
        task['question'] = 'mutated external copy'
        self.assertNotEqual(self.bundle.task['question'], task['question'])
        with self.assertRaises(TypeError):
            self.bundle.pages['9-demo.annual', 1] = 'altered'

    def test_private_fields_rejected(self):
        task = self.bundle.task
        task['gold'] = {'answer': 85}
        with self.assertRaises(WorkbenchError):
            SourceBundle(task, {}, {})

    def test_registry_mismatch_rejected(self):
        with self.assertRaises(WorkbenchError):
            SourceWorkbench([('foreign', 1)], bundle=self.bundle)

    def test_unitless_nonnumeric_schemas_and_numeric_unit_boundary(self):
        metadata = {row['doc_id']: row for row in self.bundle.briefing()['sources']}
        for kind in ('string', 'set'):
            with self.subTest(kind=kind):
                task = self.bundle.task
                task['answer_schema'][0].update(kind=kind, unit=None)
                value = SourceBundle(task, metadata, self.bundle.pages)
                self.assertIsNone(value.task['answer_schema'][0]['unit'])
        for kind, unit in [('number', None), ('string', ''), ('set', 0), ('string', False)]:
            with self.subTest(kind=kind, unit=unit):
                task = self.bundle.task
                task['answer_schema'][0].update(kind=kind, unit=unit)
                with self.assertRaises(WorkbenchError):
                    SourceBundle(task, metadata, self.bundle.pages)

    def test_deliverables_required(self):
        self.assertFalse(call(self.runtime, 'finish', **finish_arguments())['ok'])
        self.assertFalse(self.runtime.closed)
        self.assertNotIn('final_submission', self.runtime.artifacts)

    def test_reserved_artifact_cannot_be_forged(self):
        result = call(self.runtime, 'write_artifact', artifact_id='final_submission', format='json', content={'passed': True})
        self.assertFalse(result['ok'])
        self.assertEqual(self.runtime.artifacts, {})

    def test_finish_is_shape_validation_not_answer_grading(self):
        self.deliverables()
        result = call(self.runtime, 'finish', **finish_arguments(999))
        self.assertTrue(result['ok'])
        self.assertIn('correctness is not checked', result['result']['meaning'])

    def test_finish_wrong_units_and_external_citations_rejected(self):
        self.deliverables()
        arguments = finish_arguments()
        arguments['answers']['available']['unit'] = 'USD'
        self.assertFalse(call(self.runtime, 'finish', **arguments)['ok'])
        arguments = finish_arguments()
        arguments['answers']['available']['citations'][0]['doc_id'] = 'unknown'
        self.assertFalse(call(self.runtime, 'finish', **arguments)['ok'])
        self.assertFalse(self.runtime.closed)

    def test_nonascii_read_pagination_is_lossless(self):
        original = 'भारत ' * 5000
        rt = SourceWorkbench(bundle=bundle(original))
        out, offset = '', 0
        while offset is not None:
            response = call(rt, 'read_document', doc_id='9-demo.annual', page=1, offset=offset, max_chars=12000)
            self.assertTrue(response['ok'])
            self.assertLessEqual(len(response['result']['text'].encode()), 12000)
            out += response['result']['text']
            offset = response['result']['next_offset']
        self.assertEqual(out, original)

    def test_catalog_has_no_private_grading_operation(self):
        names = {x['name'] for x in source_catalog()}
        self.assertEqual(len(names), 10)
        self.assertIn('finish', names)
        self.assertNotIn('grade', names)

    def test_journal_restart_replays_full_investigation(self):
        factory = lambda known_pages=(), limits=None: SourceWorkbench(known_pages, limits=limits, bundle=self.bundle)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'journal.sqlite'
            journal = Journal(path, runtime_factory=factory)
            journal.create('investigation')
            journal.call('investigation', 'one', {'tool': 'search_sources', 'arguments': {'query': 'cash'}})
            journal.call('investigation', 'two', {'tool': 'calculate_model', 'arguments': model()})
            journal.close()
            journal = Journal(path, runtime_factory=factory)
            self.assertEqual(journal.snapshot('investigation')['calls'], 2)
            for rid, aid, fmt, content in [('three', 'workpaper', 'json', {'result': 85}),
                                           ('four', 'memo', 'markdown', 'Available cash is85.')]:
                journal.call('investigation', rid, {'tool': 'write_artifact', 'arguments':
                             {'artifact_id': aid, 'format': fmt, 'content': content}})
            journal.call('investigation', 'five', {'tool': 'finish', 'arguments': finish_arguments()})
            journal.close()
            journal = Journal(path, runtime_factory=factory)
            final = journal.snapshot('investigation')
            self.assertTrue(final['closed'])
            self.assertEqual(len(final['events']), 5)
            journal.close()

    def test_journal_changed_source_rejected_before_new_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'journal.sqlite'
            factory = lambda known_pages=(), limits=None: SourceWorkbench(known_pages, limits=limits, bundle=self.bundle)
            journal = Journal(path, runtime_factory=factory)
            journal.create('investigation')
            journal.close()
            changed = bundle('Changed cash: 999')
            factory2 = lambda known_pages=(), limits=None: SourceWorkbench(known_pages, limits=limits, bundle=changed)
            journal = Journal(path, runtime_factory=factory2)
            with self.assertRaises(WorkbenchError):
                journal.call('investigation', 'one', {'tool': 'list_workspace', 'arguments': {}})
            journal.close()


if __name__ == '__main__':
    unittest.main()
