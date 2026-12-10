#!/usr/bin/env python3
"""Reproduce evidence from a lock, without private workspace files.
Default verifies. --build renders supplied PDFs; --download permits official fetches.
No benchmark answers, credentials or cloud archives are inputs.
"""
from pathlib import Path
from collections import defaultdict
import argparse, hashlib, json, math, re, shutil, sys, tempfile
import urllib.error, urllib.request, urllib.parse
APP = Path(__file__).resolve().parents[1]

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def checked_pdf(path, source):
    if not path.is_file():
        raise ValueError(f'Missing PDF: {source["id"]}. Supply --input-dir or explicitly use --download.')
    if path.stat().st_size != source['pdfBytes'] or digest(path) != source['sha256']:
        raise ValueError(f'PDF size/hash mismatch: {source["id"]}; lock unchanged.')

def coordinate_texts(path):
    import pdfplumber
    texts = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            bands = defaultdict(list)
            for char in page.chars:
                if not char['text'].isspace():
                    for band in range(math.floor(char['top']/10), math.floor(char['bottom']/10)+1):
                        bands[band].append(char)
            def keep(obj):
                if obj['object_type'] != 'char' or not obj['text'].isspace(): return True
                x, y = (obj['x0']+obj['x1'])/2, (obj['top']+obj['bottom'])/2
                return not any(c['x0'] < x < c['x1'] and c['top'] < y < c['bottom'] for c in bands[math.floor(y/10)])
            raw = page.filter(keep).extract_text(x_tolerance=3, y_tolerance=3) or ''
            text = '\n'.join(' '.join(line.split()) for line in raw.splitlines() if line.strip())
            assert ' '.join(raw.split()) == ' '.join(text.split())
            texts.append(text)
    return texts

def validate_lock(lock):
    if lock.get('schemaVersion') != 1 or not isinstance(lock.get('sources'), list) or not 1 <= len(lock['sources']) <= 100:
        raise ValueError('Unsupported or empty source lock')
    ids = set()
    for source in lock['sources']:
        doc_id = source.get('id', '')
        if not isinstance(doc_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,100}', doc_id) or doc_id in ids:
            raise ValueError('Invalid or duplicate source ID')
        ids.add(doc_id)
        for key, maximum in [('pageCount', 1000), ('pdfBytes', 60*1024*1024)]:
            if type(source.get(key)) is not int or not 1 <= source[key] <= maximum:
                raise ValueError('Invalid locked source size or page count')
        hashes = source.get('pageTextSha256', {})
        if set(hashes) != {str(p) for p in range(1, source['pageCount']+1)} or any(not isinstance(v,str) or not re.fullmatch(r'[0-9a-f]{64}',v) for v in [source.get('sha256'),*hashes.values()]):
            raise ValueError('Invalid locked hashes')
        url = urllib.parse.urlsplit(source.get('url', ''))
        if url.scheme != 'https' or not url.hostname or url.username or url.password:
            raise ValueError('Source URL must be unauthenticated HTTPS')

class LockedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, hostname):
        super().__init__(); self.hostname = hostname
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destination = urllib.parse.urlsplit(newurl)
        if destination.scheme != 'https' or destination.hostname != self.hostname or destination.username or destination.password:
            raise ValueError('Unexpected source redirect blocked before fetch')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def fetch_locked(source, target):
    url = urllib.parse.urlsplit(source['url'])
    if url.scheme != 'https' or not url.hostname or url.username or url.password:
        raise ValueError('Source URL must be unauthenticated HTTPS')
    doc_id = source['id']
    opener = urllib.request.build_opener(LockedRedirect(url.hostname))
    print(f'Downloading {doc_id}', file=sys.stderr, flush=True)
    try:
        response = opener.open(source['url'], timeout=45)
    except urllib.error.HTTPError as error:
        error.close()
        raise RuntimeError(f'Download failed for {doc_id}: HTTP {error.code}') from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError(f'Download failed for {doc_id}: network error') from None
    with response:
        final = urllib.parse.urlsplit(response.url)
        if final.scheme != 'https' or final.hostname != url.hostname:
            raise ValueError(f'Unexpected source redirect: {source["id"]}')
        total = 0
        with target.open('wb') as stream:
            while chunk := response.read(1024*1024):
                total += len(chunk)
                if total > source['pdfBytes']: raise ValueError(f'Download exceeds locked size: {source["id"]}')
                stream.write(chunk)
    checked_pdf(target, source)

