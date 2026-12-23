"""Reproduce the 2.7.0 public question catalog without sources, models or network.

Catalog metadata is not part of the strict core task schema. Evaluated models use
the existing agent-input exporters, never evaluator files or this whole repository.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import tomllib
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
RELEASE = '2.7.0'
BASE_COMMIT = 'b0b76ce00b2f0e9b4f2d18eae92f06c1c019d056'
BASELINE = 'datasets/catalog/snapshots/2.1.0rc4/tasks.jsonl'
BASELINE_MANIFEST = 'datasets/catalog/snapshots/2.1.0rc4/MANIFEST.json'
PRO_TASKS = 'datasets/professional-31/agent-input/tasks.jsonl'
PRO_SOURCES = 'datasets/professional-31/agent-input/source-lock.json'
PROFILES = 'datasets/catalog/EXECUTION_PROFILES.json'
PREVIEW = 'datasets/catalog/snapshots/2.3.0/investigations-100.json'
PRACTICE = 'datasets/catalog/snapshots/2.4.0/practice-100.json'
OPERATIONS = 'datasets/catalog/snapshots/2.5.0/operations-100.json'
MANDATES = 'datasets/catalog/snapshots/2.6.0/mandates-100.json'
ASSIGNMENTS = 'datasets/catalog/snapshots/2.6.0/assignments-100.json'
FRONTIER = 'datasets/catalog/snapshots/2.7.0/frontier-174.json'
PRIOR_HASH = 'd7d4a1e4e437ece6e98283496194e863bc5dcdf14d1af3f59600531b9b5311d8'
PINNED_INPUTS = {
    FRONTIER: '783bbd10a2066a71557bc2284dcfd1e3088ef9bb95f161cc5671b91a23743bf3',
    MANDATES: '33f4f1e326be8e5c7e957c8b1179c021f170f72ea5456583d783c14243fc5092',
    ASSIGNMENTS: 'a69b826cbe256dce26a3f44faf34510767894ca30653f72c773c4a53deb46715',
    OPERATIONS: '2d1aeb611f5b2e541fb97f7230f6dbeaa143a87fec942ee43ecc5b4c385539ab',
    PRACTICE: 'f18ee0f77129e52971ffee18a7e4d32cf0fd51648b706a51c3ee320925b7a1dc',
    PREVIEW: '4a969700fd36c72902f34f914f9d3a32f7bb2b9aa37aaba1ce630dcbefe6928a',
    BASELINE: '8399dfb57a28f111f8c41d389e780679d2c54db43776d2aa53f1c19e1f611ecb',
    PRO_TASKS: 'bb9aefc74fa2ddc5ed8db482e6311ed8b993783ebb1e2cbb310c15bb0379c802',
    PRO_SOURCES: '33f4b21f40072500d1d8c60d66c662e76768f87c0c64a65ff974649c955586a9',
}
PACKAGES = [
    ('datasets/depth6-60', 'data/tasks/dev.jsonl', 'data/gold/dev.jsonl', 'independent_ai_reviewed'),
    ('datasets/depth7-100', 'data/tasks/dev.jsonl', 'data/gold/dev.jsonl', 'independent_ai_reviewed'),
    ('datasets/professional-31', 'agent-input/tasks.jsonl', 'evaluator/references.jsonl', 'independent_ai_blind_reviewed'),
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strict_json(data):
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'Duplicate JSON key: ' + key)
            result[key] = value
        return result
    def invalid_constant(value):
        raise ValueError('Non-finite JSON value: ' + value)
    return json.loads(data, object_pairs_hook=object_pairs, parse_constant=invalid_constant)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()


def jsonl_bytes(rows):
    return ''.join(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + '\n' for row in rows).encode()


def records(raw, key):
    rows = [strict_json(line) for line in raw.decode('utf-8').split('\n') if line.strip()]
    seen = set()
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get(key), str) and row[key], f'Invalid {key}')
        require(row[key] not in seen, f'Duplicate {key}: {row[key]}')
        seen.add(row[key])
    return rows


def validate_previews(rows, batch='investigations_100'):
    count = 174 if batch == 'frontier_174' else 100
    require(isinstance(rows, list) and len(rows) == count, f'Expected {count} development previews')
    allowed = set('answer_schema batch_id batch_label catalog_metadata family group_id issuer question source_ids sources split task_id track'.split())
    for row in rows:
        require(set(row) == allowed and row['batch_id'] == batch and row['split'] == 'dev', 'Invalid preview row')
        meta = row['catalog_metadata']
        require(set(meta) == set('availability collection_release execution_profile exposure_status human_expert_review model_evaluation_status model_selected_tools public_reference_package required_deliverables review_status'.split()), 'Invalid preview metadata')
        require(meta['public_reference_package'] is None and meta['execution_profile'] == 'professional_workbench_text'
                and meta['model_evaluation_status'] == 'not_established_by_catalog'
                and meta['review_status'] == ('draft' if batch == 'frontier_174' else 'ai_reviewed_adjudication_pending'), 'Invalid preview status')
        require(all(not d.startswith('desk_') for d in row['source_ids']), 'Private schedule identifier')
        if batch == 'practice_100':
            require(len(row['source_ids']) == 2 and row['task_id'].startswith('prx_'), 'Invalid practice case')
        prefixes = {'operations_100': 'ops_', 'mandates_100': 'mnd_', 'assignments_100': 'asn_', 'frontier_174': 'fnt_'}
        if batch in prefixes:
            require(len(row['source_ids']) == 2 and row['task_id'].startswith(prefixes[batch]), 'Invalid batch case')
            require(row['group_id'] in row['source_ids'], 'Unknown primary filing')
            require(all(field.get('kind') == 'number' for field in row['answer_schema']), 'Invalid numeric preview field')
        require(row['source_ids'] == [s['id'] for s in row['sources']], 'Unexpected preview sources')
        for source in row['sources']:
            require(set(source) == set('id page_count pages period publication_date sha256 title url'.split())
                    and not source['pages'] and '.invalid' not in source['url'], 'Invalid preview filing')
        for field in row['answer_schema']:
            require(set(field) <= {'description', 'field', 'kind', 'unit'}, 'Invalid preview schema')


def validate_rows(rows, profiles):
    identifiers, questions = set(), set()
    for row in rows:
        task_id = row['task_id']
        question = ' '.join(row['question'].casefold().split())
        require(task_id not in identifiers and question not in questions and question, 'Duplicate/empty task: ' + task_id)
        identifiers.add(task_id)
        questions.add(question)
        schema = row['answer_schema']
        fields = [f['field'] for f in schema]
        require(fields and len(set(fields)) == len(fields), 'Invalid output field membership: ' + task_id)
        for field in schema:
            require(field['kind'] in ('number', 'string', 'set'), 'Unknown field kind: ' + task_id)
            require(isinstance(field['field'], str) and field['field'], 'Invalid field ID: ' + task_id)
            if field['kind'] == 'number':
                require(isinstance(field.get('unit'), str) and field['unit'], 'Missing numeric unit: ' + task_id)
            else:
                require(field.get('unit') is None or isinstance(field['unit'], str), 'Invalid label/set unit: ' + task_id)
        require(isinstance(row['sources'], list) and row['sources'], 'Missing sources: ' + task_id)
        source_ids = [s['id'] for s in row['sources']]
        require(len(source_ids) == len(set(source_ids)), 'Duplicate source: ' + task_id)
        for source in row['sources']:
            parsed = urlsplit(source['url'])
            require(parsed.scheme == 'https' and parsed.hostname and not parsed.username, 'Invalid source URL: ' + task_id)
            require(isinstance(source['pages'], list), 'Invalid page hints: ' + task_id)
            require(all(type(p) is int and p > 0 for p in source['pages']), 'Invalid page hint: ' + task_id)
            if 'sha256' in source:
                require(re.fullmatch('[0-9a-f]{64}', source['sha256']) is not None, 'Invalid source hash: ' + task_id)
        metadata = row['catalog_metadata']
        require(metadata['collection_release'] == RELEASE, 'Wrong collection release: ' + task_id)
        profile = profiles['profiles'][metadata['execution_profile']]
        require(profile['track'] == row['track'], 'Execution profile/modality mismatch: ' + task_id)
        require(metadata['required_deliverables'] == profile['required_deliverables'], 'Deliverable mismatch: ' + task_id)
        require(metadata['model_selected_tools'] is True, 'Model tool-choice contract changed: ' + task_id)
        require(metadata['human_expert_review'] == 'pending', 'Unsupported human certification: ' + task_id)
        require(metadata['exposure_status'] == 'public_development', 'Invalid exposure status: ' + task_id)


def build(root=ROOT):
    inputs = {}

    def read(path):
        raw = (root / path).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if path in PINNED_INPUTS:
            require(digest == PINNED_INPUTS[path], 'Frozen input differs: ' + path)
        inputs[path] = {'sha256': digest, 'bytes': len(raw)}
        return raw

    baseline_raw = read(BASELINE)
    baseline = records(baseline_raw, 'task_id')
    baseline_manifest = strict_json(read(BASELINE_MANIFEST))
    require(len(baseline) == 2295 == baseline_manifest['tasks'], 'Wrong baseline membership')
    require(baseline_manifest['sha256'] == hashlib.sha256(baseline_raw).hexdigest(), 'Baseline manifest mismatch')
    professional = records(read(PRO_TASKS), 'task_id')
    source_lock = strict_json(read(PRO_SOURCES))
    sources = {s['doc_id']: s for s in source_lock['sources']}
    require(len(professional) == 31 and len(sources) == len(source_lock['sources']) == 31, 'Wrong professional membership')
    profiles = strict_json(read(PROFILES))
    require(profiles['collection_release'] == RELEASE, 'Profile release mismatch')
    public_release = strict_json(read('datasets/professional-31/PUBLIC_RELEASE.json'))
    require(set(public_release['accepted_task_ids']) == {t['task_id'] for t in professional}, 'Professional accepted membership differs')
    read('datasets/professional-31/evaluator/workflow_rubrics.jsonl')
    read('datasets/professional-31/review_provenance.json')
    read('datasets/professional-31/agent-input/track.json')
    read('datasets/professional-31/core-compatibility.json')
    read('datasets/professional-31/environment-identity.json')
    component_versions = {
        'core': tomllib.loads(read('benchmark/pyproject.toml').decode())['project']['version'],
        'finance_workbench': tomllib.loads(read('tools/finance-workbench/pyproject.toml').decode())['project']['version'],
        'provider_driver': tomllib.loads(read('tools/finance-workbench-provider/pyproject.toml').decode())['project']['version'],
        'evidence_desk': strict_json(read('apps/evidence-desk/package.json'))['version'],
        'original_professional_track': strict_json(read('datasets/professional-31/agent-input/track.json'))['version'],
    }
    require(component_versions == {'core': '2.0.0rc1+jsonl20261211', 'finance_workbench': '0.1.0.dev0', 'provider_driver': '0.1.0.dev0', 'evidence_desk': '0.3.6', 'original_professional_track': '0.1.0-dev'}, 'Component versions changed during catalog consolidation')
    reference_map, coverage = {}, []
    for package, task_path, reference_path, status in PACKAGES:
        package_tasks = records(read(package + '/' + task_path), 'task_id')
        references = records(read(package + '/' + reference_path), 'task_id')
        task_map = {t['task_id']: t for t in package_tasks}
        reference_ids = {r['task_id'] for r in references}
        require(set(task_map) == reference_ids, 'Reference membership differs: ' + package)
        field_count = 0
        for ref in references:
            task_id = ref['task_id']
            require(task_id not in reference_map, 'Reference package overlap: ' + task_id)
            task = task_map[task_id]
            checks = ref['checks']
            schema = {f['field']: (f['kind'], f.get('unit')) for f in task['answer_schema']}
            check_schema = {c['field']: (c['kind'], c.get('unit')) for c in checks}
            require(len(check_schema) == len(checks) and schema == check_schema, 'Reference/schema mismatch: ' + task_id)
            field_count += len(checks)
            reference_map[task_id] = {'package': package, 'review_status': status, 'task': task}
        coverage.append({'package': package, 'task_records': task_path, 'reference_records': reference_path,
                         'task_count': len(package_tasks), 'answer_field_count': field_count,
                         'task_ids': sorted(task_map), 'human_expert_review': 'pending',
                         'scope': 'Public reference records; original source bytes and extraction/quotes must be reconstructed separately.'})
    rows = []
    for original in baseline + professional:
        row = deepcopy(original)
        task_id = row['task_id']
        require('catalog_metadata' not in row, 'Input already has consolidation metadata: ' + task_id)
        is_professional = task_id in {t['task_id'] for t in professional}
        profile_id = 'finance_workbench_text_v0_1' if is_professional else 'core_raw_page_visual' if row['track'] == 'raw_page_visual' else 'core_text'
        ref = reference_map.get(task_id)
        if ref:
            for field in ('task_id', 'question', 'issuer', 'family', 'track', 'answer_schema'):
                require(row[field] == ref['task'][field], 'Catalog/reference task semantics differ: ' + task_id + '.' + field)
        if is_professional:
            row['batch_id'] = 'professional31'
            row['batch_label'] = 'Professional investigations · 31'
            require(all(s in sources for s in row['source_ids']), 'Unknown professional source: ' + task_id)
            row['sources'] = [
                {'id': source_id, 'title': sources[source_id]['title'], 'url': sources[source_id]['url'],
                 'pages': [], 'sha256': sources[source_id]['sha256'], 'page_count': sources[source_id]['page_count'],
                 'period': sources[source_id].get('period'), 'publication_date': sources[source_id].get('publication_date')}
                for source_id in row['source_ids']
            ]
        row['catalog_metadata'] = {
            'collection_release': RELEASE,
            'execution_profile': profile_id,
            'model_selected_tools': True,
            'required_deliverables': profiles['profiles'][profile_id]['required_deliverables'],
            'review_status': ref['review_status'] if ref else 'historical_mixed_ai_review',
            'human_expert_review': 'pending',
            'model_evaluation_status': 'not_run' if is_professional else 'not_established_by_catalog',
            'public_reference_package': ref['package'] if ref else None,
            'exposure_status': 'public_development',
        }
        rows.append(row)
    historical_count = 0
    for path, batch in [(PREVIEW, 'investigations_100'), (PRACTICE, 'practice_100'), (OPERATIONS, 'operations_100'), (MANDATES, 'mandates_100'), (ASSIGNMENTS, 'assignments_100')]:
        historical = strict_json(read(path))
        validate_previews(historical, batch)
        for row in historical:
            row['catalog_metadata']['collection_release'] = RELEASE
        rows.extend(historical)
        historical_count += len(historical)
    prior = deepcopy(rows)
    for row in prior:
        row['catalog_metadata']['collection_release'] = '2.6.0'
    require(hashlib.sha256(jsonl_bytes(prior)).hexdigest() == PRIOR_HASH, 'Previous catalog changed')
    additions = {}
    for path, batch in [(FRONTIER, 'frontier_174')]:
        previews = strict_json(read(path))
        validate_previews(previews, batch)
        rows.extend(previews)
        additions[batch] = len(previews)
    validate_rows(rows, profiles)
    require(len(rows) == 3000, 'Wrong consolidated membership')
    require(len({t['task_id'] for t in baseline} & {t['task_id'] for t in professional}) == 0, 'Task IDs overlap')
    require(set(reference_map) <= {r['task_id'] for r in rows}, 'Reference outside catalog')
    raw = jsonl_bytes(rows)
    counts = {
        'tasks': len(rows), 'answer_fields': sum(len(t['answer_schema']) for t in rows),
        'tracks': dict(sorted(Counter(t['track'] for t in rows).items())),
        'answer_field_kinds': dict(sorted(Counter(f['kind'] for t in rows for f in t['answer_schema']).items())),
        'issuer_comparison_labels': len({t['issuer'] for t in rows}),
        'distinct_source_ids': len({s['id'] for t in rows for s in t['sources']}),
        'execution_profiles': dict(sorted(Counter(t['catalog_metadata']['execution_profile'] for t in rows).items())),
        'batches': dict(sorted(Counter(t['batch_id'] for t in rows).items())),
    }
    require(counts['answer_fields'] == 10463 and counts['tracks'] == {'frozen_corpus': 2480, 'raw_page_visual': 520}, 'Unexpected schema/modality counts')
    require(len(reference_map) == 191 and sum(p['answer_field_count'] for p in coverage) == 645, 'Unexpected public reference coverage')
    manifest = {
        'release': RELEASE, 'tasks': len(rows), 'sha256': hashlib.sha256(raw).hexdigest(),
        'unscored_investigation_previews': historical_count + sum(additions.values()),
        'scope': 'Includes 674 unscored development previews without schedules or keys. Unified public development question catalog. Complete public reference records cover 191 of 3000 tasks. Source bodies are excluded. Task depth and review status vary.',
        'origin': baseline_manifest['origin'], 'snapshot_date': '2026-12-23',
        'model_evaluation_included': False, 'counts': counts,
        'public_reference_task_count': len(reference_map), 'public_reference_answer_fields': 645,
        'catalog_only_task_count': len(rows) - len(reference_map),
        'human_expert_review': 'pending', 'semantic_judge_calibrated': False,
        'consolidation_manifest': 'CONSOLIDATION.json', 'execution_profiles': 'EXECUTION_PROFILES.json',
    }
    consolidation = {
        'schema_version': 1, 'collection_release': RELEASE, 'parent_public_commit': BASE_COMMIT,
        'inputs': dict(sorted(inputs.items())), 'counts': counts,
        'baseline_preservation': {'tasks': 2295, 'original_fields_unchanged': True, 'only_added_field': 'catalog_metadata', 'snapshot_path': BASELINE},
        'previous_catalog': {'release': '2.6.0', 'tasks': len(prior), 'sha256': PRIOR_HASH, 'only_changed_field': 'catalog_metadata.collection_release'},
        'investigation_addition': {'batches': additions, 'tasks': sum(additions.values()), 'status': 'unscored_development_preview', 'schedules_included': False, 'keys_included': False},
        'professional_addition': {'tasks': 31, 'original_agent_input_fields_unchanged': True, 'source_page_hints': 'empty; not derived from references', 'component_dataset_version': public_release['dataset_version']},
        'component_versions': component_versions,
        'public_reference_coverage': {'tasks': len(reference_map), 'answer_fields': 645, 'catalog_only_tasks': len(rows)-len(reference_map), 'packages': coverage, 'complete_for_catalog': False},
        'execution_profiles_sha256': inputs[PROFILES]['sha256'],
        'catalog_sha256': manifest['sha256'],
        'model_evaluation_performed': False, 'human_expert_review': 'pending', 'semantic_judge_calibrated': False,
        'input_boundary': 'This is a browsing catalog, not the strict core task schema. Use component agent-input exporters and do not expose evaluator packages to solvers.',
        'independence_boundary': 'Catalog membership does not establish independent issuer/report/mechanism samples or a hidden holdout.',
    }
    return {'tasks.jsonl': raw, 'MANIFEST.json': json_bytes(manifest), 'CONSOLIDATION.json': json_bytes(consolidation)}


def verify(root=ROOT):
    expected = build(root)
    for name, raw in expected.items():
        require((root / 'datasets/catalog' / name).read_bytes() == raw, 'Consolidated catalog differs from reproducible build: ' + name)
    manifest = strict_json(expected['MANIFEST.json'])
    return {'release': RELEASE, 'catalog_tasks': manifest['tasks'], 'answer_fields': manifest['counts']['answer_fields'],
            'tracks': manifest['counts']['tracks'], 'public_reference_tasks': 191, 'public_reference_fields': 645,
            'catalog_only_tasks': manifest['catalog_only_task_count'], 'reference_membership_and_schema_checked': True,
            'answers_solved': False, 'source_bodies_included': False, 'model_evaluation_performed': False,
            'baseline_original_fields_unchanged': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Compare all generated files without changing them')
    args = parser.parse_args()
    if args.check:
        print(json.dumps(verify(), indent=2))
    else:
        for name, data in build().items():
            (ROOT / 'datasets/catalog' / name).write_bytes(data)
        print(json.dumps(verify(), indent=2))


if __name__ == '__main__':
    main()
