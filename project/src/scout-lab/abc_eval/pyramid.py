"""Derived arrays for the fixed MNI baseline and the trained B. No test image or label input."""
import numpy as np
from scipy import ndimage as ndi
from . import MODELS,MAN,load,save,sha,sign
from estimator import atlas_images,SCALES
from geometry import homogeneous,ATLAS
from functools import lru_cache

DST=MODELS/'pyramid'
STRIDE=(3,2,1)
def base(c):
    mni,origin=atlas_images()
    xyz=np.ogrid[:182,:218,:182]
    w=np.exp(-.5*sum(((q+origin[i]-[0.,-16.,-2.][i])/[35.,48.,30.][i])**2 for i,q in enumerate(xyz))).astype(np.float32)
    w+=.035
    if c=="MNI":return mni,w
    rec=load(MODELS/'fit.json')['templates'][c]
    p=MODELS/rec['filename']
    assert sha(p)==rec['sha']
    with np.load(p,allow_pickle=False) as f:
        assert np.allclose(f["affine"],homogeneous(translation=origin))
        a=f["center"].astype(np.float32)
        if c=='T1':a=.75*a+.25*mni
        conf=f["confidence"].astype(np.float32)
    return a,w*(.25+.75*conf)+.006
def make():
    DST.mkdir(exist_ok=True,parents=True)
    if (MAN/'reg_frozen.json').exists() and (DST/'index.json').exists():
        raise RuntimeError('Pyramid already frozen')
    todo=[]
    for c in ('MNI','T1','T2','PD'):
        a,w=base(c)
        for j,(sig,s) in enumerate(zip(SCALES,STRIDE)):
            sub=(slice(None,None,s),)*3
            v=ndi.gaussian_filter(a,sig)[sub].copy()
            data=[v,w[sub]]
            if c!="MNI":
                low=ndi.gaussian_filter(a,max(8.,2.*sig))[sub]
                data.append((v-low)/(.35+low))
            p=DST/(c+str(j)+'.npy')
            np.save(p,np.stack(data),allow_pickle=False)
            todo.append(p)
        print('wrote',c,flush=True)
    save(DST/'index.json',dict(files=sign(todo),source=sha(__file__),MNI=sha(ATLAS/'T1w.nii.gz'),
                             fit=sha(MODELS/'fit.json'),stride=STRIDE,sigma=SCALES),True)
@lru_cache(maxsize=12)
def readlevel(c,l):return np.load(DST/(c+str(l)+".npy"),mmap_mode='r',allow_pickle=False)
if __name__=="__main__":make()
