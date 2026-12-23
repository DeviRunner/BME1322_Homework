"""Group mean midslab reconstructions in each acquired and planned screen frame.

These images illustrate composition only. All quantitative scores use the references.
"""
import numpy as np
import nibabel as nib
from simulate import sample
from . import LOCAL,ROOT,LOCK,GROUPS,load
from .project import frame,planned


def section(vol,V,p,wh,n=256):
    row,col=np.mgrid[:n,:n]
    xy=p[:3,3,None,None]+p[:3,0,None,None]*wh[0]*((col+.5)/n-.5)+p[:3,1,None,None]*wh[1]*(.5-(row+.5)/n)
    return np.mean([sample(vol,V,xy+p[:3,2,None,None]*t) for t in [-1.2,-.6,0.,.6,1.2]],axis=0)


def main():
    all_rows=load(LOCK)['participants']
    means=[]
    for g in GROUPS:
        group=[]
        for r in [r for r in all_rows if r['cohort']==g]:
            im=nib.load(ROOT/r['source'])
            p,w,_,_=frame(im,g)
            q,h,_=planned(r,0)
            vol=np.asanyarray(im.dataobj)
            block=np.stack([section(vol,im.affine,b,s) for b,s in [(p,w),(q,h)]])
            group.append(np.clip(block/np.percentile(block,99.5),0.,1.))
        means.append(np.mean(group,axis=0))
        print('Computed',g,len(group),flush=True)
    assert np.isfinite(means).all()
    np.save(LOCAL/'mean_slabs.npy',np.array(means),allow_pickle=False)

if __name__=='__main__':
    main()
