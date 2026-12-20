"""Build the Full embedded module from a verified pair of public upstream releases."""
from pathlib import Path, PureWindowsPath
import argparse, gzip, hashlib, json, os, re, shutil, subprocess, tempfile, zipfile

ROOT = Path(__file__).resolve().parents[1]
SLUG = 'jinganwushideng/tongpin-assistant-kit'

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(f, algorithm='sha256'):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()

def info(f):
    return dict(file=f.name, size=f.stat().st_size, sha256=digest(f))

def write_json(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8', newline='\r\n')

def safe_path(folder, name):
    p = PureWindowsPath(name)
    require(p.parts and not p.anchor and '..' not in p.parts and ':' not in name, name)
    dest = folder.joinpath(*p.parts)
    require(dest.resolve().is_relative_to(folder.resolve()), name)
    return dest

def unpack(archive, folder, prefix, manifest_name, version, wanted):
    with zipfile.ZipFile(archive) as z:
        meta = json.loads(z.read(prefix + manifest_name))
        require(meta['version'] == version, 'wrong package version')
        seen = set()
        for item in meta['files']:
            name = item['file'].replace('\\','/')
            if not wanted(name):
                continue
            target = safe_path(folder, name)
            require(target not in seen, name)
            seen.add(target)
            data = z.read(prefix + name)
            require(hashlib.sha256(data).hexdigest() == item['sha256'].lower(), name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return meta['buildId']

def pack_blob(kind, manifest, folder, output, version):
    raw = manifest.read_bytes()
    entries = json.loads(raw)
    if kind == 'module':
        entries = entries['assets']
    blob = output / (kind+'.tmp')
    with blob.open('wb') as stream, gzip.GzipFile(filename='', fileobj=stream, mode='wb', mtime=0, compresslevel=6) as gz:
        gz.write(len(raw).to_bytes(4, 'little'))
        gz.write(raw)
        for item in entries:
            f = safe_path(folder, item['path'])
            require(f.stat().st_size == item['size'] and digest(f) == item['sha256'], item['path'])
            with f.open('rb') as src:
                shutil.copyfileobj(src, gz)
    final = output / f'tongpin-{kind}-{digest(blob)}.gz'
    blob.rename(final)
    return dict(**info(final), release=version, manifestHash=digest(manifest))

def build(args, work):
    version = args.version
    require(re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', version), 'invalid Full version')
    src = args.inputs / f'DeadlockTranslate-{version}-source.zip'
    win = args.inputs / f'DeadlockTranslate-{version}-win-x64.zip'
    require(digest(src)==args.source_sha256 and digest(win)==args.win_sha256, 'upstream hash mismatch')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    project, kit = work/'project', work/'kit'
    module = kit/'modules/full'
    build_id = unpack(src, project, '', 'SOURCE-MANIFEST.json', version,
        lambda n: n.startswith(('src/Bridge/', 'src/Shared/', 'src/Installer/FirstSetupDesktopLauncher.cs')))
    files = ('build-info.json', 'pairing.key', 'dlt_translate_dir.vpk', 'LICENSE', 'NOTICE', 'THIRD-PARTY-NOTICES.md')
    verified = unpack(win, module, f'DeadlockTranslate-{version}/', 'package-manifest.json', version,
        lambda n: n in files or n.startswith(('data/', 'wwwroot/', 'LICENSES/')))
    require(build_id == verified == json.loads((module/'build-info.json').read_bytes())['buildId'], 'mixed builds')
    require(build_id in (project/'src/Bridge/BuildInfo.Generated.cs').read_text('utf-8-sig'), 'wrong backend')
    for n in (*files[3:], 'LICENSES'):
        (module/n).rename(kit/n)
    for name in ('data', 'wwwroot'):
        shutil.copytree(module/name, project/'src/Bridge'/name, dirs_exist_ok=True)
    lock = json.loads((ROOT/'runtime/runtime-lock.json').read_bytes())
    listing = ROOT/'runtime/runtime-files.json'
    require(digest(listing)==lock['fileManifestSha256'], 'runtime list mismatch')
    rt = args.runtime_zip
    require(digest(rt,'sha512')==lock['official']['sha512'], 'wrong official runtime')
    with zipfile.ZipFile(rt) as z:
        for item in json.loads(listing.read_bytes()):
            f = safe_path(work/'framework', item['path'])
            f.parent.mkdir(exist_ok=True,parents=True)
            f.write_bytes(z.read(item['path']))
    (project/'Directory.Build.props').write_text(
        '<Project><PropertyGroup><AppHostDotNetSearch>AppRelative;Global</AppHostDotNetSearch>'
        '<AppHostRelativeDotNet>../../'+lock['privateFolder']+'</AppHostRelativeDotNet>'
        '</PropertyGroup></Project>', encoding='utf-8')
    if args.offline:
        (project/'NuGet.Config').write_text('<configuration><packageSources><clear /></packageSources></configuration>')
    subprocess.run(['dotnet','publish','src/Bridge','-c','Release','--self-contained','false',
        '-p:UseAppHost=true','-p:PublishSingleFile=false','-p:DebugType=None','-p:LiteEdition=false',
        '-p:Version='+version, '-o',str(work/'published'),'-v','quiet'], cwd=project, check=True)
    for f in (work/'published').iterdir():
        if f.is_file() and f.suffix.lower() in ('.exe','.dll','.config','.json'):
            shutil.copy2(f, module/f.name)
    for name in ('DeadlockTranslate.exe','DeadlockTranslate.dll','DeadlockTranslate.runtimeconfig.json',
                 'data/terms.json','wwwroot/index.html',*files[:3]):
        require((module/name).is_file(), name)
    assets = [dict(path=f.relative_to(module).as_posix(), size=f.stat().st_size, sha256=digest(f))
              for f in sorted(module.rglob('*')) if f.is_file()]
    check = kit/'checks/full.json'
    write_json(check, dict(edition='full',buildId=build_id,version=version,payload='framework-dependent',assets=assets))
    shutil.copyfile(check, out/'full.json')
    for n in ('electron/tongpin.cjs','electron/smoke.cjs','INTEGRATION.md'):
        dest = kit/n
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(ROOT/n, dest)
    archive = out/f'Tongpin-{version}-Windows-x64.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(kit.rglob('*')):
            if f.is_file():
                z.write(f,f.relative_to(kit))
    source = out/f'DeadlockTranslate-source-{version}.zip'
    shutil.copyfile(src,source)
    module_info = pack_blob('module',check,module,out,version)
    runtime_info = pack_blob('runtime',listing,work/'framework',out,version)
    data = dict(schema=1,product='tongpin-win-x64',version=version,edition='full',buildId=build_id,
        tag='v'+version,baseUrl=f'https://github.com/{SLUG}/releases/download/v{version}/',
        upstream=dict(sourceSha256=digest(src),winSha256=digest(win)),
        protocol=1,hostSigningRequired=True,needsHostTest=True,voiceBundled=False,
        runtimeVersion=lock['version'],runtimeFolder=lock['privateFolder'],
        module=module_info,runtime=runtime_info,checks=info(out/'full.json'),archives=[info(source),info(archive)])
    write_json(out/'manifest.json',data)
    (out/'SHA256SUMS.txt').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(out.iterdir())),encoding='utf-8',newline='\n')
    print(build_id,len(assets),'module files',module_info['size'],'bytes compressed')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('version','source-sha256','win-sha256'):
        parser.add_argument('--'+arg,required=True)
    for arg in ('inputs','runtime-zip','out'):
        parser.add_argument('--'+arg,type=Path,required=True)
    parser.add_argument('--offline',action='store_true',help='Use cached NuGet dependencies only')
    with tempfile.TemporaryDirectory(prefix='tp-build-') as tmp:
        build(parser.parse_args(),Path(tmp))
