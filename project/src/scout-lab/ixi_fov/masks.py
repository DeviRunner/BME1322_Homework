"""Independent volume-only reference support on the native image grid."""
import sys,time,gc
import torch
import numpy as np
import nibabel as nib
from scipy import ndimage as ndi
from proposal_eval import support as ss
from . import ROOT, HERE, LOCK, LOCAL, sha, load, save, verify_files
from .select import source

def create(r,w):
    f=source(r)
    dst=LOCAL/'masks'/(r['id']+'.nii.gz')
    rec=dst.with_suffix('.json')
    assert sha(f)==load(f.with_suffix('.sha.json'))['sha']
    if not rec.exists():
        img=nib.load(f)
        x,M=ss.conform(img)
        try:
            y=ss.predict(x,w)
        except torch.cuda.OutOfMemoryError:
            gc.collect()
            torch.cuda.empty_cache()
            y=ss.predict(x,ss.weights('cpu'))
        assert np.isfinite(y).all()
        raw=ss.warp(y,M,img.shape,1,100)<1.
        cc,n=ndi.label(raw)
        assert n>0
        mask=ndi.binary_fill_holes(cc==(1+np.argmax(np.bincount(cc.ravel())[1:])))
        vol=abs(float(np.linalg.det(img.affine[:3,:3])))*mask.sum()/1000.
        nii=nib.Nifti1Image(mask.astype('u1'),img.affine)
        nii.header.set_xyzt_units('mm')
        nib.save(nii,dst)
        save(rec,dict(image=sha(f),code=sha(__file__),adapter=sha(ss.__file__),weights=ss.DIGEST,
                      mask=sha(dst),ml=vol,edge=any(np.take(mask,[0,-1],axis=i).any() for i in range(3))),True)
    d=load(rec)
    assert d['mask']==sha(dst) and d['image']==sha(f) and d['code']==sha(__file__) and d['adapter']==sha(ss.__file__)
    return sha(rec)

if __name__=='__main__':
    torch.set_num_threads(2)
    torch.backends.cudnn.benchmark=False
    assert ss.WEIGHTS.is_file() and sha(ss.WEIGHTS)==ss.DIGEST
    torch_device='cuda' if torch.cuda.is_available() else 'cpu'
    (LOCAL/'masks').mkdir(exist_ok=True,parents=True)
    spec=load(LOCK)
    verify_files(spec['files'])
    w=ss.weights(torch_device)
    rows=spec['subjects']
    if '--available' in sys.argv:
        rows=[r for r in rows if source(r).is_file() and source(r).with_suffix('.sha.json').exists()]
    t=time.time()
    res={}
    for j,r in enumerate(rows,1):
        res[r['id']]=create(r,w)
        if j==1 or j%5==0 or j==len(rows):
            print('Mask',torch_device,j,'/',len(rows),round(time.time()-t,1),'s',flush=True)
    if '--available' not in sys.argv:
        assert len(res)==40
        save(HERE/'masks.json',dict(protocol=sha(LOCK),code=sha(__file__),records=res),True)
