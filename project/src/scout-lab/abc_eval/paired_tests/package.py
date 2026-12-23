"""Build and validate the offline paired t-test supplement in a clean staging directory."""
from pathlib import Path
import sys,tempfile,zipfile,hashlib,subprocess,csv,json,xml.etree.ElementTree as ET,re,shutil,os
from PIL import Image
HERE=Path(__file__).resolve().parent
PLOTS=HERE.parent/'plots'
PROJECT=HERE.parents[2]
WORK=HERE.parent/'work'/'paired'
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    WORK.mkdir(parents=True,exist_ok=True)
    members=[HERE/name for name in ('index.html','README.md','analyze.py','audit.py','draw.py','viewer.py','test-panel.html')]
    members+=sorted((HERE/'results').glob('*.csv'))+sorted((HERE/'results').glob('*.json'))
    members+=[PLOTS/f for f in ('index.html','figures.py','data/observations.csv','data/series.json','data/verification.json')]
    for lang in ('zh','en'):
        for name in ('01_paired_overview','02_paired_tests'):
            png=HERE/'figures'/lang/(name+'.png')
            with Image.open(png) as im:
                assert im.size==(2560,1440)
                im.verify()
            svg=png.with_suffix('.svg')
            root=ET.parse(svg).getroot()
            assert len([x for x in root.iter() if x.tag.endswith('}path')])>50
            assert not any(x.tag.endswith('}image') for x in root.iter())
            members+=[png,svg]
    for name in re.findall(r'\]\(([^)]+)\)',(HERE/'README.md').read_text(encoding='utf-8')):
        assert (HERE/name) in members,name
    top='Atlas-MRI-ABC-ttests'
    destination=PROJECT/(top+'.zip')
    offline=PROJECT/(top+'.html')
    digests={p.relative_to(HERE.parent).as_posix():sha(p.read_bytes()) for p in members}
    assert len(digests)==len(members)
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        td=Path(temp)
        archive=td/(top+'.zip')
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
            for k in digests:z.write(HERE.parent/k,top+'/'+k)
            z.writestr(top+'/SHA256SUMS.txt',''.join(h+'  '+name+'\n' for name,h in digests.items()))
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
            for p,h in digests.items():assert sha(z.read(top+'/'+p))==h
            z.extractall(td)
        wd=td/top/'paired_tests'
        def load():
            return json.loads((wd/'results'/'comparisons.json').read_text(encoding='utf-8'))
        old=load()
        for script in ['analyze.py','audit.py','draw.py','viewer.py']:
            cp=subprocess.run([sys.executable,'-X','utf8',script],cwd=wd,capture_output=True,timeout=140)
            if cp.returncode:raise RuntimeError(cp.stderr.decode('utf-8','replace')[-800:])
        new=load()
        assert len(old)==len(new)==389
        for before,after in zip(old,new):
            for k,v in before.items():
                if isinstance(v,float):
                    assert abs(v-after[k])<1.e-8,(k,v,after[k])
                else:assert v==after[k],(k,v,after[k])
        assert 'id="inf-payload"' in (wd/'index.html').read_text(encoding='utf-8')
        print('Full archive rebuild and checks passed',len(new),'comparisons')
        archive.replace(destination)
    shutil.copyfile(HERE/'index.html',offline)
    assert sha(offline.read_bytes())==digests['paired_tests/index.html']
    print(destination,destination.stat().st_size,sha(destination.read_bytes()))
    print(offline,offline.stat().st_size)
if __name__=='__main__':main()
