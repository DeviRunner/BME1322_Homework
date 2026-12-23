"""Simulation only. Expose each follow-up case as a virtual scanner with fixed motion.
All inputs use the file's released coordinate origin, with no landmark recentering.
"""
from pathlib import Path
import json
import os
import numpy as np
import nibabel as nib
from geometry import ROOT, homogeneous, require_rigid, write_json,read_json
from simulate import Scanner,perturbation,seed_for,native_file
from fetch_data import digest
from infer import solve
from . import HERE

DATA=HERE/"data"
WORK=HERE/"work"/"virtual"
SUBJECTS=("chu-10","chu-12")+tuple(f"cobra-{i}" for i in range(1,6))

def scan_path(sub):
    if sub not in SUBJECTS: raise ValueError("Unlisted study subject")
    if sub.startswith("cobra-"):return DATA/"cobra"/f"brain{sub[6:]}_t1.mnc"
    return DATA/"chu"/f"sub-{sub[4:]}_acq-t1wmprage070iso_T1w.nii.gz"

def minc_frame(h):
    root=h["minc-2.0"]
    dims=root["image/0/image"].attrs["dimorder"].decode().split(",")
    if sorted(dims)!=["xspace","yspace","zspace"]:raise ValueError("Expected 3D MINC")
    axes=[root["dimensions/"+d].attrs for d in dims]
    directions=np.column_stack([d.get("direction_cosines",np.eye(3)["xyz".index(k[0])]) for k,d in zip(dims,axes)])
    return homogeneous(directions@np.diag([d["step"] for d in axes]),directions@np.array([d["start"] for d in axes]))

def read_minc(path):
    import h5py
    # Read in the FILE dimension order. MINC stores world coordinates in RAS.
    # Validate against nibabel, including cases where order is x,z,y.
    with h5py.File(path,"r") as h:
        A=minc_frame(h)
        d=h["minc-2.0/image/0"]
        raw=d["image"]
        lo,hi=raw.attrs["valid_range"]
        vmin,vmax=d["image-min"][()],d["image-max"][()]
        if vmin.shape!=(raw.shape[0],):raise ValueError("Unexpected intensity scaling")
        data=np.empty(raw.shape,np.float32)
        for start in range(0,len(raw),12):
            s=slice(start,start+12)
            data[s]=(raw[s].astype(np.float32)-lo)*((vmax[s]-vmin[s])/(hi-lo))[:,None,None]+vmin[s,None,None]
        ni=nib.load(path)
        np.testing.assert_allclose(A,ni.affine,atol=1e-6)
        assert data.shape==ni.shape
        # Cross-check a full plane independently, with embedded MINC real-value scaling.
        ix=ni.shape[0]//2
        np.testing.assert_allclose(data[ix],np.asanyarray(ni.dataobj[ix:ix+1])[0],atol=.003,rtol=1e-5)
    return data,A

def scanner(sub,trial=1):
    path=scan_path(sub)
    D=perturbation(sub,trial)
    if path.suffix==".mnc":
        buf,A=read_minc(path)
        return Scanner(buf,D@A)
    return Scanner.from_file(path,D)

def scout_file(sub):
    return WORK/sub/"scout.npz"

def initialize(sub,device):
    folder=WORK/sub
    pose=folder/"C.json"
    scout=scout_file(sub)
    if pose.is_file():
        sig=read_json(folder/"simulator.json")
        if digest(scout)!=sig["packet_sha256"]:raise ValueError("Cached scout mismatch")
        return read_json(pose)
    folder.mkdir(exist_ok=True,parents=True)
    first=device.scout(seed_for(sub,1))
    np.savez_compressed(scout,**first)
    write_json(folder/"simulator.json",dict(id=sub,image=scan_path(sub).name,image_hash=digest(scan_path(sub)),
        scanner_from_file=perturbation(sub,1),voxel_to_scanner=device.voxel_to_scanner,original_shape=device.image.shape,
        packet_sha256=digest(scout),origin="file RAS, no anatomy-dependent center",
        simulator="virtual motion, T1-derived scout, not measured GRE"))
    try:
        reg=solve(scout,"calibrated")
    except ValueError as exc:
        reg={"error":str(exc)}
    write_json(pose,reg)
    return read_json(pose)

if __name__=="__main__":
    for sub in SUBJECTS:
        machine=scanner(sub)
        res=initialize(sub,machine)
        print(sub,res.get("error",res.get("diagnostics",{}).get("score")),res.get("diagnostics",{}).get("flags"),flush=True)
        del machine
