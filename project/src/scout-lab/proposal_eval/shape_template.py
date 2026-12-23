"""Derive a signed-distance template and plausible scales from 92 training persons."""
from .acquire import DATA,LOC,ROOT,OUT,roster,load,save,sha
from .box_geometry import AT_FRAME,support_file,reference,centre_size
from geometry import homogeneous
from scipy import ndimage as ndi
import nibabel as nib
import numpy as np
from pathlib import Path
import time
def main():
    people=[r for r in roster() if r['role']=='train']
    assert len(people)==92
    affine=homogeneous(np.eye(3)*2,[-104.,-138.,-102.])
    shape=(105,123,105)
    arr=np.zeros(shape,dtype=np.float32)
    bounds=[];sigs={};t0=time.time()
    for i,r in enumerate(people,1):
        mask=support_file(r)
        ref=reference(r)
        T=np.linalg.solve(ref['V'],ref['frame']@affine)
        values=np.asanyarray(nib.load(mask).dataobj,dtype=np.uint8)
        x=ndi.affine_transform(values,T[:3,:3],T[:3,3],output_shape=shape,output=np.float32,order=1,prefilter=False)
        arr+=x;bounds.append(ref['box'])
        sigs[r['id']]=dict(mask=sha(mask),frame=ref['frame'],box=ref['box'])
        if i%20==0:print('template',i,round(time.time()-t0,1),flush=True)
    arr/=len(people)
    inside=arr>=.5
    sdf=2*(ndi.distance_transform_edt(~inside)-ndi.distance_transform_edt(inside))
    sdf=ndi.gaussian_filter(sdf,1.25).astype('f4')
    grad=np.stack(np.gradient(sdf,2.))
    b=np.asarray(bounds);cent=b.mean(axis=1);sizes=b[:,1]-b[:,0]
    typical=np.median(sizes,axis=0)
    med=np.median(cent,axis=0)
    lo=np.maximum(.70,np.min(sizes,axis=0)/typical-.04)
    hi=np.minimum(1.32,np.max(sizes,axis=0)/typical+.04)
    dest=DATA/'shape.npz'
    with dest.open('wb') as f:
        np.savez_compressed(f,affine=affine,dist=sdf,gradient=grad,mean_centre=med,sizes=typical,lo=lo,hi=hi)
    save(DATA/'shape.json',dict(people=sigs,template=sha(dest),script=sha(__file__),mean=med,typical=typical,lo=lo,hi=hi),True)
    print('training only',len(people),'size',typical,'centre',med,'min/max scales',lo,hi,flush=True)
if __name__=='__main__':main()
