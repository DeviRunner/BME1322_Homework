"""Build a self-contained audit bundle. No image volumes, credentials or vendor PDF copies."""
from pathlib import Path
import json,zipfile,hashlib,subprocess,sys,tempfile,re
from .capture import HERE,LAB,PROJECT,OUT,sha
BASE=PROJECT.parent/'output'
LABEL='Atlas-MRI-protocol-guides'
ZIP=BASE/(LABEL+'.zip')
def contents():
    for src in [PROJECT/(LABEL+'.html'),*sorted((PROJECT/'figures/protocol_guides').glob('*.*')),
               *sorted(OUT.glob('*.*')),*sorted(HERE.glob('*.*'))]:
        assert src.is_file() and src.suffix in {'.html','.md','.json','.csv','.tsv','.jsonl','.svg','.png','.py','.cjs'}
        yield src.relative_to(PROJECT).as_posix(),src
    for name in ['protocols.json','protocols.py','app.py','web/protocol-plan.js','web/guides.js','web/guides.css',
                 'web/index.html','web/workflow.js','tests/test_protocols.py','tests/guide_browser.cjs','tests/guide_browser.py']:
        src=LAB/'scan_agent'/name
        yield src.relative_to(PROJECT).as_posix(),src
    for name in ('catalog','hip-laptop','rag-home'):
        yield 'screenshots/'+name+'.png',LAB/'scan_agent/work/guides_qa/full'/(name+'.png')
    yield LABEL+'.pdf',BASE/'pdf'/(LABEL+'.pdf')
    yield 'README.md',HERE/'README.md'

def main():
    files=dict(contents())
    hashes={n:sha(p) for n,p in files.items()}
    with zipfile.ZipFile(ZIP,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
        for name,p in files.items():
            assert '..' not in Path(name).parts and not Path(name).is_absolute()
            if p.suffix not in ('.png','.pdf'):
                assert not re.search(rb'sk-[A-Za-z0-9_\-]{20,}|Bearer\s+[A-Za-z0-9_\-]{16,}|[A-Za-z]:\\Users\\',p.read_bytes()),name
            z.write(p,LABEL+'/'+name)
        z.writestr(LABEL+'/manifest.json',json.dumps(hashes,indent=2))
    with zipfile.ZipFile(ZIP) as z:
        assert z.testzip() is None
        assert all(hashlib.sha256(z.read(LABEL+'/'+k)).hexdigest()==v for k,v in hashes.items())
        with tempfile.TemporaryDirectory(dir=BASE,prefix='guides_verify_') as s:
            tmp=Path(s).resolve()
            assert tmp.parent==BASE.resolve() and tmp.name.startswith('guides_verify_')
            z.extractall(tmp)
            subprocess.run([sys.executable,'-B','-I','-X','utf8','scout-lab/protocol_eval/verify_tables.py'],
                           cwd=tmp/LABEL,check=True)
    print('Audit ZIP',len(files)+1,'files',ZIP.stat().st_size,'bytes')
    release=PROJECT/'Atlas-MRI-Agent-Guides-Windows.zip'
    with zipfile.ZipFile(release) as z:
        assert z.testzip() is None
        assert not any('protocol_eval/' in n or 'results/' in n or '/work/' in n or n.endswith(('.env','.jsonl','.pdf')) for n in z.namelist())
        names={n.split('Atlas-MRI-Agent/scout-lab/scan_agent/')[-1] for n in z.namelist() if 'Atlas-MRI-Agent/scout-lab/scan_agent/' in n}
        for n in ('web/index.html','web/workflow.js','web/guides.js','web/guides.css','protocols.py','protocols.json','app.py','web/protocol-plan.js'):
            assert n in names and z.read('Atlas-MRI-Agent/scout-lab/scan_agent/'+n)==(LAB/'scan_agent'/n).read_bytes()
        inputs=json.loads(z.read('Atlas-MRI-Agent/scout-lab/scan_agent/inputs.json'))
        assert len(inputs)==8
        print('Runtime ZIP CRC OK',len(z.namelist()),'members and',len(inputs),'sources')
if __name__=='__main__':main()
