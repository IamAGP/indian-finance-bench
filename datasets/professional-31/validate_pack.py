"""Offline integrity/contract checks. No sources, network or model requests."""
import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text().split('\n') if line.strip()]


def installed_package(distribution_name, expected_version, module_name):
    try:
        distribution = importlib.metadata.distribution(distribution_name)
    except importlib.metadata.PackageNotFoundError as error:
        raise ValueError('Required installed distribution is missing: ' + distribution_name) from error
    if distribution.version != expected_version:
        raise ValueError('Installed distribution version differs: ' + distribution_name)
    spec = importlib.util.find_spec(module_name)
    expected_origin = Path(distribution.locate_file(module_name + '/__init__.py')).resolve()
    if spec is None or spec.origin is None or not expected_origin.is_file():
        raise ValueError('Installed package is unavailable: ' + module_name)
    if Path(spec.origin).resolve() != expected_origin:
        raise ValueError('Imported package does not belong to the installed distribution: ' + module_name)
    return expected_origin.parent


def validate(root=ROOT, installed_core=False):
    root = Path(root)
    checksums = {}
    for line in (root / 'SHA256SUMS').read_text().split('\n'):
        if not line:
            continue
        expected, relative = line.split('  ', 1)
        path = root / relative
        if not path.resolve().is_relative_to(root.resolve()) or relative in checksums:
            raise ValueError('Invalid or duplicate checksum path')
        if sha(path) != expected:
            raise ValueError('Package checksum mismatch: ' + relative)
        checksums[relative] = expected
    actual = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()
              and '__pycache__' not in p.parts and p.name != 'SHA256SUMS'}
    if actual != set(checksums):
        raise ValueError('Package file inventory differs from SHA256SUMS')
    compatibility = json.loads((root / 'core-compatibility.json').read_text())
    if installed_core:
        core = installed_package(compatibility['distribution'], compatibility['version'],
                                 'india_finance_bench')
    else:
        core = REPO / 'benchmark/india_finance_bench'
    for filename, expected in compatibility['files_sha256'].items():
        if sha(core / filename) != expected:
            raise ValueError('Core implementation differs: ' + filename)
    environment = json.loads((root / 'environment-identity.json').read_text())
    package_prefix = Path('tools/finance-workbench/finance_workbench')
    workbench = (installed_package(environment['toolkit_distribution'], environment['toolkit_version'],
                                   'finance_workbench') if installed_core else REPO / package_prefix)
    for relative, expected in environment['runtime_files_sha256'].items():
        try:
            package_relative = Path(relative).relative_to(package_prefix)
        except ValueError as error:
            raise ValueError('Invalid workbench identity path') from error
        path = workbench / package_relative
        if (not path.resolve().is_relative_to(workbench.resolve()) or not path.is_file()
                or sha(path) != expected):
            raise ValueError('Workbench implementation differs from pinned runtime identity: ' + relative)
    tasks = rows(root / 'agent-input/tasks.jsonl')
    references = rows(root / 'evaluator/references.jsonl')
    rubrics = rows(root / 'evaluator/workflow_rubrics.jsonl')
    ids = {t['task_id'] for t in tasks}
    if len(ids) != 31 or len(tasks) != 31 or ids != {r['task_id'] for r in references} or ids != {r['task_id'] for r in rubrics}:
        raise ValueError('Task/reference/rubric membership mismatch')
    sources = {s['doc_id']: s for s in json.loads((root / 'agent-input/source-lock.json').read_text())['sources']}
    if len(sources) != 31:
        raise ValueError('Unexpected source count')
    by_id = {task['task_id']: task for task in tasks}
    numbers = categories = 0
    for reference in references:
        task = by_id[reference['task_id']]
        if set(task) != {'task_id','family','issuer','question','split','track','source_ids','answer_schema','group_id'}:
            raise ValueError('Unexpected model-facing task fields')
        if not set(task['source_ids']) <= sources.keys():
            raise ValueError('Unknown assigned source')
        schemas = {item['field']: item for item in task['answer_schema']}
        if set(schemas) != {check['field'] for check in reference['checks']}:
            raise ValueError('Reference fields differ from task schema')
        for check in reference['checks']:
            schema = schemas[check['field']]
            if (check['kind'], check['unit']) != (schema['kind'], schema['unit']):
                raise ValueError('Reference kind/unit mismatch')
            numbers += check['kind'] == 'number'
            categories += check['kind'] != 'number'
            locations = set()
            for evidence in check['evidence']:
                if set(evidence) != {'doc_id','page'}:
                    raise ValueError('Reference evidence contains source payload')
                doc, page = evidence['doc_id'], evidence['page']
                if doc not in task['source_ids'] or type(page) is not int or not 1 <= page <= sources[doc]['page_count']:
                    raise ValueError('Invalid evidence location')
                locations.add((doc,page))
            if len(locations) != len(check['evidence']):
                raise ValueError('Duplicate evidence location')
            for route in check['evidence_sets']:
                if not route or not {(e['doc_id'],e['page']) for e in route} <= locations:
                    raise ValueError('Invalid sufficient evidence route')
    if (numbers, categories) != (141, 1):
        raise ValueError('Unexpected structured-check counts')
    if any(p.suffix in {'.pdf','.sqlite','.png','.jpg'} for p in root.rglob('*')):
        raise ValueError('Source/run payload included in metadata package')
    return {'valid':True,'tasks':31,'numeric_anchors':numbers,'categorical_anchors':categories,
            'source_documents':31,'core_files_verified':len(compatibility['files_sha256']),
            'source_payloads_included':False,'model_api_calls':0,'semantic_judge_run':False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--installed-core', action='store_true',
                        help='Validate installed core and workbench versions and files; no source checkout required.')
    args = parser.parse_args()
    print(json.dumps(validate(installed_core=args.installed_core), indent=2))
