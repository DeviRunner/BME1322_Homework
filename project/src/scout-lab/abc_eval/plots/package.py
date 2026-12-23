"""Validate the figure assets and package an offline, image-free (no MRI data) comparison kit."""
import csv,hashlib,json,re,shutil,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from PIL import Image

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    src=HERE.parent/'results'
    data=HERE/'data'
    home=HERE/'index.html'
    stats=json.loads((data/'verification.json').read_text(encoding='utf-8'))
    for name,digest in stats['sources_sha256'].items():
        assert sha((src/name).read_bytes())==digest
    ss=json.loads((data/'series.json').read_text(encoding='utf-8'))
    rendered=home.read_text(encoding='utf-8')
    obs=json.loads(re.search(r'<script type="application/json" id="abc-observations">(.*?)</script>',rendered,re.S)[1])
    assert set(ss)==set(obs) and len(ss)==stats['number_of_series_groups']
    assert not re.search(r'<(?:script|link|img)\b[^>]*(?:src=|href=)',rendered)
    for k,row in ss.items():
        for m,v in row['methods'].items():
            assert v['v']==obs[k]['methods'][m]['v']
            assert len(v['v'])==obs[k]['count']
    for name,r in [('observations','rows'),('statistics','summary_rows')]:
        with (data/(name+'.csv')).open('r',encoding='utf-8-sig',newline='') as f:
            rows=list(csv.DictReader(f))
        assert len(rows)==stats[r]
    files=[home,HERE/'README.md']+[HERE/p for p in ('prepare.py','viewer.py','figures.py','panel.html','shell.html')]
    files+=sorted(data.glob('*.csv'))+sorted(data.glob('*.json'))
    for lang in ['zh','en']:
        pp=HERE/'figures'/lang
        pngs=sorted(pp.glob('*.png'))
        assert len(pngs)==len(list(pp.glob('*.svg')))==9
        for j,file in enumerate(pngs):
            assert file.name.startswith(f'{j:02d}_')
            with Image.open(file) as pic:
                assert pic.size==(2560,1440)
                pic.verify()
            svg=file.with_suffix('.svg')
            root=ET.parse(svg).getroot()
            assert root.get('viewBox')=='0 0 1152 648'
            assert not any(q.tag.endswith('}image') for q in root.iter())
            assert len([q for q in root.iter() if q.tag.endswith('}path')])>50
            files+=[file,svg]
    for link in re.findall(r'\]\(([^)]+)\)',(HERE/'README.md').read_text(encoding='utf-8')):
        if not link.startswith('https://'):assert (HERE/link).is_file(),link
    target=PROJECT/'Atlas-MRI-ABC-plots.zip'
    viewer=PROJECT/'Atlas-MRI-ABC-plots.html'
    shutil.copyfile(home,viewer)
    prefix='Atlas-MRI-ABC-plots/'
    entries={p.relative_to(HERE).as_posix():sha(p.read_bytes()) for p in files}
    checks='\n'.join(f'{entries[p]}  {p}' for p in sorted(entries))+'\n'
    with tempfile.TemporaryDirectory(dir=HERE.parent/'work') as tmp:
        temp=Path(tmp)/target.name
        with ZipFile(temp,'w',ZIP_DEFLATED,compresslevel=7) as z:
            for file in files:z.write(file,prefix+file.relative_to(HERE).as_posix())
            z.writestr(prefix+'SHA256SUMS.txt',checks.encode('utf-8'))
        with ZipFile(temp,'r') as z:
            assert z.testzip() is None
            for p,d in entries.items():assert sha(z.read(prefix+p))==d
            assert z.read(prefix+'index.html')==viewer.read_bytes()
        temp.replace(target)
    print('OK:',len(files)+1,'files,',len(ss),'groups,',len(stats['sources_sha256']),'unchanged sources')
    print(target,target.stat().st_size,sha(target.read_bytes()))
    print(viewer,viewer.stat().st_size)
if __name__=='__main__':main()
