"""Synthetic regression fixtures for verification; no network or financial-answer claims."""
from pathlib import Path
import copy, hashlib, importlib.util, json, tempfile, unittest, urllib.request
SPEC=importlib.util.spec_from_file_location('prepare_sources',Path(__file__).resolve().parents[1]/'scripts/prepare-sources.py')
source=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(source)

def fixture(root):
    data=root/'data';data.mkdir();folder=root/'public/sources/example';folder.mkdir(parents=True)
    pdf=b'synthetic-pdf-byte-fixture';image=b'synthetic-image-byte-fixture';text='Synthetic text'
    (folder/'original.pdf').write_bytes(pdf);(folder/'page-1.webp').write_bytes(image)
    sha=lambda b:hashlib.sha256(b).hexdigest()
    row={'id':'example','title':'Synthetic example','issuer':'Fixture','period':'Test','pageCount':1,'description':'Synthetic','url':'https://issuer.example/filing.pdf','sha256':sha(pdf),'pdfBytes':len(pdf),'pageTextSha256':{'1':sha(text.encode())}}
    runtime={k:row[k] for k in ['id','title','issuer','period','pageCount','description','url','sha256']}
    (data/'sources.json').write_text(json.dumps([runtime]));(data/'pages.json').write_text(json.dumps([{'docId':'example','page':1,'text':text,'imagePath':'/sources/example/page-1.webp'}]))
    (data/'source-integrity.json').write_text(json.dumps([{'id':'example','imageSha256':{'1':sha(image)}}]))
    return {'schemaVersion':1,'sources':[row]}

class SourceTests(unittest.TestCase):
    def test_pristine_fixture_then_wrong_image_route(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);lock=fixture(root);self.assertTrue(source.verify(root,lock)['pdfsVerified'])
            p=root/'data/pages.json';records=json.loads(p.read_text());records[0]['imagePath']='/sources/example/page-2.webp';p.write_text(json.dumps(records))
            with self.assertRaisesRegex(ValueError,'Image route mismatch'):source.verify(root,lock)
    def test_runtime_metadata_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);lock=fixture(root);p=root/'data/sources.json';rows=json.loads(p.read_text());rows[0]['url']='https://other.example/wrong.pdf';p.write_text(json.dumps(rows))
            with self.assertRaisesRegex(ValueError,'metadata'):source.verify(root,lock)
    def test_unsafe_duplicate_and_inconsistent_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            lock=fixture(Path(temp))
            for bad in ['../escape','/absolute','bad/id']:
                changed=copy.deepcopy(lock);changed['sources'][0]['id']=bad
                with self.assertRaises(ValueError):source.validate_lock(changed)
            changed=copy.deepcopy(lock);changed['sources']*=2
            with self.assertRaises(ValueError):source.validate_lock(changed)
            changed=copy.deepcopy(lock);changed['sources'][0]['pageCount']=True
            with self.assertRaises(ValueError):source.validate_lock(changed)
    def test_redirect_rejected_before_request(self):
        handler=source.LockedRedirect('issuer.example');req=urllib.request.Request('https://issuer.example/a')
        for url in ['https://other.example/a','http://issuer.example/a','https://u:p@issuer.example/a']:
            with self.assertRaisesRegex(ValueError,'before fetch'):handler.redirect_request(req,None,302,'Found',{},url)
        self.assertEqual(handler.redirect_request(req,None,302,'Found',{},'https://issuer.example/b').full_url,'https://issuer.example/b')
if __name__=='__main__':unittest.main()
