"""Read author-provided FSL transforms for the 3T labels & figure planes. No registration inference imports this module."""
from .plan_fetch import UNC,unc,fzip
from . import MAN,sha,save,load
import numpy as np,nibabel as nib
from concurrent.futures import ThreadPoolExecutor

def name(n):return f"invol2refvol_sub-{n:02d}_3Tt1w_7Tt1w.txt"
def get_matrices():
    fzip.HERE=UNC;fzip.FILES["chen"]=(41605158,4532847420)
    table={r.filename:r for r in fzip.directory("chen") if r.filename.startswith("dataset/")}
    rows=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(1,11):
            ent="dataset/Aligned/"+name(i)
            obj=table[ent]
            fzip.get_member("chen",obj,name(i),pool)
            stem="sub-%02d"%i
            a=table[f"dataset/Aligned/{stem}/ses-2/anat/{stem}_ses-2_T1w_defaced_registered.nii.gz"]
            b=table[f"dataset/Nifti/{stem}/ses-2/anat/{stem}_ses-2_T1w_defaced.nii.gz"]
            rows.append(dict(id=stem,filename=ent,sha=sha(UNC/name(i)),crc=obj.CRC,crc7same=a.CRC==b.CRC))
    save(MAN/"unc-transforms.json",rows,True)
    print("7T direct archived identities",sum(r['crc7same'] for r in rows))
def fslvox(im):
    x,y,z=im.header.get_zooms()[:3];m=np.diag([x,y,z,1.])
    if np.linalg.det(im.affine[:3,:3])>0:
        m[0,0]*=-1.;m[0,3]=(im.shape[0]-1)*x
    return m
def world_from_aligned(i,ses):
    if str(ses)=="2":return np.eye(4)
    a,b=[nib.load(unc(i,'T1',s)) for s in ("1","2")]
    av=fslvox(a);bv=fslvox(b)
    tx=np.loadtxt(UNC/name(i))
    return a.affine@np.linalg.solve(av,np.linalg.solve(tx,bv))@np.linalg.inv(b.affine)
if __name__=="__main__":get_matrices()
