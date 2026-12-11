"""Scripted protocol integration tests. These are NOT model benchmark results."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

# Import installed packages; no workspace-relative path injection.

from finance_workbench.adapter import DurableSession
from finance_workbench.runtime import Limits, canonical
from finance_workbench.sources import SourceBundle, SourceWorkbench, source_catalog
from ifb_provider_driver import ChatDriver, DriverError, DriverLimits

CITE = [{'doc_id': 'fixture.annual', 'page': 1}]


def public_export(path):
    (path / 'pages').mkdir(parents=True)
    raw = (json.dumps({'doc_id': 'fixture.annual', 'page': 1,
        'text': 'Synthetic cash 100; restricted deposits 20. Category: cash headroom.'}) + '\n').encode()
    (path / 'pages/annual.jsonl').write_bytes(raw)
    source = {'doc_id': 'fixture.annual', 'issuer': 'Synthetic Protocol Co',
        'title': 'Synthetic protocol input', 'url': 'https://example.invalid/fixture',
        'period': 'FY2025', 'document_type': 'annual_report', 'page_count': 1,
        'sha256': 'a' * 64, 'pages_sha256': hashlib.sha256(raw).hexdigest(),
        'pages_path': 'pages/annual.jsonl', 'retrieved_at': '2026-12-11T00:00:00Z',
        'publication_date': '2025-05-20', 'rights_status': 'Synthetic fixture',
        'redistribution_allowed': False, 'terms_url': None}
    task = {'task_id': 'protocol_fixture', 'issuer': 'Synthetic Protocol Co', 'family': 'financial_reporting',
        'question': 'Calculate available cash, category and exclusions for this synthetic protocol test.',
        'split': 'dev', 'track': 'frozen_corpus', 'source_ids': ['fixture.annual'], 'group_id': 'fixture_group',
        'answer_schema': [
            {'field': 'available', 'kind': 'number', 'unit': 'INR crore', 'description': 'Available cash'},
            {'field': 'category', 'kind': 'string', 'unit': None, 'description': 'Category'},
            {'field': 'exclusions', 'kind': 'set', 'unit': None, 'description': 'Excluded items'}]}
    (path / 'manifest.json').write_text(json.dumps({'schema_version': '0.1',
        'snapshot_created_at': '2026-12-11T00:00:00Z', 'export_kind': 'local_agent_input', 'sources': [source]}))
    (path / 'tasks.jsonl').write_text(json.dumps(task) + '\n')
    return task


def call(name, arguments, cid='call_1'):
    return {'id': cid, 'type': 'function', 'function': {
        'name': name, 'arguments': arguments if isinstance(arguments, str) else json.dumps(arguments)}}


def body(calls=(), *, content=None, tokens=10):
    return {'id': 'fixture_completion', 'model': 'fixture-model', 'choices': [
        {'index': 0, 'finish_reason': 'tool_calls' if calls else 'stop', 'message': {
            'role': 'assistant', 'content': content, 'tool_calls': list(calls)}}],
        'usage': {'prompt_tokens': 5, 'completion_tokens': tokens - 5, 'total_tokens': tokens}}


def encoded(value):
    return json.dumps(value).encode()


def artifacts_and_finish(value=80):
    def answer(v, u):
        return {'value': v, 'unit': u, 'citations': CITE}
    return [call('write_artifact', {'artifact_id': 'paper', 'format': 'json',
            'content': {'formula': '100 - 20', 'result': value}}, 'paper'),
        call('write_artifact', {'artifact_id': 'memo', 'format': 'markdown',
            'content': 'Synthetic fixture memo: available cash after restricted deposits.'}, 'memo'),
        call('finish', {'answers': {'available': answer(value, 'INR crore'),
            'category': answer('cash headroom', None), 'exclusions': answer(['restricted deposits'], None)},
            'workpaper_id': 'paper', 'memo_id': 'memo'}, 'finish')]


class Crash(BaseException):
    pass


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.task = public_export(self.root / 'public')
        self.bundle = SourceBundle.from_public_export(self.root / 'public', self.task['task_id'])
        self.session = self.new_session()
        self.driver = None

    def new_session(self, resume=False, limits=None, bundle=None):
        bundle = bundle or self.bundle
        return DurableSession(self.root / 'tools.sqlite', 'protocol_run', bundle.known_pages,
            resume=resume, runtime_factory=lambda known_pages, limits=limits: SourceWorkbench(known_pages, bundle=bundle, limits=limits))

    def start(self, resume=False, **kwargs):
        self.driver = ChatDriver(self.root / 'provider.sqlite', self.session, self.bundle,
                                 model='fixture-model', resume=resume, **kwargs)
        return self.driver

    def restart(self, **kwargs):
        self.driver.close()
        self.session.close()
        self.session = self.new_session(resume=True)
        return self.start(resume=True, **kwargs)

    def tearDown(self):
        if self.driver:
            self.driver.close()
        self.session.close()
        self.temp.cleanup()

    def test_successful_source_model_artifact_finish_and_exact_catalog(self):
        d = self.start()
        requests = []
        responses = [body([call('search_sources', {'query': 'cash'}),
            call('read_document', {'doc_id': 'fixture.annual', 'page': 1}, 'read')]),
            body([call('calculate_model', {'inputs': {
                'cash': {'value': '100', 'kind': 'reported', 'unit': 'INR crore', 'citations': CITE, 'note': 'Fixture'},
                'restricted': {'value': '20', 'kind': 'reported', 'unit': 'INR crore', 'citations': CITE, 'note': 'Fixture'}},
                'formulas': {'available': {'expression': 'cash-restricted', 'unit': 'INR crore'}}})]),
            body(artifacts_and_finish())]
        def transport(request):
            requests.append(request)
            return encoded(responses[len(requests) - 1])
        result = d.run(transport)
        self.assertEqual(result['state']['status'], 'completed')
        self.assertEqual(result['state']['reported_tokens'], 30)
        self.assertEqual(self.session.snapshot()['calls'], 6)
        self.assertEqual(json.loads(requests[0]['messages'][1]['content']), self.bundle.briefing())
        for schema, exposed in zip(source_catalog(), requests[0]['tools']):
            self.assertEqual(schema['input_schema'], exposed['function']['parameters'])
        self.assertEqual(len(requests[0]['tools']), 10)
        self.assertNotIn('reasoning', requests[0])
        self.assertNotIn('reasoning_effort', requests[0])
        self.assertIn('100', requests[1]['messages'][-1]['content'])
        self.assertIn('80', requests[2]['messages'][-1]['content'])
        final = json.loads(self.session.snapshot()['state']['artifacts']['final_submission']['content'])
        self.assertIsNone(final['submission']['answers']['category']['unit'])
        self.assertIsNone(final['submission']['answers']['exclusions']['unit'])
        # Completed restart is read-only and never invokes transport.
        resumed = self.restart()
        self.assertEqual(resumed.run(lambda _: self.fail('unexpected transport')), result)

    def test_standard_text_is_unfinished_even_if_answer_looks_right(self):
        r = self.start().run(lambda _: encoded(body(content='Available cash is 80 INR crore.')))
        self.assertEqual(r['state']['stop_reason'], 'assistant_stopped_without_successful_finish')
        self.assertEqual(self.session.snapshot()['calls'], 0)

    def test_wrong_answer_is_shape_valid_not_semantically_graded(self):
        r = self.start().run(lambda _: encoded(body(artifacts_and_finish(999))))
        self.assertEqual(r['state']['stop_reason'], 'successful_finish_not_graded')

    def test_sequential_dependent_calls_and_stop_after_finish(self):
        calls = artifacts_and_finish()
        calls.insert(1, call('read_artifact', {'artifact_id': 'paper'}, 'read_paper'))
        calls.append(call('write_artifact', {'artifact_id': 'unexecuted', 'format': 'markdown', 'content': 'Never'}, 'later'))
        r = self.start().run(lambda _: encoded(body(calls)))
        self.assertEqual([x['provider_call_id'] for x in r['state']['turns'][0]['results']], ['paper', 'read_paper', 'memo', 'finish'])
        self.assertEqual(r['state']['turns'][0]['unexecuted_call_ids'], ['later'])
        self.assertNotIn('unexecuted', self.session.snapshot()['state']['artifacts'])

    def test_unknown_tool_and_wrong_arguments_are_not_repaired(self):
        d = self.start()
        d.step(lambda _: encoded(body([call('a_tool_not_advertised', {'x': 'unaltered'}),
            call('read_document', {'doc_id': 'fixture.annual', 'page': '1'}, 'wrong_type') ])))
        events = self.session.snapshot()['events']
        self.assertEqual(events[0]['request'], {'tool': 'a_tool_not_advertised', 'arguments': {'x': 'unaltered'}})
        self.assertEqual(events[1]['request']['arguments']['page'], '1')
        self.assertTrue(all(not x['response']['ok'] for x in events))
        self.assertEqual(d.state['status'], 'ready')
        d.step(lambda _: encoded(body([call('read_document', {'doc_id': 'fixture.annual', 'page': 1})])))
        self.assertTrue(self.session.snapshot()['events'][-1]['response']['ok'])

    def test_provider_ids_may_repeat_across_turns_without_tool_replay_collision(self):
        d = self.start()
        for _ in range(2):
            d.step(lambda _: encoded(body([call('list_workspace', {}, 'reused_provider_id')])))
        ids = [t['results'][0]['request_id'] for t in d.state['turns']]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(self.session.snapshot()['calls'], 2)

    def test_invalid_batch_zero_tool_mutation(self):
        variants = []
        valid = body([artifacts_and_finish()[0], call('list_workspace', {}, 'second')])
        duplicate_id = copy.deepcopy(valid); duplicate_id['choices'][0]['message']['tool_calls'][1]['id'] = 'paper'; variants.append(duplicate_id)
        for arguments in ('{"a":1,"a":2}', '{broken', '{"n":NaN}', '[]', '{"x":"\\ud800"}'):
            bad = copy.deepcopy(valid); bad['choices'][0]['message']['tool_calls'][1]['function']['arguments'] = arguments; variants.append(bad)
        for reason in ('length', 'content_filter', 'stop', None):
            bad = copy.deepcopy(valid); bad['choices'][0]['finish_reason'] = reason; variants.append(bad)
        bad = copy.deepcopy(valid); bad.pop('usage'); variants.append(bad)
        bad = copy.deepcopy(valid); bad['usage']['completion_tokens'] = True; variants.append(bad)
        bad = copy.deepcopy(valid); bad['usage']['total_tokens'] = 12; variants.append(bad)
        bad = copy.deepcopy(valid); bad['choices'].append(copy.deepcopy(bad['choices'][0])); variants.append(bad)
        for calls in ({}, '', False):
            bad = body(); bad['choices'][0]['message']['tool_calls'] = calls; variants.append(bad)
        bad = body(); bad['choices'][0]['message']['refusal'] = 'No'; variants.append(bad)
        for index, bad in enumerate(variants):
            with self.subTest(index=index):
                d = ChatDriver(self.root / f'bad_{index}.sqlite', self.session, self.bundle, model='fixture-model')
                try:
                    r = d.step(lambda _: encoded(bad))
                    self.assertEqual(r['state']['status'], 'stopped')
                    self.assertEqual(self.session.snapshot()['calls'], 0)
                    self.assertFalse(self.session.snapshot()['state']['artifacts'])
                finally:
                    d.close()

    def test_raw_duplicate_envelope_keys_and_nonbytes_are_rejected(self):
        for index, raw in enumerate([b'{"usage":{},"usage":{},"choices":[]}', {}, b'\xff']):
            d = ChatDriver(self.root / f'raw_{index}.sqlite', self.session, self.bundle, model='fixture-model')
            try:
                self.assertEqual(d.step(lambda _: raw)['state']['status'], 'stopped')
            finally:
                d.close()
        self.assertEqual(self.session.snapshot()['calls'], 0)

    def test_malformed_container_shapes_stop_and_preserve_observed_usage(self):
        variants = []
        for choice in (None, [], 'bad', 7):
            bad = body(); bad['choices'] = [choice]; variants.append(bad)
        for message in (None, [], 'bad', 7):
            bad = body(); bad['choices'][0]['message'] = message; variants.append(bad)
        for item in (None, [], 'bad', 7):
            bad = body([item]); variants.append(bad)
        for index, bad in enumerate(variants):
            d = ChatDriver(self.root / f'shape_{index}.sqlite', self.session, self.bundle, model='fixture-model')
            try:
                result = d.step(lambda _: encoded(bad))
                self.assertEqual(result['state']['status'], 'stopped')
                self.assertEqual(result['state']['reported_tokens'], 10)
                self.assertEqual(self.session.snapshot()['calls'], 0)
            finally:
                d.close()

    def test_changed_source_schema_refuses_before_transport(self):
        self.start().close()
        task = self.bundle.task
        task['answer_schema'][1]['unit'] = 'classification label'
        changed = SourceBundle(task, {s['doc_id']: s for s in self.bundle.briefing()['sources']}, self.bundle.pages)
        with self.assertRaisesRegex(DriverError, 'bound to the supplied'):
            ChatDriver(self.root / 'provider.sqlite', self.session, changed, model='fixture-model', resume=True)

    def test_transport_exception_never_retries_and_does_not_log_secret_message(self):
        d = self.start()
        def transport(_):
            raise TimeoutError('secret-token-do-not-persist')
        result = d.run(transport)
        self.assertIn('transport_outcome_unknown', result['state']['stop_reason'])
        self.assertNotIn('secret-token-do-not-persist', canonical(result))
        self.restart().run(lambda _: self.fail('must not retry uncertain transport'))

    def test_crash_after_intent_before_response_is_uncertain(self):
        d = self.start()
        with self.assertRaises(Crash):
            d.step(lambda _: (_ for _ in ()).throw(Crash()))
        r = self.restart().run(lambda _: self.fail('must not regenerate after crash'))
        self.assertIn('transport_outcome_unknown', r['state']['stop_reason'])
        self.assertEqual(self.session.snapshot()['calls'], 0)

    def test_crash_after_saved_response_dispatches_without_generation(self):
        d = self.start()
        with patch.object(d, '_dispatch', side_effect=Crash()), self.assertRaises(Crash):
            d.step(lambda _: encoded(body(artifacts_and_finish())))
        r = self.restart().run(lambda _: self.fail('saved response must not regenerate'))
        self.assertEqual(r['state']['status'], 'completed')
        self.assertEqual(self.session.snapshot()['calls'], 3)

    def test_crash_after_tool_commit_replays_once_then_continues(self):
        d = self.start()
        original = self.session.process_line
        def crash_after_commit(raw):
            original(raw)
            raise Crash()
        with patch.object(self.session, 'process_line', side_effect=crash_after_commit), self.assertRaises(Crash):
            d.step(lambda _: encoded(body(artifacts_and_finish())))
        self.assertEqual(self.session.snapshot()['calls'], 1)
        r = self.restart().run(lambda _: self.fail('must not regenerate'))
        self.assertEqual(r['state']['status'], 'completed')
        self.assertEqual(self.session.snapshot()['calls'], 3)

    def test_crash_after_finish_commit_replays_closed_session_exactly(self):
        d = self.start()
        original = self.session.process_line
        def crash_after_finish(raw):
            result = original(raw)
            if json.loads(raw)['request']['tool'] == 'finish':
                raise Crash()
            return result
        with patch.object(self.session, 'process_line', side_effect=crash_after_finish), self.assertRaises(Crash):
            d.step(lambda _: encoded(body(artifacts_and_finish())))
        snap = self.session.snapshot()
        r = self.restart().run(lambda _: self.fail('must not regenerate'))
        self.assertEqual(r['state']['status'], 'completed')
        self.assertEqual(self.session.snapshot()['journal']['head_hash'], snap['journal']['head_hash'])
        self.assertEqual(self.session.snapshot()['calls'], 3)

    def test_external_workbench_mutation_is_refused_before_provider(self):
        d = self.start()
        self.session.process_line(encoded({'request_id': 'outside', 'request': {'tool': 'list_workspace', 'arguments': {}}}))
        with self.assertRaisesRegex(DriverError, 'outside this driver'):
            d.step(lambda _: self.fail('must not generate on drift'))

    def test_external_workbench_mutation_in_crash_window_is_refused(self):
        d = self.start()
        with patch.object(self.session, 'process_line', side_effect=Crash()), self.assertRaises(Crash):
            d.step(lambda _: encoded(body([call('list_workspace', {})])))
        self.session.process_line(encoded({'request_id': 'not_pending_id', 'request': {'tool': 'list_workspace', 'arguments': {}}}))
        with self.assertRaisesRegex(DriverError, 'outside this driver'):
            self.restart()

    def test_changed_model_and_driver_checksum_refuse_resume(self):
        d = self.start(); d.close()
        with self.assertRaisesRegex(DriverError, 'identity/checksum'):
            ChatDriver(self.root / 'provider.sqlite', self.session, self.bundle, model='different-model', resume=True)
        with sqlite3.connect(self.root / 'provider.sqlite') as db:
            db.execute("UPDATE driver SET state='{}'")
        with self.assertRaisesRegex(DriverError, 'identity/checksum'):
            self.start(resume=True)

    def test_concurrent_driver_is_refused(self):
        self.start()
        with self.assertRaisesRegex(DriverError, 'another driver'):
            ChatDriver(self.root / 'provider.sqlite', self.session, self.bundle, model='fixture-model', resume=True)

    def test_request_limit_stops_before_extra_generation(self):
        d = self.start(limits=DriverLimits(max_provider_requests=1))
        d.step(lambda _: encoded(body([call('list_workspace', {})])))
        r = d.step(lambda _: self.fail('request limit must prevent provider call'))
        self.assertEqual(r['state']['stop_reason'], 'provider_request_limit')

    def test_context_and_response_byte_limits(self):
        d = self.start(limits=DriverLimits(max_context_bytes=1))
        self.assertEqual(d.run(lambda _: self.fail('context must be checked before provider'))['state']['stop_reason'], 'context_byte_limit')
        d.close()
        d = ChatDriver(self.root / 'response_limit.sqlite', self.session, self.bundle, model='fixture-model',
            limits=DriverLimits(max_response_bytes=32))
        try:
            result = d.step(lambda _: b'x' * 33)
            self.assertIn('byte limit', result['state']['stop_reason'])
            self.assertNotIn('response_hex', result['state']['turns'][0])
            self.assertEqual(result['state']['turns'][0]['response_bytes'], 33)
        finally:
            d.close()

    def test_reported_usage_excess_stops_without_dispatch(self):
        d = self.start(limits=DriverLimits(max_reported_tokens=9))
        r = d.step(lambda _: encoded(body([artifacts_and_finish()[0]])))
        self.assertEqual(r['state']['stop_reason'], 'provider_reported_token_limit_exceeded')
        self.assertEqual(r['state']['reported_tokens'], 10)
        self.assertEqual(self.session.snapshot()['calls'], 0)

    def test_provider_completion_limit_and_max_call_batch_enforced(self):
        d = self.start(limits=DriverLimits(max_completion_tokens_per_request=1))
        r = d.step(lambda _: encoded(body([call('list_workspace', {})])))
        self.assertEqual(r['state']['stop_reason'], 'provider_reported_token_limit_exceeded')
        d.close()
        d = ChatDriver(self.root / 'batch.sqlite', self.session, self.bundle, model='fixture-model',
            limits=DriverLimits(max_calls_per_response=1))
        try:
            r = d.step(lambda _: encoded(body(artifacts_and_finish())))
            self.assertEqual(r['state']['status'], 'stopped')
            self.assertEqual(self.session.snapshot()['calls'], 0)
        finally:
            d.close()

    def test_runtime_budget_is_shared_and_terminal(self):
        self.session.close()
        # Use a different new supervisor run with a one-call runtime budget.
        self.session = DurableSession(self.root / 'limited.sqlite', 'limited', self.bundle.known_pages, resume=False,
            runtime_factory=lambda known_pages, limits=None: SourceWorkbench(known_pages, bundle=self.bundle,
                limits=limits or Limits(max_calls=1)))
        r = self.start().run(lambda _: encoded(body([call('list_workspace', {}), call('list_workspace', {}, 'second')])))
        self.assertEqual(r['state']['stop_reason'], 'workbench_closed')
        self.assertEqual(r['state']['turns'][0]['unexecuted_call_ids'], ['second'])
        self.assertEqual(self.session.snapshot()['calls'], 1)

    def test_provider_optional_fields_are_not_injected_into_next_context(self):
        response = body([call('list_workspace', {})])
        response['choices'][0]['message']['reasoning_content'] = 'EXTERNAL_PROVIDER_TRACE'
        d = self.start()
        d.step(lambda _: encoded(response))
        self.assertNotIn('EXTERNAL_PROVIDER_TRACE', canonical(d.state['messages']))
        self.assertIn('EXTERNAL_PROVIDER_TRACE', bytes.fromhex(d.state['turns'][0]['response_hex']).decode())

    def test_numeric_null_unit_rejected_by_runtime_not_rewritten(self):
        calls = artifacts_and_finish()
        args = json.loads(calls[-1]['function']['arguments']); args['answers']['available']['unit'] = None
        calls[-1] = call('finish', args, 'invalid_finish')
        d = self.start()
        d.step(lambda _: encoded(body(calls)))
        self.assertEqual(d.state['status'], 'ready')
        self.assertFalse(d.state['turns'][0]['results'][-1]['response']['ok'])
        self.assertNotIn('final_submission', self.session.snapshot()['state']['artifacts'])
        d.step(lambda _: encoded(body([artifacts_and_finish()[-1]])))
        self.assertEqual(d.state['status'], 'completed')


if __name__ == '__main__':
    unittest.main(verbosity=2)
