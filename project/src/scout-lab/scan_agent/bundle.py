"""Produce an offline-capable Windows demo. No benchmarks, keys or per-user configuration."""
import os,sys,zipfile,hashlib,json,shutil,argparse,platform
from pathlib import Path
from .app import PAGES,HERE,ATLAS,ROOT,WEB
from .scanner import read

PROJECT=ROOT.parent
LABEL="Atlas-MRI-Agent"
DEST=PROJECT/(LABEL+"-Guides-Windows.zip")
START=PROJECT/'启动MRI助手.cmd'
ONLINE_START=PROJECT/'启动MRI助手-OpenAI.cmd'
SETUP=PROJECT/'配置OpenAI密钥.cmd'
CHECK=HERE/'work'/'extracted-openai'
MODULES=('geometry.py','simulate.py','estimator.py',
         'abc_eval/__init__.py','abc_eval/engine.py','abc_eval/portable.py','abc_eval/pyramid.py',
         'targeting/__init__.py','targeting/observe.py','targeting/regions.py',
         'scan_agent/__init__.py','scan_agent/app.py','scan_agent/scanner.py','scan_agent/masks.json',
         'scan_agent/credentials.py','scan_agent/openai_intent.py','scan_agent/indirect.py','scan_agent/protocols.py',
         'scan_agent/requirements.txt','data/atlas/T1w.nii.gz','data/atlas/LICENSE.txt',
         'abc_eval/models/fit.json','abc_eval/models/cnn/cnn.json','abc_eval/models/cnn/portable.npz')
def payload():
    paths=[*(ROOT/k for k in MODULES),*PAGES.values(),WEB/'index.html',ATLAS/'voice'/'LICENSE.txt']
    paths.extend(ROOT/'abc_eval/models/pyramid'/(c+str(i)+'.npy') for c in ('T1','PD','T2') for i in range(3))
    # Two original held-out volumes per acquisition site, selected before inference by manifest order.
    rows={r["sha"]:r for r in read(ROOT/'abc_eval/manifests/images.json')}
    counts={};subset=[]
    for item in read(HERE/'inputs.json'):
        r=rows[item['sha256']]
        assert r['split']=='reg' and r['contrast']=='T1'
        site=r['site']
        if counts.get(site,0)>=2:continue
        src=ROOT/item['location']
        with src.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==item['sha256']
        counts[site]=counts.get(site,0)+1
        subset.append(item)
        paths.append(src)
    assert len(subset)==8 and len(counts)==4
    for p in paths:
        assert p.is_file() and PROJECT.resolve() in p.resolve().parents,p
        yield p.relative_to(PROJECT).as_posix(),p
    yield 'scout-lab/scan_agent/inputs.json',(json.dumps(subset,indent=1)+'\n').encode()
    yield START.name,START.read_text(encoding='utf8').replace('\n','\r\n').encode('ascii')
    yield ONLINE_START.name,ONLINE_START.read_text(encoding='utf8').replace('\n','\r\n').encode('ascii')
    yield SETUP.name,SETUP.read_text(encoding='utf8').replace('\n','\r\n').encode('ascii')
    yield "使用说明.md",(HERE/"README.md").read_bytes()
    license_section=(ATLAS/"README.md").read_text(encoding='utf8').split("## 数据与许可",1)[1].split("- 图标选自",1)[0]
    yield 'atlas-agent/NOTICE.md',('# 图谱和语音组件\n'+license_section).encode('utf8')
    yield 'scout-lab/abc_eval/data/ds001168/dataset_description.json',ROOT/'abc_eval/data/ds001168/dataset_description.json'
def runtime():
    assert sys.version_info[:2]==(3,12) and sys.platform=='win32' and platform.machine().lower()=='amd64'
    base=Path(sys.base_prefix)
    libs=Path(sys.prefix)/'Lib'/'site-packages'
    for name in ('python.exe','python312.dll','python3.dll','LICENSE.txt','vcruntime140.dll','vcruntime140_1.dll'):
        yield 'runtime/'+name,base/name
    # Ignore all user site and machine Python paths, including current directory lookup.
    yield 'runtime/python312._pth',b".\r\nDLLs\r\nLib\r\nLib\\site-packages\r\n..\\scout-lab\r\n"
    for p in sorted((base/'DLLs').iterdir()):
        if not p.is_file() or p.suffix.lower() not in ('.dll','.pyd'):continue
        if p.name.startswith(('_test','_ctypes_test','tcl','tk','_tk','_msi')):continue
        yield 'runtime/DLLs/'+p.name,p
    skip={'test','tests','__pycache__','ensurepip','venv','site-packages','idlelib','tkinter','turtledemo','lib2to3'}
    for p in sorted((base/'Lib').rglob('*.py')):
        rel=p.relative_to(base)
        if set(rel.parts)&skip or p.name in ('sitecustomize.py','usercustomize.py'):continue
        yield 'runtime/'+rel.as_posix(),p
    whitelist={'numpy','numpy.libs','scipy','scipy.libs','nibabel','PIL','packaging','typing_extensions.py'}
    meta=('numpy-','scipy-','nibabel-','pillow-','packaging-','typing_extensions-')
    for root in sorted(libs.iterdir()):
        metadata=root.name.endswith('.dist-info') and root.name.startswith(meta)
        if root.name not in whitelist and not metadata:continue
        files=[root] if root.is_file() else sorted(root.rglob('*'))
        for p in files:
            rel=p.relative_to(libs)
            if not p.is_file() or {'tests','__pycache__','benchmarks','examples'}&set(rel.parts):continue
            if p.suffix.lower() in ('.pyc','.pyo','.pth','.exe','.pdb','.whl') or p.name=='direct_url.json':continue
            yield 'runtime/Lib/site-packages/'+rel.as_posix(),p

def build():
    tmp=DEST.with_suffix('.partial')
    seen=set()
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for items in (payload(),runtime()):
            for name,source in items:
                assert name not in seen and '..' not in name.split('/') and not name.startswith('/')
                seen.add(name)
                archive=LABEL+'/'+name
                if isinstance(source,bytes):z.writestr(archive,source)
                else:
                    method=zipfile.ZIP_STORED if name.endswith(('.gz','.webp','.npz')) else zipfile.ZIP_DEFLATED
                    z.write(source,archive,compress_type=method,compresslevel=5 if method==zipfile.ZIP_DEFLATED else None)
    tmp.replace(DEST)
    print(len(seen),'files',round(DEST.stat().st_size/1e6,2),'MB',DEST,flush=True)
def extract():
    # Read CRCs and extract only this application's locally built archive into the QA workspace.
    with zipfile.ZipFile(DEST) as z:
        for member in z.infolist():
            local=(CHECK/member.filename).resolve()
            if CHECK.resolve() not in local.parents or not member.filename.startswith(LABEL+'/'):raise ValueError(member.filename)
            local.parent.mkdir(parents=True,exist_ok=True)
            with z.open(member) as infile,local.open('wb') as outfile:shutil.copyfileobj(infile,outfile)
        print('Extracted',round(sum(p.file_size for p in z.infolist())/1e6,1),'MB',flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--extract',action='store_true')
    options=parser.parse_args()
    build()
    if options.extract:extract()
