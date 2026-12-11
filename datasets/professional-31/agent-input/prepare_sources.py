"""Reconstruct a LOCAL public-input packet; never exports private grading data.

Use --originals for hash-pinned PDFs already obtained from official sources.
--fetch explicitly requests downloading issuer PDFs. This does not establish
redistribution rights. Keep the resulting local packet outside published Git.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from atomic_publish import owned_staging, publish_noreplace

MAX_PDF_BYTES = 128 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def extract(raw, doc_id, profile):
    import pymupdf
    if pymupdf.VersionBind != '2.2':
        raise ValueError('Exact snapshot reproduction requires PyMuPDF==2.2')
    rows = []
    with pymupdf.open(stream=raw, filetype='pdf') as document:
        for page_number, page in enumerate(document, 1):
            extracted = page.get_text(sort=True)
            if profile == 'ascii_rstrip_sorted':
                text = '\n'.join(re.sub(r'[ \t]+', ' ', x).rstrip() for x in extracted.splitlines()).strip()
            elif profile == 'unicode_strip_sorted':
                text = '\n'.join(re.sub(r'[^\S\n]+', ' ', x).strip() for x in extracted.splitlines()).strip()
            elif profile == 'ascii_strip_printed_null':
                text = '\n'.join(re.sub(r'[\t ]+', ' ', x).strip() for x in extracted.splitlines()).strip()
            elif profile == 'ascii_lines_strip_sorted_printed_null':
                text = '\n'.join(re.sub(r'[ \t]+', ' ', x).strip() for x in extracted.splitlines())
            elif profile in {'raw_sorted_printed_null', 'raw_sorted_printed_null_ascii'}:
                text = extracted
            else:
                raise ValueError('Unknown extraction reproduction profile')
            row = {'doc_id': doc_id, 'page': page_number}
            if profile in {'ascii_strip_printed_null', 'ascii_lines_strip_sorted_printed_null', 'raw_sorted_printed_null', 'raw_sorted_printed_null_ascii'}:
                row['printed_page'] = None
            row['text'] = text
            rows.append(row)
    return ''.join(json.dumps(x, ensure_ascii=profile == 'raw_sorted_printed_null_ascii', sort_keys=profile != 'ascii_strip_printed_null') + '\n' for x in rows).encode('utf-8'), len(rows)


def prepare(packet, destination, originals=None, fetch=False, verified_cache=None):
    from india_finance_bench.core import Dataset, safe_path
    packet, destination = Path(packet), Path(destination)
    if destination.resolve().is_relative_to(packet.resolve()):
        raise ValueError('Local source input must stay outside the publishable metadata packet')
    if verified_cache is not None and destination.resolve().is_relative_to(Path(verified_cache).resolve()):
        raise ValueError('New source input must stay outside the verified cache')
    lock = json.loads((packet / 'source-lock.json').read_text())
    cached = Dataset.load(Path(verified_cache), public=True) if verified_cache is not None else None
    checks = []
    with owned_staging(destination, '.professional-input-') as staging:
        for source in lock['sources']:
            doc = source['doc_id']
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', doc):
                raise ValueError('Invalid document ID')
            if originals is not None:
                path = originals / f'{doc}.pdf'
                if path.stat().st_size > MAX_PDF_BYTES:
                    raise ValueError('PDF exceeds size bound')
                raw = path.read_bytes()
            elif fetch:
                url = urlsplit(source['url'])
                if url.scheme != 'https' or not url.hostname or url.username or url.password:
                    raise ValueError('Source URL must be credential-free HTTPS')
                request = Request(source['url'], headers={'User-Agent': 'Mozilla/5.0 (public financial filing reproducibility)'})
                with urlopen(request, timeout=60) as response:
                    if urlsplit(response.url).scheme != 'https':
                        raise ValueError('Source redirected away from HTTPS')
                    raw = response.read(MAX_PDF_BYTES + 1)
            else:
                raise ValueError('Supply --originals or explicitly select --fetch')
            if len(raw) > MAX_PDF_BYTES or not raw.startswith(b'%PDF-') or sha(raw) != source['sha256']:
                raise ValueError(f'Original PDF hash/type/size mismatch for {doc}; new issuer bytes are not silently accepted')
            cached_source = cached.sources.get(doc) if cached is not None else None
            reusable = cached_source is not None and all(cached_source[k] == source[k]
                for k in ['sha256', 'pages_sha256', 'page_count'])
            if reusable:
                data = safe_path(Path(verified_cache), cached_source['pages_path']).read_bytes()
                count = cached_source['page_count']
            else:
                data, count = extract(raw, doc, lock['reproduction_profiles'][doc])
            if sha(data) != source['pages_sha256'] or count != source['page_count']:
                raise ValueError(f'Extracted snapshot mismatch for {doc}; inspect version/profile rather than replacing the lock')
            relative = Path(source['pages_path'])
            if relative != Path('pages') / f'{doc}.jsonl':
                raise ValueError('Unexpected pages path in source lock')
            path = staging / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            checks.append({'doc_id': doc, 'original_sha256': sha(raw), 'pages_sha256': sha(data), 'page_count': count,
                'method': 'verified_cached_extraction' if reusable else 'reextracted_from_original'})
        shutil.copyfile(packet / 'tasks.jsonl', staging / 'tasks.jsonl')
        (staging / 'manifest.json').write_text(json.dumps({'schema_version': '0.1',
            'export_kind': 'local_agent_input', 'snapshot_created_at': lock['snapshot_created_at'],
            'sources': lock['sources']}, indent=2, ensure_ascii=False) + '\n')
        (staging / 'reproduction-receipt.json').write_text(json.dumps({'sources': checks,
            'original_pdfs_included': False, 'paid_model_calls': 0,
            'purpose': 'Local agent input only; source redistribution rights not granted.'}, indent=2) + '\n')
        dataset = Dataset.load(staging, public=True)
        if not dataset.report.valid:
            raise ValueError('Public input validation failed')
        publish_noreplace(staging, destination)
        return {'sources': len(checks), 'tasks': len(dataset.tasks), 'destination': str(destination),
                'original_and_extraction_hashes_verified': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--destination', type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--originals', type=Path)
    modes.add_argument('--fetch', action='store_true')
    parser.add_argument('--verified-cache', type=Path,
                        help='Existing public local input; validate its hashes and reuse identical extracted bytes')
    args = parser.parse_args()
    print(json.dumps(prepare(args.packet, args.destination, args.originals, args.fetch, args.verified_cache), indent=2))


if __name__ == '__main__':
    main()
