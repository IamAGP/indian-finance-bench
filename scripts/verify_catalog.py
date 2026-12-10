"""Verify the public question snapshot; this is not answer or source adjudication."""
from pathlib import Path
import hashlib
import json
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1] / 'datasets' / 'catalog'

def verify():
    manifest = json.loads((ROOT / 'MANIFEST.json').read_text())
    raw = (ROOT / 'tasks.jsonl').read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest['sha256']:
        raise ValueError('Catalog checksum differs from its snapshot manifest')
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if len(rows) != manifest['tasks']:
        raise ValueError('Catalog count differs from its snapshot manifest')
    ids, questions = set(), set()
    for row in rows:
        identifier = row['task_id']
        question = ' '.join(row['question'].casefold().split())
        if identifier in ids or question in questions or not question:
            raise ValueError('Duplicate identity/question or empty question: ' + identifier)
        ids.add(identifier)
        questions.add(question)
        fields = [field['field'] for field in row['answer_schema']]
        if not fields or len(fields) != len(set(fields)):
            raise ValueError('Invalid output schema: ' + identifier)
        if not row['sources'] or any(urlparse(s['url']).scheme != 'https' for s in row['sources']):
            raise ValueError('Missing official source URL: ' + identifier)
    return {'release': manifest['release'], 'catalog_tasks': len(rows), 'answer_keys_checked': False, 'source_bodies_included': False}

if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
