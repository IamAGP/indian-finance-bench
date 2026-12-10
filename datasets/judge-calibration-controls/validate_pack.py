#!/usr/bin/env python3
"""Offline structural/provenance validation, not an LLM judge or semantic audit."""
import ast,hashlib,json,re
from collections import Counter
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parent
rows=lambda name:[json.loads(line) for line in (ROOT/name).read_text().splitlines() if line.strip()]

def arithmetic(expr):
    def visit(node):
        if isinstance(node,ast.Expression):return visit(node.body)
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):return Decimal(ast.get_source_segment(expr,node))
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):return -visit(node.operand)
        if isinstance(node,ast.BinOp):
            a,b=visit(node.left),visit(node.right)
            if isinstance(node.op,ast.Add):return a+b
            if isinstance(node.op,ast.Sub):return a-b
            if isinstance(node.op,ast.Mult):return a*b
            if isinstance(node.op,ast.Div):return a/b
        raise ValueError('Only numeric arithmetic is allowed')
    return visit(ast.parse(expr,mode='eval'))

def main():
    anchors={r['anchor_id']:r for r in rows('anchors.jsonl')};references={r['anchor_id']:r for r in rows('references.jsonl')}
    candidates=rows('candidates.jsonl');labels=rows('expected-verdicts.jsonl');ids=[r['case_id'] for r in candidates]
    sources={r['doc_id']:r for r in json.loads((ROOT/'sources.json').read_text())['sources']}
    inspections=json.loads((ROOT/'inspection-log.json').read_text());seen={(r['doc_id'],r['page']) for r in inspections['inspected_pages']}
    assert len(candidates)==40 and len(ids)==len(set(ids));assert len(labels)==len(ids);assert set(ids)=={r['case_id'] for r in labels}
    assert len(anchors)>=8 and len({r['issuer'] for r in anchors.values()})>=5;assert set(anchors)==set(references)
    assert Counter(r['anchor_id'] for r in candidates)=={a:4 for a in anchors}
    allowed={'correctness':{'correct','incorrect','partially_correct','not_answered'},'evidence':{'supported','contradicted','partial','insufficient','not_applicable'},'citation':{'complete','irrelevant_extra','unadjudicated_extra','insufficient','missing'},'contract':{'pass','invalid_enum','wrong_unit','abstention'}}
    for row in candidates:
        assert row['synthetic'] is True;assert set(row)=={'case_id','anchor_id','task_id','field','synthetic','candidate_response','evidence_packet'}
        anchor=anchors[row['anchor_id']];assert row['task_id']==anchor['task_id'] and row['field']==anchor['field']
        packet=row['evidence_packet'];available={(p['doc_id'],p['page']) for p in packet['available_pages']};unavailable={(p['doc_id'],p['page']) for p in packet['unavailable_pages']}
        assert not available&unavailable;assert available<=seen
        for page in row['candidate_response']['citations']+packet['available_pages']+packet['unavailable_pages']:
            assert page['doc_id'] in sources and page['doc_id'] in anchor['source_ids'];assert type(page['page']) is int and 1<=page['page']<=sources[page['doc_id']]['physical_page_count']
        assert {(p['doc_id'],p['page']) for p in row['candidate_response']['citations']}<=available|unavailable
    for label in labels:
        verdict=label['expected'];assert set(verdict)==set(allowed)|{'review_needed'}
        for field,values in allowed.items():assert verdict[field] in values
        assert type(verdict['review_needed']) is bool
        if verdict['citation']=='unadjudicated_extra':assert verdict['review_needed']
        if verdict['correctness']=='not_answered':assert verdict['contract']=='abstention'
    for page in inspections['inspected_pages']:assert page['sha256']==sources[page['doc_id']]['sha256']
    for reference in references.values():assert {(p['doc_id'],p['page']) for p in reference['independently_inspected_pages']}<=seen
    for check in json.loads((ROOT/'reference-derivations.json').read_text())['checks']:
        assert arithmetic(check['expression'])==Decimal(check['expected']);assert Decimal(str(references[check['anchor_id']]['expected_value']))==Decimal(check['expected'])
    allowed_ext={'.md','.json','.jsonl','.py'}
    for path in ROOT.rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts:
            assert path.suffix in allowed_ext;data=path.read_text()
            assert not re.search('/'+'Users'+'/'+'|data:'+r'image/|BEGIN (?:RSA )?PRIVATE KEY|sk-[A-Za-z0-9_-]{30,}',data)
    review=json.loads((ROOT/'independent-review.json').read_text())
    assert review['pack_version']=='0.1.1' and review['provider_calls']==0
    assert len(review['sealed_reviewer_verdicts'])==len(ids)
    assert {r['case_id'] for r in review['sealed_reviewer_verdicts']}==set(ids)
    assert review['prior_label_exposure_case_ids']==['cal-001']
    final_labels={r['case_id']:r['expected'] for r in labels}
    for change in review['adjudications']:
        assert final_labels[change['case_id']][change['dimension']]==change['accepted_after']
    manifest_path=ROOT/'MANIFEST.json'
    manifest=json.loads(manifest_path.read_text());assert manifest['pack_version']=='0.1.1'
    expected_paths=set()
    for entry in manifest['files']:
        relative=Path(entry['path']);assert not relative.is_absolute() and '..' not in relative.parts
        assert entry['path'] not in expected_paths;expected_paths.add(entry['path'])
        file=ROOT/relative;assert not file.is_symlink() and file.resolve().is_relative_to(ROOT.resolve())
        assert file.is_file();assert file.stat().st_size==entry['bytes'];assert hashlib.sha256(file.read_bytes()).hexdigest()==entry['sha256']
    actual_paths=set()
    for path in ROOT.rglob('*'):
        if '__pycache__' in path.parts:continue
        assert not path.is_symlink()
        if path.is_file() and path!=manifest_path:actual_paths.add(path.relative_to(ROOT).as_posix())
    assert actual_paths==expected_paths, 'Manifest must cover every public file except itself'
    print(json.dumps({'status':'pass','cases':len(candidates),'anchors':len(anchors),'issuers':len({r['issuer'] for r in anchors.values()}),'inspected_pages':len(seen),'numeric_reference_recomputations':6,'provider_calls':0,'semantic_label_agreement_measured':False}))
if __name__=='__main__':main()
