"""Leave-one-out follow-up check under synthetic residual errors on development only.
No existing A/C registrations or test observations are used here.
"""
from geometry import points, array, ROOT, Stack, read_json, homogeneous, compare, angle
from simulate import Scanner, native_file
from references import manual
from train_control import DEV
from scipy.spatial.transform import Rotation
import numpy as np
from . import midline
from .scanner import observe

def check():
    tp=Stack.from_plan(read_json(ROOT/"plans"/"whole-acpc.json"))
    rng=np.random.default_rng(732)
    vals=[]
    for k,name in enumerate(DEV):
        coords,ref=manual(name,np.eye(4))
        dev=Scanner.from_file(native_file(name),np.eye(4))
        for j in range(3):
            delta=homogeneous(Rotation.from_euler("xyz",rng.normal(0,[3.,2.,2.]),degrees=True).as_matrix(),rng.normal(0,[1.3,2.4,2.1]))
            M=ref@delta
            obs=observe(dev,midline.request(M),k*3+j)
            res=midline.detect(M,obs,exclude=k)
            new,flags=midline.adjust(M,res,"acpc")
            base=compare(tp.transform(M),tp.transform(ref))
            out=compare(tp.transform(new),tp.transform(ref))
            pts=np.array([v["scanner"] for v in res["landmarks"].values()])[:4]
            err=np.linalg.norm(pts-coords[[0,1,18,19]],axis=1)
            vals.append([base["angle_deg"],out["angle_deg"],base["normal_offset_mm"],out["normal_offset_mm"],*err,len(flags)>0])
            if j==0:print(name,np.round(vals[-1],2),flags,flush=True)
    for p in (50,90):print(p,np.round(np.percentile(vals,p,axis=0),3))
    print("flagged",np.sum(np.array(vals)[:,-1]))

if __name__=="__main__":check()