def verify(root, lock):
    validate_lock(lock)
    records = json.loads((root/'data/pages.json').read_text())
    runtime_sources = json.loads((root/'data/sources.json').read_text())
    fields = ['id','title','issuer','period','pageCount','description','url','sha256']
    expected_sources = [{k:source[k] for k in fields} for source in lock['sources']]
    if runtime_sources != expected_sources:
        raise ValueError('Runtime source metadata differs from source lock')
    integrity = {r['id']: r for r in json.loads((root/'data/source-integrity.json').read_text())}
    keys = [(r['docId'], r['page']) for r in records]
    expected = {(s['id'], p) for s in lock['sources'] for p in range(1, s['pageCount']+1)}
    if len(keys) != len(set(keys)) or set(keys) != expected: raise ValueError('Missing, extra or duplicate page records')
    for source in lock['sources']:
        folder = root/'public/sources'/source['id']; checked_pdf(folder/'original.pdf', source)
        for record in (r for r in records if r['docId'] == source['id']):
            number = str(record['page'])
            if record['imagePath'] != f'/sources/{source["id"]}/page-{number}.webp':
                raise ValueError(f'Image route mismatch: {source["id"]} page {number}')
            if hashlib.sha256(record['text'].encode()).hexdigest() != source['pageTextSha256'][number]:
                raise ValueError(f'Text hash mismatch: {source["id"]} page {number}')
            if digest(folder/f'page-{number}.webp') != integrity[source['id']]['imageSha256'][number]:
                raise ValueError(f'Image hash mismatch: {source["id"]} page {number}')
    return {'sources':len(lock['sources']), 'pages':len(expected), 'pdfsVerified':True,
            'textVerifiedAgainstLock':True, 'imagesVerifiedAgainstManifest':True}

def build(root, lock, input_dir, download):
    validate_lock(lock)
    import pymupdf
    from PIL import Image
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='evidence-corpus-') as temp:
        stage = Path(temp); pages, sources, integrity = [], [], []
        for source in lock['sources']:
            doc_id = source['id']; folder = stage/'public/sources'/doc_id; folder.mkdir(parents=True)
            target = folder/'original.pdf'
            candidates = [input_dir/doc_id/'original.pdf', input_dir/f'{doc_id}.pdf', root/'public/sources'/doc_id/'original.pdf']
            original = next((p for p in candidates if p.is_file()), None)
            if original: checked_pdf(original, source); shutil.copyfile(original, target)
            elif download: fetch_locked(source, target)
            else: checked_pdf(target, source)
            with pymupdf.open(target) as pdf:
                if len(pdf) != source['pageCount']: raise ValueError(f'Physical page count mismatch: {doc_id}')
                if source['textPolicy'] not in ('pdfplumber-coordinate-overlap-filter-v1','pymupdf-sorted-v1'):
                    raise ValueError('Unknown text extraction policy')
                texts = coordinate_texts(target) if source['textPolicy'] == 'pdfplumber-coordinate-overlap-filter-v1' else [p.get_text('text', sort=True) for p in pdf]
                hashes = {}
                for index, page in enumerate(pdf):
                    number = index+1; text = texts[index]
                    if hashlib.sha256(text.encode()).hexdigest() != source['pageTextSha256'][str(number)]:
                        raise ValueError(f'Extraction differs from lock: {doc_id} page {number}. Install scripts/requirements-sources.txt; never silently change evidence.')
                    scale = 1600/max(page.rect.width, page.rect.height)
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, colorspace=pymupdf.csRGB)
                    image = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
                    image_path = folder/f'page-{number}.webp'; image.save(image_path, format='WEBP', quality=90, method=5)
                    hashes[str(number)] = digest(image_path)
                    pages.append({'docId':doc_id,'page':number,'text':text,'imagePath':f'/sources/{doc_id}/page-{number}.webp'})
                integrity.append({'id':doc_id,'pdfSha256':source['sha256'],'pdfBytes':source['pdfBytes'],
                    'pageCount':len(pdf),'imageSha256':hashes,'textPolicy':source['textPolicy'],
                    'redistributionAllowed':False,'rightsStatus':source['rights'],
                    'render':{'longEdgePixels':1600,'format':'webp','quality':90,'fullPage':True}})
            sources.append({k:source[k] for k in ['id','title','issuer','period','pageCount','description','url','sha256']})
        (stage/'data').mkdir()
        for name, content in [('sources.json',sources),('pages.json',pages),('source-integrity.json',integrity)]:
            (stage/'data'/name).write_text(json.dumps(content,ensure_ascii=False,indent=2)+'\n')
        result = verify(stage, lock)
        for source in sources:
            shutil.copytree(stage/'public/sources'/source['id'], root/'public/sources'/source['id'], dirs_exist_ok=True)
        (root/'data').mkdir(exist_ok=True)
        for name in ('sources.json','pages.json','source-integrity.json'):
            target = root/'data'/name; temporary = target.with_suffix('.json.tmp')
            shutil.copyfile(stage/'data'/name, temporary); temporary.replace(target)
        return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=APP)
    parser.add_argument('--input-dir',type=Path,default=APP/'public/sources')
    parser.add_argument('--lock',type=Path,default=APP/'data/source-lock.json')
    parser.add_argument('--build',action='store_true');parser.add_argument('--download',action='store_true')
    args = parser.parse_args()
    if args.download and not args.build: parser.error('--download requires --build')
    lock = json.loads(args.lock.read_text())
    validate_lock(lock)
    result = build(args.output,lock,args.input_dir,args.download) if args.build else verify(args.output,lock)
    print(json.dumps(result,sort_keys=True))
if __name__ == '__main__': main()
