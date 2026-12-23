"""Simulate training packets only for previously locked development persons."""
import numpy as np
import sys,time
from concurrent.futures import ProcessPoolExecutor
from scipy.spatial.transform import Rotation
import nibabel as nib
from .acquire import ROOT,LOC,DATA,roster,save,load,grid,packet,hashkey,sha
from simulate import Scanner
from geometry import homogeneous
def one(r):
    if r['role'] not in ('train','valid'):raise ValueError('Training/validation only')
    role=r['role']
    p=LOC/'learning'/(r['id']+'.npz')
    mask=LOC/'proxy'/(r['id']+'.nii.gz')
    info=load(mask.with_suffix('.json'))
    assert info['source']==r['sha'] and info['mask']==sha(mask)
    assert r['sha']==sha(ROOT/r['source'])
    m=nib.load(mask);obj=nib.load(ROOT/r['source'])
    assert m.shape==obj.shape and np.allclose(m.affine,obj.affine,atol=1e-4)
    v=np.asanyarray(obj.dataobj,dtype=np.float32)
    y=np.asanyarray(m.dataobj,dtype=np.float32)
    G=grid(obj);xlist=[];ylist=[]
    g=np.random.default_rng(int(hashkey('segtrain|'+r['id'])[:15],16))
    for t in range(12 if role=='train' else 3):
        if t<3:
            ref=r['trials'][t];M=np.asarray(ref['M'])
            with np.load(packet(ref['packet']),allow_pickle=False) as f:im=f['images']
        else:
            angle=g.normal(size=3);angle*=np.deg2rad(g.uniform(0,10))/np.linalg.norm(angle)
            M=homogeneous(Rotation.from_rotvec(angle).as_matrix(),g.uniform(-10,10,3))
            im=Scanner(v,M@G).scout(int(g.integers(1<<59)))['images']
        # Average the true mask through the slab along the same normal, without noise.
        inside=Scanner(y,M@G).scout(1,noise=0.)['images']
        xlist.append(np.rint(np.clip(im,0,1.275)*200).astype('u1'))
        ylist.append((inside>.5**.82).astype('u1'))
    with p.open('wb') as out:np.savez(out,x=np.concatenate(xlist),y=np.concatenate(ylist))
    return dict(role=role,id=r['id'],sha=sha(p),source=r['sha'],mask=info['mask'],n=len(xlist)*3)
if __name__=='__main__':
    (LOC/'learning').mkdir(exist_ok=True,parents=True)
    rows=[r for r in roster() if r['role'] in ('train','valid')]
    assert len(rows)==118
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv)>1 else 2) as pool:
        ts=time.perf_counter();b=[]
        for row in pool.map(one,rows):
            b.append(row)
            if len(b)%10==0:print(len(b),round(time.perf_counter()-ts,1),flush=True)
    save(DATA/'learn_input.json',dict(generator=sha(__file__),subjects=b),True)
    print({v:sum(r['n'] for r in b if r['role']==v) for v in ['train','valid']})
