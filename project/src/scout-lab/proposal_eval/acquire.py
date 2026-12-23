"""Create the three-image inputs offline. Agents never receive the source or the applied motion."""
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib,json,os,sys,time
import numpy as np
from scipy.spatial.transform import Rotation
import nibabel as nib
from abc_eval import MAN,MODELS,ROOT,load,save,sha,sign
from abc_eval.cohorts import rowpath
from simulate import Scanner
from geometry import homogeneous
from .nfbs import BASE,LOC

DATA=BASE/'data'
OUT=BASE/'out'
SEED='course-scout-fov-20261219-v1'
def hashkey(s):return hashlib.sha256((SEED+'|'+s).encode()).hexdigest()
def split():
    data=load(DATA/'nfbs.json')['subjects']
    images=load(MAN/'images.json')
    hist=load(MAN/'manual_subjects.json')
    participants=[]
    for d in images:
        if d['split'] in ('train','valid') and d['contrast']=='T1':
            participants.append(dict(id=d['id'],cohort=d['site'],role=d['split'],
                            source=rowpath(d).relative_to(ROOT).as_posix(),sha=d['sha']))
    # The new AFID comparison is a retrospective 20/20 split of the historical 40.
    lhs=sorted((d['id'] for d in hist if d['cohort']=='LHSCPD'),key=lambda s:hashkey('split|'+s))
    for d in hist:
        role='snsx' if d['cohort']=='SNSX' else 'lhsdev' if d['id'] in lhs[:20] else 'lhstest'
        participants.append(dict(id=d['id'],cohort=d['cohort'],source=d['source'],sha=d['sha'],role=role))
    for id_,info in data.items():
        participants.append(dict(id=id_,cohort='NFBS',role='nfbs',source='proposal_eval/local/nfbs/t1/'+id_+'.nii.gz',
                                 sha=info['t1']['sha256']))
    assert Counter(p['role'] for p in participants)==dict(train=92,valid=26,lhsdev=20,lhstest=20,snsx=20,nfbs=125)
    assert len({d['id'] for d in participants})==len({d['sha'] for d in participants})==303
    old=images+hist+load(MAN/'field_images.json')
    ids={d['id'] for d in old}
    hashes={d['sha'] for d in old}
    for d in load(MAN/'plan_subjects.json')['rows']:
        ids.add(d['id']);hashes.add(d['image']['sha'])
    assert not ids.intersection(data) and not hashes.intersection(d['t1']['sha256'] for d in data.values())
    for r in participants:
        assert (ROOT/r['source']).is_file()
        r['trials']=[]
        # Primary pose is the first, sampled without any access to the anatomy.
        for t in range(3):
            key=hashkey(r['cohort']+'|'+r['id']+'|'+str(t))
            gen=np.random.default_rng(int(key[:16],16))
            u=gen.uniform(-10,10,3)
            a=gen.normal(size=3);a/=np.linalg.norm(a)
            angle=float(gen.uniform(0,10.))
            M=homogeneous(Rotation.from_rotvec(np.deg2rad(angle)*a).as_matrix(),u)
            r['trials'].append(dict(packet=key[-20:],pose=t+1,angle=angle,M=M.tolist(),seed=int(key[16:30],16)))
    assert len({p['packet'] for r in participants for p in r['trials']})==909
    save(DATA/'split.json',dict(seed=SEED,overlap_ids=0,overlap_raw_hashes=0,
          compared_id_count=len(ids),compared_source_hash_count=len(hashes),subjects=participants),True)
    print(Counter(x['role'] for x in participants),len(ids),len(hashes),flush=True)
    return participants
def roster():return load(DATA/'split.json')['subjects']
def packet(k):return LOC/'packets'/(k+'.npz')
def grid(im):
    aff=im.affine.copy()
    centre=np.array(im.shape,dtype=float)*.5-.5
    aff[:3,3]=-aff[:3,:3]@centre
    return aff
def path(k):return LOC/'B'/(k+'.json')
def simulate(r):
    f=ROOT/r['source']
    assert sha(f)==r['sha']
    obj=nib.load(f)
    assert len(obj.shape)==3 and np.isfinite(obj.affine).all()
    v=np.asanyarray(obj.dataobj,dtype=np.float32)
    assert np.isfinite(v).all() and v.max()>0
    G=grid(obj)
    for t in r['trials']:
        M=np.asarray(t['M'])
        assert t['angle']<10 and np.max(np.abs(M[:3,3]))<10
        p=packet(t['packet'])
        if p.exists():continue
        obs=Scanner(v,M@G).scout(t['seed'])
        assert set(obs)=={'images','pixel_to_scanner'} and obs['images'].shape==(3,161,161)
        assert np.max(abs(obs['pixel_to_scanner']@np.array([80,80,0,1])-np.array([0,0,0,1])))<1e-7
        with p.with_suffix('.tmp').open('wb') as fp:np.savez(fp,**obs)
        p.with_suffix('.tmp').replace(p)
    return 1

def register(k):
    from abc_eval.engine import solve_arrays
    f=packet(k)
    if path(k).exists():
        prev=load(path(k));assert prev['input']==sha(f)
        return int('failure' not in prev)
    with np.load(f,allow_pickle=False) as z:
        assert set(z.files)=={'images','pixel_to_scanner'}
        x,m=z['images'],z['pixel_to_scanner']
    try:
        b=solve_arrays(x,m,'B',prior_weight=1.0)
        d=b['diagnostics']
        data=dict(M=b['scanner_from_atlas'],route=d['contrast_route'],scores=d['per_plane'],flags=d['flags'],
                  delta_deg=d['multistart_deg'],delta_mm=d['multistart_shift_mm'],initial=d['initial_cnn'],cnn_prob=d['probability'])
    except (RuntimeError,FloatingPointError,ValueError) as err:
        data=dict(failure=str(err))
    save(path(k),dict(input=sha(f),**data),True)
    return int('failure' not in data)

def main(workers=3):
    DATA.mkdir(exist_ok=True);OUT.mkdir(exist_ok=True)
    for p in (LOC/'packets',LOC/'B'):p.mkdir(exist_ok=True,parents=True)
    rows=split()
    save(DATA/'acquisition.json',dict(role='All input grids centered using image header dimensions. Raw T1 intensities only.',
         pose='3 random poses per participant. First primary for FOV. Componentwise |t|<10 mm, rotation magnitude <10 degrees.',
         nominal='Each of three planes 161 by 161, in-plane 1.5 mm, thickness 5 mm. Not real GRE.',
         files=sign([Path(__file__),DATA/'nfbs.json',DATA/'split.json',ROOT/'simulate.py',ROOT/'abc_eval/engine.py',
            ROOT/'abc_eval/portable.py',MODELS/'cnn/portable.npz',MODELS/'fit.json',MODELS/'pyramid/index.json'])),True)
    keys=[t['packet'] for r in rows for t in r['trials']]
    with ProcessPoolExecutor(workers) as pool:
        for fn,inputs in ((simulate,rows),(register,keys)):
            tt=time.perf_counter();total=0
            for n,ok in enumerate(pool.map(fn,inputs),1):
                total+=ok
                if n%25==0 or n==len(inputs):
                    print(fn.__name__,n,'of',len(inputs),'successful',total,'seconds',round(time.perf_counter()-tt,1),flush=True)
    save(OUT/'B_seal.json',dict(acquisition=sha(DATA/'acquisition.json'),records={k:sha(path(k)) for k in keys}),True)
    print('B sealed',len(keys),flush=True)
if __name__=='__main__':main(int(sys.argv[1]) if len(sys.argv)>1 else 3)
