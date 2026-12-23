"""Fit an independent empirical 3D reference model on the development cohort only.

Each native T1 is placed into an AC-PC/midline frame using development annotations.
Use the voxelwise robust average as a supervised population model of full-volume
appearance. The held-out participants are never part of this fitting step.
"""
import argparse
import numpy as np
import nibabel as nib
from scipy.ndimage import gaussian_filter
from geometry import ATLAS,ROOT,DATA,write_json
from references import manual
from simulate import native_file,resample,save_nifti
from fetch_data import digest

DEV=tuple(f"sub-C{i:03d}" for i in range(1,13))
TEST=tuple(f"sub-C{i:03d}" for i in range(13,35) if i not in (14,17))


def aligned(subject,out_affine,shape):
    if subject not in DEV:
        raise ValueError("Training is restricted to sub-C001 through sub-C012")
    native=nib.load(native_file(subject))
    _,M=manual(subject,np.eye(4))  # native <- anatomical template
    vol=np.asanyarray(native.dataobj)
    # robust winsorized scale, based solely on each development volume
    subset=vol[::2,::2,::2]
    hi=np.percentile(subset[subset>0],96.)
    sampled=resample(vol,native.affine,shape,M@out_affine)
    return np.clip(sampled/hi,0.,1.10)


def fit(out,names=DEV):
    if not set(names).issubset(DEV) or len(set(names))!=len(names):
        raise ValueError("Bad split")
    ref=nib.load(ATLAS/"T1w.nii.gz")
    arrays=[]
    manifest=[]
    for s in names:
        arrays.append(aligned(s,ref.affine,ref.shape))
        manifest.append({"id":s,"t1":digest(native_file(s)),
                         "afids":digest(DATA/"ds004470"/(s+"_afids.fcsv"))})
        print("fit",s,flush=True)
    # Trim the most extreme high/low intensity per voxel, retaining actual spatial scale.
    a=np.stack(arrays,axis=0)
    avg=(a.sum(axis=0)-a.max(axis=0)-a.min(axis=0))/(len(a)-2)
    avg=gaussian_filter(avg,.45)
    path=out/"control_mean.nii.gz"
    save_nifti(path,avg.astype('float32'),ref.affine)
    write_json(out/"model.json",{
        "model":"3D annotated population appearance + Mattes MI",
        "space":"AC-PC-normalized SNSX on the MNI152NLin6Asym grid, rigid dev alignment",
        "training":manifest,"mean_sha256":digest(path),"evaluation_exclusions":list(TEST)})
    return avg


if __name__=="__main__":
    fit(ROOT/"models")

