"""Record local, independent, full-volume T1w inputs and the atlas's allowed mask labels once.
This is a build helper only. Running the application requires neither Node nor experiment code.
"""
from pathlib import Path
import json,subprocess
from geometry import ROOT

HERE=Path(__file__).resolve().parent
def manifest():
    sources=json.loads((ROOT/'abc_eval/manifests/images.json').read_text(encoding='utf-8'))
    pool=[]
    for row in sources:
        if row['split']!='reg' or row['contrast']!='T1':continue
        folder={'ixi':'ixi','leipzig':'ds001168'}[row['origin']]
        file=ROOT/'abc_eval'/'data'/folder/'T1'/(row['id']+'.nii.gz')
        if not file.is_file():raise FileNotFoundError(file)
        pool.append({'location':file.relative_to(ROOT).as_posix(),'sha256':row['sha'],'source':row['origin']})
    assert len(pool)==len(set(p['sha256'] for p in pool))==58
    (HERE/'inputs.json').write_text(json.dumps(pool,indent=1)+'\n',encoding='utf-8')
    js="""require('./anatomy.js');const d={}; for(const r of Anatomy.regions){
      d[r.key]={name:r.name,source:r.source,labels:Object.fromEntries((r.paired?['both','left','right']:['none']).map(s=>[s,Anatomy.idsFor(r,s)]))}
    } console.log(JSON.stringify(d))"""
    result=subprocess.run(['node','-e',js],cwd=ROOT.parent/'atlas-agent',check=True,capture_output=True,encoding='utf-8')
    masks=json.loads(result.stdout)
    (HERE/'masks.json').write_text(json.dumps(masks,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
    print(len(pool),'volumes,',len(masks),'structure definitions')
if __name__=='__main__':manifest()
