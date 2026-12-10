#!/usr/bin/env python3
"""Create a new allowlisted code release, excluding third-party corpus and user state.
This does not push to a remote repository or alter the hosted Site.
"""
from pathlib import Path
import argparse, gzip, hashlib, json, re, shutil, tarfile
ROOT = Path(__file__).resolve().parents[1]
FILES = ['package.json','package-lock.json','tsconfig.json','vite.config.ts','postcss.config.mjs',
         'wrangler.local.json','LICENSE','NOTICE','CITATION.cff','CONTRIBUTING.md','SECURITY.md',
         'components/review-queue.tsx','components/evidence-desk.tsx','components/claim-review.tsx','components/ui-types.ts','components/investigation-state.ts','public/favicon.svg',
         'data/source-lock.json','data/sources.json','scripts/prepare-sources.py',
         'scripts/requirements-sources.txt','scripts/run-judge-pilot.ts','scripts/package-open-source.py',
         'docs/REVIEWER_GUIDE.md','docs/EXPERT_PILOT.md','docs/TRIAL_2026-12-10.md','docs/trials/2026-12-10-questions.json',
         'docs/JUDGE_PILOT_2026-12-10.md']
TREES = ['app','lib','worker','drizzle','tests','scripts/vite','vendor','docs/judge-pilot']
SCRIPTS = ['execution-profile.mjs','tool-environment.mjs','npm-install.mjs','install-ci.mjs',
           'pnpm-install.mjs','sites-env.mjs','run-framework.mjs','setup-local-db.mjs',
           'install-pnpm.sh','build-verified.sh','install-ci.sh','sites-env.sh']
FORBIDDEN_CONTENT = [re.compile(r'[/]Users/[^/\s]+/'), re.compile(r'appgprj_[a-z0-9]{20,}'),
                     re.compile(r'appgdep_[a-z0-9]{20,}'),re.compile(r'sk-[A-Za-z0-9_-]{30,}'),
                     re.compile(r'(?:aws_access_key_id|aws_secret_access_key)\s*=\s*\S+',re.I)]

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('destination',type=Path);args=parser.parse_args()
    dest=args.destination.resolve()
    version=json.loads((ROOT/'package.json').read_text())['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?',version):raise ValueError('Invalid source package version')
    if dest.exists() or Path(str(dest)+'.tar.gz').exists():raise ValueError('Destination and archive must be new; refusing to overwrite a release')
    paths=[ROOT/p for p in FILES]+[ROOT/'scripts'/p for p in SCRIPTS]
    for folder in TREES:
        tree=ROOT/folder
        if not tree.is_dir():raise ValueError(f'Missing source directory: {folder}')
        paths.extend(p for p in tree.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths=sorted(set(paths))
    # The public setup guide uses links relative to the released README. The
    # shipping manifest identifies a clean release when reproducing its archive.
    readme=ROOT/('README.md' if (ROOT/'RELEASE_MANIFEST.json').is_file() else 'docs/OPEN_SOURCE.md')
    # Validate all selected bytes before writing a release.
    for path in [*paths,readme]:
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT):raise ValueError(f'Not a regular source file: {path.name}')
        raw=path.read_text()
        if any(pattern.search(raw) for pattern in FORBIDDEN_CONTENT):raise ValueError(f'Private/secret marker in allowlisted file: {path.relative_to(ROOT)}')
    dest.mkdir(parents=True)
    for path in paths:
        target=dest/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
        target.chmod(0o755 if path.stat().st_mode & 0o111 else 0o644)
    (dest/'README.md').write_text(readme.read_text())
    (dest/'.openai').mkdir();(dest/'.openai/hosting.json').write_text(json.dumps({'d1':'DB','r2':'BUCKET'},indent=2)+'\n')
    (dest/'.gitignore').write_text('node_modules/\ndist/\n.next/\n.vinext/\n.wrangler/\n.sites-runtime/\n.venv/\noutputs/\n.dev.vars*\n.env*\n*.tsbuildinfo\nnext-env.d.ts\npublic/sources/\ndata/pages.json\ndata/source-integrity.json\n__pycache__/\n.DS_Store\n')
    package=json.loads((dest/'package.json').read_text());package.update(version=version,license='MIT',author='Adithya Giridharan')
    (dest/'package.json').write_text(json.dumps(package,indent=2)+'\n')
    lock=json.loads((dest/'package-lock.json').read_text());lock['version']=version;lock['packages']['']['version']=version;lock['packages']['']['license']='MIT'
    (dest/'package-lock.json').write_text(json.dumps(lock,indent=2)+'\n')
    inventory=[]
    for path in sorted(dest.rglob('*')):
        if path.is_file():inventory.append({'path':path.relative_to(dest).as_posix(),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    manifest={'schemaVersion':1,'version':version,'files':inventory,'sourcePdfsIncluded':False,'sourcePageTextIncluded':False,
              'sourceImagesIncluded':False,'userRecordsIncluded':False,'hostedIdentityIncluded':False,
              'paidCallsMadeByPackaging':0,'licenseScope':'Owned application code only; see NOTICE.'}
    (dest/'RELEASE_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n')
    archive=Path(str(dest)+'.tar.gz')
    def portable_header(info):
        info.uid=info.gid=info.mtime=0
        info.uname=info.gname=''
        info.mode=0o755 if info.isdir() or info.mode & 0o111 else 0o644
        return info
    with archive.open('xb') as raw, gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0) as compressed:
        with tarfile.open(mode='w',fileobj=compressed) as tar:
            tar.add(dest,arcname='evidence-desk',recursive=True,filter=portable_header)
    print(json.dumps({'directory':str(dest),'archive':str(archive),'files':len(inventory),'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}))
if __name__=='__main__':main()
