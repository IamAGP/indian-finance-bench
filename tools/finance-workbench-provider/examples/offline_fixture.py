"""Scripted protocol/persistence example. No model, HTTP client or score."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from finance_workbench.adapter import DurableSession
from finance_workbench.sources import SourceBundle, SourceWorkbench
from ifb_provider_driver import ChatDriver


def synthetic_bundle():
    text = 'Synthetic fixture only. Cash 100. Restricted deposits 20. INR crore.'
    task = {'task_id': 'offline_fixture', 'issuer': 'Synthetic Fixture',
        'family': 'financial_reporting', 'question': 'Prepare a cited workpaper and memo for available cash.',
        'split': 'dev', 'track': 'frozen_corpus', 'source_ids': ['fixture.annual'],
        'group_id': 'offline_fixture', 'answer_schema': [
            {'field': 'available_cash', 'kind': 'number', 'unit': 'INR crore', 'description': 'Available cash'}]}
    metadata = {'doc_id': 'fixture.annual', 'issuer': 'Synthetic Fixture', 'title': 'Synthetic cash fixture',
        'url': 'https://example.invalid/offline-fixture', 'period': 'FY2025', 'document_type': 'fixture',
        'page_count': 1, 'sha256': 'a' * 64, 'pages_sha256': hashlib.sha256(text.encode()).hexdigest()}
    return SourceBundle(task, {'fixture.annual': metadata}, {('fixture.annual', 1): text})


def function(name, arguments, identifier):
    return {'id': identifier, 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(arguments)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New directory; existing paths are refused.')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    def block_network(event, _):
        if event in {'socket.connect', 'socket.getaddrinfo'}:
            raise RuntimeError('Network is prohibited in the scripted fixture')
    sys.addaudithook(block_network)
    bundle = synthetic_bundle()
    fixture_calls = [
        function('read_document', {'doc_id': 'fixture.annual', 'page': 1}, 'read'),
        function('write_artifact', {'artifact_id': 'workpaper', 'format': 'json',
            'content': {'formula': '100 - 20', 'result': 80, 'unit': 'INR crore', 'synthetic': True}}, 'paper'),
        function('write_artifact', {'artifact_id': 'memo', 'format': 'markdown',
            'content': 'Synthetic fixture: available cash is 80 INR crore after excluding restricted deposits.'}, 'memo'),
        function('finish', {'answers': {'available_cash': {'value': 80, 'unit': 'INR crore',
            'citations': [{'doc_id': 'fixture.annual', 'page': 1}]}}, 'workpaper_id': 'workpaper', 'memo_id': 'memo'}, 'finish'),
    ]
    transport_invocations = 0
    def scripted_transport(_):
        nonlocal transport_invocations
        transport_invocations += 1
        if transport_invocations != 1:
            raise AssertionError('Unexpected scripted transport invocation')
        return json.dumps({'choices': [{'index': 0, 'finish_reason': 'tool_calls',
            'message': {'role': 'assistant', 'content': None, 'tool_calls': fixture_calls}}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 10, 'total_tokens': 20}}).encode()
    def session(resume):
        return DurableSession(args.output / 'tools.sqlite', 'offline_fixture', bundle.known_pages,
            resume=resume, runtime_factory=lambda known_pages, limits=None:
                SourceWorkbench(known_pages, limits=limits, bundle=bundle))
    tool_session = session(False)
    driver = None
    try:
        driver = ChatDriver(args.output / 'driver.sqlite', tool_session, bundle, model='scripted-fixture-only')
        receipt = driver.run(scripted_transport)
        snapshot = tool_session.snapshot()
    finally:
        if driver is not None:
            driver.close()
        tool_session.close()
    if receipt['state']['status'] != 'completed' or snapshot['calls'] != 4:
        raise AssertionError('Scripted protocol did not complete')
    tool_session = session(True)
    driver = None
    try:
        driver = ChatDriver(args.output / 'driver.sqlite', tool_session, bundle,
            model='scripted-fixture-only', resume=True)
        replay = driver.run(scripted_transport)
        if replay != receipt or tool_session.snapshot() != snapshot:
            raise AssertionError('Completed replay changed recorded state')
    finally:
        if driver is not None:
            driver.close()
        tool_session.close()
    for name, value in [('driver-receipt.json', receipt), ('workbench-receipt.json', snapshot)]:
        (args.output / name).write_text(json.dumps(value, indent=2) + '\n')
    summary = {'kind': 'Scripted protocol fixture; NOT a model run or financial grade',
        'completed_replay_unchanged': True, 'scripted_transport_invocations': transport_invocations,
        'model_calls': 0, 'network_calls': 0, 'tool_calls': snapshot['calls'],
        'workbench_state_sha256': snapshot['state_sha256']}
    (args.output / 'SUMMARY.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
