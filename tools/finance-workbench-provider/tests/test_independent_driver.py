"""Independent adversarial contract checks. Local mock transport only.

Fixtures are constructed separately from author tests and contain no benchmark
reference answers. All journals are temporary. Never edits the candidate.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
# Runtime imports must resolve from the installed distributions.

from finance_workbench.adapter import DurableSession
from finance_workbench.numeric import WorkbenchError
from finance_workbench.runtime import canonical, digest
from finance_workbench.sources import SourceBundle, SourceWorkbench, source_catalog
from ifb_provider_driver import ChatDriver, DriverError, DriverLimits
import ifb_provider_driver.driver as driver_module


def fixture_bundle(*, text='Synthetic review text: receivables = 37.', question=None, source_hash=None):
    task = {'task_id': 'independent_review_fixture', 'issuer': 'Review Fixture',
        'family': 'credit', 'question': question or 'Inspect the assigned source and prepare an analyst memorandum.',
        'split': 'dev', 'track': 'frozen_corpus', 'source_ids': ['review.annual'],
        'group_id': 'review_group', 'answer_schema': [
            {'field': 'observed', 'kind': 'number', 'unit': 'INR crore', 'description': 'Observed amount'}]}
    source = {'doc_id': 'review.annual', 'issuer': 'Review Fixture', 'title': 'Synthetic independent review source',
        'url': 'https://example.invalid/independent-review', 'period': 'FY2025',
        'document_type': 'annual_report', 'page_count': 1,
        'sha256': source_hash or 'c' * 64, 'pages_sha256': hashlib.sha256(text.encode()).hexdigest()}
    return SourceBundle(task, {'review.annual': source}, {('review.annual', 1): text})


def function(name, arguments, call_id):
    return {'id': call_id, 'type': 'function', 'function': {'name': name,
        'arguments': json.dumps(arguments) if not isinstance(arguments, str) else arguments}}


def response(calls=(), *, prompt=7, completion=5, content=None):
    value = {'choices': [{'index': 0, 'finish_reason': 'tool_calls' if calls else 'stop',
        'message': {'role': 'assistant', 'content': content, 'tool_calls': list(calls)}}],
        'usage': {'prompt_tokens': prompt, 'completion_tokens': completion, 'total_tokens': prompt + completion}}
    return json.dumps(value).encode()


def full_calls():
    return [
        function('write_artifact', {'artifact_id': 'workpaper', 'format': 'json',
            'content': {'source_value': 37, 'scope': 'Synthetic review only'}}, 'work'),
        function('write_artifact', {'artifact_id': 'opinion', 'format': 'markdown',
            'content': 'Source-only review. No unsupported projection.'}, 'memo'),
        function('finish', {'answers': {'observed': {'value': 37, 'unit': 'INR crore',
            'citations': [{'doc_id': 'review.annual', 'page': 1}]}},
            'workpaper_id': 'workpaper', 'memo_id': 'opinion'}, 'submit'),
    ]


class Crash(BaseException):
    pass


class Fixture:
    def __init__(self, root, *, limits=None):
        self.root = root
        self.bundle = fixture_bundle()
        self.limits = limits or DriverLimits()
        self.session = None
        self.driver = None
        self.open(False)

    def open(self, resume):
        self.session = DurableSession(self.root / 'tools.sqlite', 'review_run', self.bundle.known_pages,
            resume=resume, runtime_factory=lambda known_pages, limits=None:
                SourceWorkbench(known_pages, limits=limits, bundle=self.bundle))
        self.driver = ChatDriver(self.root / 'driver.sqlite', self.session, self.bundle,
            model='offline-review-model', resume=resume, limits=self.limits)

    def close(self):
        if self.driver is not None:
            self.driver.close()
        if self.session is not None:
            self.session.close()

    def restart(self):
        self.close()
        self.open(True)


class IndependentDriverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.fx = Fixture(self.root)

    def tearDown(self):
        self.fx.close()
        self.temp.cleanup()

    def no_transport(self, _):
        self.fail('unexpected provider invocation')

    def test_every_durable_save_boundary_recovers_or_stops_without_duplicate_generation(self):
        # One provider response: intent, response, three pending/result commits.
        # before/after each actual SQLite save, including finish acknowledgement.
        self.fx.close()
        for target in range(1, 9):
            for when in ('before', 'after'):
                with self.subTest(target=target, when=when), tempfile.TemporaryDirectory() as directory:
                    f = Fixture(Path(directory))
                    provider_calls = []
                    try:
                        original = f.driver._save
                        writes = 0
                        def crash_save():
                            nonlocal writes
                            writes += 1
                            if writes == target and when == 'before':
                                raise Crash()
                            original()
                            if writes == target and when == 'after':
                                raise Crash()
                        def transport(request):
                            provider_calls.append(request)
                            return response(full_calls())
                        with patch.object(f.driver, '_save', side_effect=crash_save), self.assertRaises(Crash):
                            f.driver.step(transport)
                        calls_before_restart = len(provider_calls)
                        f.restart()
                        result = f.driver.run(transport)
                        uncertain = (target == 1 and when == 'after') or (target == 2 and when == 'before')
                        if uncertain:
                            self.assertEqual(result['state']['status'], 'stopped')
                            self.assertIn('transport_outcome_unknown', result['state']['stop_reason'])
                            self.assertEqual(f.session.snapshot()['calls'], 0)
                            self.assertEqual(len(provider_calls), calls_before_restart)
                        else:
                            self.assertEqual(result['state']['status'], 'completed')
                            self.assertEqual(len(provider_calls), 1)
                            self.assertEqual(f.session.snapshot()['calls'], 3)
                            self.assertEqual(len(f.session.snapshot()['events']), 3)
                            self.assertEqual(len(result['state']['turns']), 1)
                            self.assertEqual(result['state']['reported_tokens'], 12)
                    finally:
                        f.close()

    def test_completed_tool_batch_crash_before_ready_does_not_duplicate_messages(self):
        d = self.fx.driver
        original = d._save
        def crash_ready():
            if d.state['status'] == 'ready':
                raise Crash()
            original()
        with patch.object(d, '_save', side_effect=crash_ready), self.assertRaises(Crash):
            d.step(lambda _: response([function('list_workspace', {}, 'list')]))
        self.fx.restart()
        self.fx.driver.step(self.no_transport)
        messages = copy.deepcopy(self.fx.driver.state['messages'])
        self.assertEqual([m['role'] for m in messages], ['system', 'user', 'assistant', 'tool'])
        self.assertEqual(self.fx.session.snapshot()['calls'], 1)
        sent = []
        self.fx.driver.step(lambda request: sent.append(request) or response(content='Done without structured finish'))
        self.assertEqual(sent[0]['messages'], messages)

    def test_actual_sqlite_failure_before_intent_prevents_transport_and_survives_restart(self):
        d = self.fx.driver
        d.db.execute("CREATE TRIGGER fail_write BEFORE INSERT ON driver BEGIN SELECT RAISE(ABORT,'review injected disk failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            d.step(self.no_transport)
        self.assertEqual(self.fx.session.snapshot()['calls'], 0)
        d.db.execute('DROP TRIGGER fail_write')
        self.fx.restart()
        self.assertEqual(self.fx.driver.state['status'], 'ready')
        self.assertEqual(self.fx.driver.run(lambda _: response(full_calls()))['state']['status'], 'completed')

    def test_actual_sqlite_failure_after_provider_retains_uncertainty_and_never_retries(self):
        d = self.fx.driver
        def transport(_):
            d.db.execute("CREATE TRIGGER fail_write BEFORE INSERT ON driver BEGIN SELECT RAISE(ABORT,'review injected disk failure'); END")
            return response(full_calls())
        with self.assertRaises(sqlite3.IntegrityError):
            d.step(transport)
        self.assertEqual(self.fx.session.snapshot()['calls'], 0)
        d.db.execute('DROP TRIGGER fail_write')
        self.fx.restart()
        result = self.fx.driver.run(self.no_transport)
        self.assertIn('transport_outcome_unknown', result['state']['stop_reason'])
        self.assertEqual(self.fx.session.snapshot()['calls'], 0)

    def test_prior_committed_call_id_with_different_arguments_cannot_alias_recovery(self):
        d = self.fx.driver
        with patch.object(self.fx.session, 'process_line', side_effect=Crash()), self.assertRaises(Crash):
            d.step(lambda _: response([full_calls()[0]]))
        pending = copy.deepcopy(d.state['turns'][0]['pending'])
        wrong = copy.deepcopy(pending)
        wrong['request'] = {'tool': 'list_workspace', 'arguments': {}}
        self.fx.session.process_line(canonical(wrong).encode())
        self.fx.restart()
        with self.assertRaisesRegex(WorkbenchError, 'reused with different arguments'):
            self.fx.driver.step(self.no_transport)
        snap = self.fx.session.snapshot()
        self.assertEqual(snap['calls'], 1)
        self.assertNotIn('workpaper', snap['state']['artifacts'])

    def test_second_unowned_call_in_crash_window_is_rejected_before_replay(self):
        d = self.fx.driver
        original = self.fx.session.process_line
        def extra_then_crash(raw):
            result = original(raw)
            original(canonical({'request_id': 'external_extra', 'request': {'tool': 'list_workspace', 'arguments': {}}}).encode())
            raise Crash()
        with patch.object(self.fx.session, 'process_line', side_effect=extra_then_crash), self.assertRaises(Crash):
            d.step(lambda _: response([full_calls()[0]]))
        d.close()
        with self.assertRaisesRegex(DriverError, 'outside this driver'):
            ChatDriver(self.root / 'driver.sqlite', self.fx.session, self.fx.bundle,
                model='offline-review-model', resume=True)
        self.assertEqual(self.fx.session.snapshot()['calls'], 2)

    def test_token_and_request_limits_survive_restart_and_bound_output_allowance(self):
        self.fx.close()
        with tempfile.TemporaryDirectory() as directory:
            f = Fixture(Path(directory), limits=DriverLimits(max_provider_requests=2,
                max_reported_tokens=25, max_completion_tokens_per_request=8))
            try:
                requests = []
                for _ in range(2):
                    f.driver.step(lambda request: requests.append(request) or
                        response([function('list_workspace', {}, 'same-id')], prompt=7, completion=5))
                    f.restart()
                self.assertEqual([r['max_tokens'] for r in requests], [8, 8])
                result = f.driver.run(self.no_transport)
                self.assertEqual(result['state']['stop_reason'], 'provider_request_limit')
                self.assertEqual(result['state']['reported_tokens'], 24)
                self.assertEqual(f.session.snapshot()['calls'], 2)
            finally:
                f.close()
        with tempfile.TemporaryDirectory() as directory:
            f = Fixture(Path(directory), limits=DriverLimits(max_reported_tokens=14, max_completion_tokens_per_request=8))
            try:
                f.driver.step(lambda _: response([function('list_workspace', {}, 'first')]))
                f.restart()
                requests = []
                result = f.driver.step(lambda request: requests.append(request) or
                    response([function('list_workspace', {}, 'second')], prompt=2, completion=1))
                self.assertEqual(requests[0]['max_tokens'], 2)
                self.assertEqual(result['state']['stop_reason'], 'provider_reported_token_limit_exceeded')
                self.assertEqual(result['state']['reported_tokens'], 15)
                self.assertEqual(f.session.snapshot()['calls'], 1)
            finally:
                f.close()

    def test_changed_tools_limits_runtime_code_or_source_fails_resume(self):
        self.fx.driver.close()
        with self.assertRaisesRegex(DriverError, 'identity/checksum'):
            ChatDriver(self.root / 'driver.sqlite', self.fx.session, self.fx.bundle,
                model='offline-review-model', resume=True, limits=DriverLimits(max_provider_requests=3))
        schema = source_catalog()
        schema[0]['description'] += ' altered review contract'
        with patch.object(driver_module, 'source_catalog', return_value=schema), self.assertRaisesRegex(DriverError, 'identity/checksum'):
            ChatDriver(self.root / 'driver.sqlite', self.fx.session, self.fx.bundle,
                model='offline-review-model', resume=True)
        with patch.object(driver_module, 'implementation_digest', return_value='0' * 64), self.assertRaisesRegex(DriverError, 'identity/checksum'):
            ChatDriver(self.root / 'driver.sqlite', self.fx.session, self.fx.bundle,
                model='offline-review-model', resume=True)
        for bundle in (fixture_bundle(text='Changed frozen text'), fixture_bundle(question='Changed task'), fixture_bundle(source_hash='d' * 64)):
            with self.subTest(source=bundle.sha256), self.assertRaisesRegex(DriverError, 'bound to the supplied'):
                ChatDriver(self.root / 'driver.sqlite', self.fx.session, bundle,
                    model='offline-review-model', resume=True)
        self.assertEqual(self.fx.session.snapshot()['calls'], 0)

    def test_nonjson_or_nonfinite_nested_arguments_reject_entire_batch(self):
        self.fx.close()
        bad_arguments = ['{"n":1e999}', '{"n":-Infinity}', '{"a": {"x": 1,"x": 2}}',
            '{"a": ["\\udfff"]}', '{"a": true}\n{"b": false}', '\ufeff{}']
        for bad in bad_arguments:
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as directory:
                f = Fixture(Path(directory))
                try:
                    raw = response([full_calls()[0], function('list_workspace', bad, 'invalid')])
                    result = f.driver.step(lambda _: raw)
                    self.assertEqual(result['state']['status'], 'stopped')
                    self.assertEqual(result['state']['reported_tokens'], 12)
                    self.assertEqual(f.session.snapshot()['calls'], 0)
                    self.assertEqual(bytes.fromhex(result['state']['turns'][0]['response_hex']), raw)
                    f.restart()
                    f.driver.run(self.no_transport)
                finally:
                    f.close()

    def test_driver_checksum_damage_refused_without_rewriting_forensic_rows(self):
        self.fx.driver.step(lambda _: response([function('list_workspace', {}, 'list')]))
        self.fx.driver.close()
        with sqlite3.connect(self.root / 'driver.sqlite') as db:
            config, state, checksum = db.execute('SELECT config,state,checksum FROM driver').fetchone()
            db.execute('UPDATE driver SET state=?', (state.replace('ready', 'bogus'),))
            damaged = db.execute('SELECT config,state,checksum FROM driver').fetchone()
        with self.assertRaisesRegex(DriverError, 'identity/checksum'):
            ChatDriver(self.root / 'driver.sqlite', self.fx.session, self.fx.bundle,
                model='offline-review-model', resume=True)
        with sqlite3.connect(self.root / 'driver.sqlite') as db:
            self.assertEqual(db.execute('SELECT config,state,checksum FROM driver').fetchone(), damaged)
        self.assertEqual(self.fx.session.snapshot()['calls'], 1)

    def test_received_response_batch_remains_exact_after_restart(self):
        d = self.fx.driver
        raw = response([function('write_artifact', {'artifact_id': 'unicode_memo', 'format': 'markdown',
            'content': 'INR ₹, हिन्दी, U+2028:\u2028end'}, 'unicode-id-₹')])
        with patch.object(d, '_dispatch', side_effect=Crash()), self.assertRaises(Crash):
            d.step(lambda _: raw)
        self.fx.restart()
        r = self.fx.driver.step(self.no_transport)
        self.assertEqual(bytes.fromhex(r['state']['turns'][0]['response_hex']), raw)
        self.assertEqual(r['state']['turns'][0]['response_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.fx.session.snapshot()['state']['artifacts']['unicode_memo']['content'], 'INR ₹, हिन्दी, U+2028:\u2028end')
        self.assertEqual(r['state']['messages'][-1]['tool_call_id'], 'unicode-id-₹')

    def test_real_process_death_recovers_saved_results_and_never_reissues_uncertain_generation(self):
        # Each fixture lives only in a fresh temporary directory; os._exit skips
        # Python cleanup, so another process must reopen both actual journals.
        self.fx.close()
        script = '''
import json, os, pathlib, sys
sys.path.insert(0, sys.argv[1])
from test_independent_driver import Fixture, fixture_bundle, response, full_calls
from finance_workbench.adapter import DurableSession
from finance_workbench.sources import SourceWorkbench
from ifb_provider_driver import ChatDriver, DriverLimits
root, mode, boundary = pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4]
if mode == 'crash':
    f = Fixture(root)
    if boundary == 'intent':
        original = f.driver._save
        def save():
            original()
            if f.driver.state['status'] == 'awaiting_provider': os._exit(41)
        f.driver._save = save
    elif boundary == 'response':
        f.driver._dispatch = lambda: os._exit(42)
    elif boundary == 'tool':
        original = f.session.process_line
        def execute(raw):
            original(raw)
            os._exit(43)
        f.session.process_line = execute
    def transport(_):
        with (root/'provider_calls.txt').open('a') as stream:
            stream.write('provider invocation\\n'); stream.flush(); os.fsync(stream.fileno())
        return response(full_calls())
    f.driver.step(transport)
    raise AssertionError('crash hook did not execute')
bundle = fixture_bundle()
session = DurableSession(root/'tools.sqlite', 'review_run', bundle.known_pages, resume=True,
    runtime_factory=lambda known_pages, limits=None: SourceWorkbench(known_pages, limits=limits, bundle=bundle))
driver = ChatDriver(root/'driver.sqlite', session, bundle, model='offline-review-model', resume=True)
def forbidden(_): raise AssertionError('recovery called provider')
result = driver.run(forbidden)
print(json.dumps({'status':result['state']['status'], 'reason':result['state']['stop_reason'],
    'calls':session.snapshot()['calls'], 'turns':len(result['state']['turns'])}))
driver.close(); session.close()
'''
        for boundary, exit_code in [('intent', 41), ('response', 42), ('tool', 43)]:
            with self.subTest(boundary=boundary), tempfile.TemporaryDirectory() as directory:
                command = [sys.executable, '-c', script, str(HERE), directory]
                crashed = subprocess.run([*command, 'crash', boundary], capture_output=True, timeout=10)
                self.assertEqual(crashed.returncode, exit_code, crashed.stderr)
                resumed = subprocess.run([*command, 'resume', boundary], capture_output=True, timeout=10)
                self.assertEqual(resumed.returncode, 0, resumed.stderr)
                result = json.loads(resumed.stdout)
                calls_file = Path(directory) / 'provider_calls.txt'
                if boundary == 'intent':
                    self.assertEqual(result['status'], 'stopped')
                    self.assertIn('transport_outcome_unknown', result['reason'])
                    self.assertEqual(result['calls'], 0)
                    self.assertFalse(calls_file.exists())
                else:
                    self.assertEqual(result['status'], 'completed')
                    self.assertEqual(result['calls'], 3)
                    self.assertEqual(calls_file.read_text(), 'provider invocation\n')
                self.assertEqual(result['turns'], 1)

    def test_provider_transport_cannot_mutate_saved_request_through_its_argument(self):
        d = self.fx.driver
        original_briefing = canonical(self.fx.bundle.briefing())
        def transport(request):
            request['model'] = 'mutated-model'
            request['messages'][1]['content'] = 'mutated briefing'
            request['tools'][0]['function']['description'] = 'mutated schema'
            return response([function('list_workspace', {}, 'call')])
        result = d.step(transport)
        saved_request = result['state']['turns'][0]['request']
        self.assertEqual(saved_request['model'], 'offline-review-model')
        self.assertEqual(saved_request['messages'][1]['content'], original_briefing)
        self.assertEqual(saved_request['tools'], result['config']['tools'])
        self.assertNotIn('mutated', canonical(result))


if __name__ == '__main__':
    unittest.main(verbosity=2)
