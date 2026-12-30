"""Download or validate a pinned release. Stage files in a NEW directory, never a live game."""
import time
import argparse, gzip, hashlib, json, re, shutil, tempfile, urllib.request, zipfile
from pathlib import Path
from build import ROOT, SLUG, digest, embedded_terms, require, safe_path

def validate_blob(path, meta, folder, expected):
    with gzip.open(path,'rb') as gz:
        length = int.from_bytes(gz.read(4),'little')
        require(length == len(expected) and gz.read(length)==expected, 'unexpected file list')
        require(hashlib.sha256(expected).hexdigest()==meta['manifestHash'], 'wrong list digest')
        listing = json.loads(expected)
        entries = listing['assets'] if isinstance(listing,dict) else listing
        seen = set()
        for row in entries:
            target = safe_path(folder,row['path'])
            require(target not in seen, 'duplicate file')
            seen.add(target)
            data = gz.read(row['size'])
            require(len(data)==row['size'] and hashlib.sha256(data).hexdigest()==row['sha256'],row['path'])
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:
                f.write(data)
        require(not gz.read(1),'trailing data')
        print(path.name.split('-')[1],len(entries),'verified')

def stage(args):
    v = args.version
    require(re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?',v),'invalid version')
    pinned = ROOT/'versions'/v/'manifest.json'
    m = json.loads(pinned.read_bytes())
    url = f'https://github.com/{SLUG}/releases/download/v{v}/'
    require(m['baseUrl']==url and m['version']==v and m['schema']==m['protocol']==1 and m['edition']=='full','wrong release')
    require(not args.out.exists(), 'use a new empty target path')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as work:
        tmp = Path(work)
        dest = tmp/'kit'
        files = args.inputs or tmp
        if args.inputs:
            require(json.loads((files/'manifest.json').read_bytes())==m,'manifest differs from repository')
        for row in [m['checks'],m['module'],m['runtime'],*m['archives']]:
            name = row['file']
            require(re.fullmatch(r'[\w.-]+',name) and name not in ('.','..'), 'unexpected asset name')
            f = files/name
            if not args.inputs:
                print('Downloading',name,flush=True)
                with urllib.request.urlopen(url+name,timeout=120) as response, f.open('xb') as output:
                    shutil.copyfileobj(response,output)
            require(f.stat().st_size==row['size'] and digest(f)==row['sha256'], 'checksum mismatch: '+name)
        meta = (files/'full.json').read_bytes()
        listing = json.loads(meta)
        require(listing['buildId']==m['buildId'] and listing['version']==v and listing['edition']=='full','wrong build')
        runtime = (ROOT/'runtime/runtime-files.json').read_bytes()
        validate_blob(files/m['runtime']['file'],m['runtime'],safe_path(dest,m['runtimeFolder']),runtime)
        module = dest/'modules/full'
        validate_blob(files/m['module']['file'],m['module'],module,meta)
        if 'chatTerms' in m:
            embedded_terms((module/'DeadlockTranslate.dll').read_bytes(), m['chatTerms'])
            print('Verified embedded chat lexicon:', m['chatTerms']['rows'], 'rows')
        package = files/f'Tongpin-{v}-Windows-x64.zip'
        with zipfile.ZipFile(package) as z:
            require(z.read('checks/full.json')==meta,'different ZIP manifest')
            zipped = set()
            for name in z.namelist():
                f = safe_path(dest,name)
                if name.startswith('modules/full/'):
                    require(z.read(name)==f.read_bytes(),name)
                    zipped.add(f)
                else:
                    require(name.startswith(('electron/','LICENSES/')) or name in
                        ['LICENSE','NOTICE','THIRD-PARTY-NOTICES.md','checks/full.json','INTEGRATION.md'], name)
                    f.parent.mkdir(parents=True,exist_ok=True)
                    with f.open('xb') as stream:
                        stream.write(z.read(name))
            require(zipped=={p for p in module.rglob('*') if p.is_file()},'ZIP module file set mismatch')
        source = files/f'DeadlockTranslate-source-{v}.zip'
        require(digest(source)==m['upstream']['sourceSha256'],'source mismatch')
        with zipfile.ZipFile(source) as z:
            require(json.loads(z.read('SOURCE-MANIFEST.json'))['buildId']==m['buildId'] and z.testzip() is None,'source archive')
        (dest/'sources').mkdir()
        shutil.copyfile(source,dest/'sources'/source.name)
        require(json.loads((module/'build-info.json').read_bytes())['buildId']==m['buildId'],'build identity')
        for attempt in range(12):
            try:
                dest.rename(args.out)
                break
            except PermissionError:
                # A scanner can briefly keep a freshly staged executable open on Windows.
                if args.out.exists() or attempt == 11:
                    raise
                time.sleep(0.25 * (attempt + 1))
        print('Ready:',m['buildId'],args.out)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version',required=True)
    parser.add_argument('--inputs',type=Path,help='Local release folder instead of GitHub')
    parser.add_argument('--out',required=True,type=Path)
    stage(parser.parse_args())
