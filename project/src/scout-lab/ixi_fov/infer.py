"""Three-packet inference only. No segmentation, brain mask or landmark input."""
import hashlib,time,sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import nibabel as nib
from simulate import Scanner
from geometry import homogeneous
from scan_agent.scanner import checked_plan,solve_registration,solve_plan
from . import ROOT, HERE, LOCK, LOCAL, sha, load, save, verify_files
from .select import source

def eligible():
    spec=load(LOCK)
    verify_files(spec['files'])
    rows=spec['subjects']
    if '--available' in sys.argv:
        return [r for r in rows if source(r).is_file() and source(r).with_suffix('.sha.json').exists()]
    h=load(HERE/'download.json')
    assert sha(LOCK)==h['protocol']
    assert {r['id']:load(source(r).with_suffix('.sha.json'))['sha'] for r in rows}==h['sha256']
    return rows

def case(r):
    f=source(r)
    key=r['id']
    checksum=sha(f)
    assert checksum==load(f.with_suffix('.sha.json'))['sha']
    out=LOCAL/'predictions'/(key+'.json')
    if not out.exists():
        im=nib.load(f)
        assert im.header.get_xyzt_units()[0]=='mm' and nib.aff2axcodes(im.affine)==('P','S','R')
        vol=np.asanyarray(im.dataobj)
        assert vol.ndim==3 and np.isfinite(vol).all()
        plan=load(ROOT/'proposal_eval/data/atlas.json')['sagittal']['plan']
        checked_plan(plan)
        assert plan['scope']=='whole' and not plan.get('target') and plan['fov']==[220,220]
        seed=hashlib.sha256(f'BME1332-acquired-grid-20261220-v1|IXI|{key}|0'.encode()).hexdigest()
        ns=int(np.random.default_rng(int(seed[:16],16)).integers(2**62))
        packet=Scanner(vol,im.affine).scout(noise_seed=ns)
        assert set(packet)=={'images','pixel_to_scanner'} and packet['images'].shape==(3,161,161)
        assert np.max(abs(packet['pixel_to_scanner']@[80,80,0,1]-[0,0,0,1]))<1e-7
        dig=hashlib.sha256(packet['images'].tobytes()+packet['pixel_to_scanner'].tobytes()).hexdigest()
        flags=[]
        mat,review=solve_registration(packet,flags)
        s,route=solve_plan(mat,plan,packet)
        assert route=='whole'
        P=homogeneous(np.column_stack((s.u,s.v,s.n)),s.center)
        save(out,dict(protocol=sha(LOCK),image=checksum,input_hash=dig,noise_seed=ns,code=sha(__file__),
            scanner_from_atlas=mat,scanner_from_plan=P,wh=s.fov,depth=s.thickness*s.count+(s.count-1)*s.gap,
            route=route,review=review,flags=flags),True)
    rec=load(out)
    assert rec['image']==checksum and rec['protocol']==sha(LOCK) and rec['code']==sha(__file__)
    return key,sha(out)

if __name__=='__main__':
    rows=eligible()
    t=time.time()
    res={}
    with ProcessPoolExecutor(max_workers=3) as pool:
        for j,(key,h) in enumerate(pool.map(case,rows),1):
            res[key]=h
            if j==1 or j%5==0 or j==len(rows):
                print('Planned',j,'/',len(rows),round(time.time()-t,1),'s',flush=True)
    if '--available' not in sys.argv:
        assert len(res)==40
        save(HERE/'predictions.json',dict(protocol=sha(LOCK),records=res,code=sha(__file__)),True)
