"""Reconstruct an evaluator-only private dataset from lawfully obtained sources.

No network or model calls. Input and evaluator reference packages remain
separate. Source quotes are restored locally from hash-pinned page text; they
are not redistributed in the reference package. Originals are hardlinked,
not copied or deleted; destination and originals must share a filesystem.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil

from atomic_publish import owned_staging, publish_noreplace


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def write_rows(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        for value in values:
            stream.write(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) + '\n')


def prepare(packet, references, source_input, originals, destination, submission=None, task_ids=None):
    from india_finance_bench.core import Dataset, read_json, read_jsonl, safe_path

    packet, references, source_input, originals, destination = map(Path,
        (packet, references, source_input, originals, destination))
    if any(destination.resolve().is_relative_to(p.resolve()) for p in (packet, references, source_input, originals)):
        raise ValueError('Private evaluator output must stay outside all input and publishable packages')
    contract = read_json(references / 'contract.json')
    if contract.get('version') != 'professional-evaluator/0.1.0-dev':
        raise ValueError('Unsupported evaluator contract version')
    required = {'tasks_sha256': packet / 'tasks.jsonl',
                'source_lock_sha256': packet / 'source-lock.json',
                'references_sha256': references / 'references.jsonl',
                'workflow_rubrics_sha256': references / 'workflow_rubrics.jsonl'}
    for field, path in required.items():
        if sha(path) != contract[field]:
            raise ValueError(f'Evaluator contract hash mismatch: {field}')
    if sha(source_input / 'tasks.jsonl') != contract['tasks_sha256']:
        raise ValueError('Local input task bytes differ from the evaluator contract')
    public = Dataset.load(source_input, public=True)
    lock = read_json(packet / 'source-lock.json')
    if public.sources != {row['doc_id']: row for row in lock['sources']}:
        raise ValueError('Local source metadata differs from the pinned source lock')
    gold = read_jsonl(references / 'references.jsonl')
    rubrics = read_jsonl(references / 'workflow_rubrics.jsonl')
    if type(contract.get('task_count')) is not int or contract['task_count'] != len(public.tasks):
        raise ValueError('Evaluator task count differs from public input')
    if len(gold) != len(public.tasks) or {g['task_id'] for g in gold} != set(public.tasks):
        raise ValueError('Reference task IDs must match public task IDs exactly')
    if len(rubrics) != len(public.tasks) or {r['task_id'] for r in rubrics} != set(public.tasks):
        raise ValueError('Rubric task IDs must match public task IDs exactly')
    for record in gold:
        for check in record['checks']:
            seen_locations = set()
            for evidence in check['evidence']:
                if not isinstance(evidence, dict) or set(evidence) != {'doc_id', 'page'}:
                    raise ValueError('Published evidence must contain page locators only, never source quotations')
                location = (evidence['doc_id'], evidence['page'])
                if location in seen_locations:
                    raise ValueError('Duplicate evidence page locator in published references')
                seen_locations.add(location)
                if location not in public.pages:
                    raise ValueError('Reference page is outside the local input')
                evidence['quote'] = public.pages[location]['text']
    tasks = [dict(task, status='reviewed', notes='Open development references; independently AI-reviewed, not human expert certified.')
             for task in public.tasks.values()]
    with owned_staging(destination, '.professional-evaluator-') as staging:
        sources = []
        for doc, row in public.sources.items():
            source = copy.deepcopy(row)
            original = originals / f'{doc}.pdf'
            if original.stat().st_size > 128 * 1024 * 1024 or sha(original) != source['sha256']:
                raise ValueError(f'Original PDF hash/size mismatch: {doc}')
            with original.open('rb') as stream:
                if stream.read(5) != b'%PDF-':
                    raise ValueError(f'Original is not a PDF: {doc}')
            source.update(original_path=f'data/sources/originals/{doc}.pdf',
                          pages_path=f'data/sources/pages/{doc}.jsonl', notes='', publication_date_evidence=None)
            dest_original = staging / source['original_path']
            dest_original.parent.mkdir(parents=True, exist_ok=True)
            os.link(original, dest_original)
            dest_pages = staging / source['pages_path']
            dest_pages.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(safe_path(source_input, row['pages_path']), dest_pages)
            sources.append(source)
        write_json(staging / 'data/sources/manifest.json', {'schema_version': '0.1',
            'snapshot_created_at': lock['snapshot_created_at'], 'sources': sources})
        write_rows(staging / 'data/tasks/dev.jsonl', tasks)
        write_rows(staging / 'data/gold/dev.jsonl', gold)
        shutil.copyfile(references / 'workflow_rubrics.jsonl', staging / 'workflow_rubrics.jsonl')
        dataset = Dataset.load(staging)
        if submission is not None:
            from india_finance_bench.grading import Grader
            write_json(staging / 'numeric_grading.json', {
                'result': Grader(dataset).grade_file(Path(submission), task_ids),
                'meaning': 'Deterministic anchor and citation-location checks only; memo/workpaper semantics are not scored.'})
        elif task_ids:
            raise ValueError('--task requires --submission')
        write_json(staging / 'reconstruction_receipt.json', {
            'contract_sha256': sha(references / 'contract.json'), 'source_lock_sha256': contract['source_lock_sha256'],
            'tasks_sha256': contract['tasks_sha256'], 'sources': len(sources), 'tasks': len(tasks),
            'validated_private_core_dataset': dataset.report.valid,
            'quotes_reconstructed_locally': True, 'originals_hardlinked_not_independent_backups': True,
            'semantic_judge_run': False, 'model_api_calls': 0})
        publish_noreplace(staging, destination)
    return {'destination': str(destination), 'tasks': len(tasks), 'sources': len(sources),
            'validated_private_core_dataset': True, 'semantic_judge_run': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ['packet', 'references', 'source-input', 'originals', 'destination']:
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--submission', type=Path)
    parser.add_argument('--task', action='append', dest='task_ids')
    args = parser.parse_args(argv)
    print(json.dumps(prepare(args.packet, args.references, args.source_input,
        args.originals, args.destination, args.submission, args.task_ids), indent=2))


if __name__ == '__main__':
    main()
