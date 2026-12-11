"""Synthetic files consumed by the real optional public benchmark loader."""
import hashlib
import json
from pathlib import Path


def make_public_export(root: Path):
    root.mkdir(parents=True,exist_ok=True)
    (root/'pages').mkdir()
    task={'task_id':'cash_fixture','family':'financial_reporting','issuer':'Synthetic Co',
          'question':'Compute cash less restricted deposits. This is a synthetic CLI fixture.',
          'split':'dev','track':'frozen_corpus','source_ids':['filing.2025'],
          'answer_schema':[{'field':'available','kind':'number','unit':'INR crore','description':'Available cash'}],
          'group_id':'synthetic_cash'}
    raw=(json.dumps({'doc_id':'filing.2025','page':1,'text':'Consolidated cash is 100. Restricted deposits are 20.'})+'\n').encode()
    (root/'pages'/'filing.jsonl').write_bytes(raw)
    source={'doc_id':'filing.2025','issuer':'Synthetic Co','title':'Synthetic annual report',
            'url':'https://example.invalid/annual.pdf','period':'FY2025','document_type':'annual_report',
            'sha256':'0'*64,'pages_sha256':hashlib.sha256(raw).hexdigest(),'page_count':1,
            'pages_path':'pages/filing.jsonl','retrieved_at':'2026-12-11T00:00:00Z',
            'publication_date':'2025-05-20','rights_status':'Synthetic test fixture',
            'redistribution_allowed':False,'terms_url':None}
    (root/'manifest.json').write_text(json.dumps({'schema_version':'0.1','snapshot_created_at':'2026-12-11T00:00:00Z',
        'export_kind':'local_agent_input','sources':[source]}))
    (root/'tasks.jsonl').write_text(json.dumps(task)+'\n')
    return task
