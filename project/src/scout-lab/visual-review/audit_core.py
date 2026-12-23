"""Separate, read-only visual audit of the source plan and the previously saved registrations."""
from pathlib import Path
import os, sys
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parent))
import csv, json, math
import numpy as np
import nibabel as nib
from geometry import ROOT, ATLAS, Stack, read_json, array, points, unit, compare, angle, require_rigid, homogeneous, relative_rotation
from references import landmarks, acpc_transform
from geometry import write_json
from simulate import native_file, sample
EX=ROOT/"external"
ER=EX/"results"
H=ROOT/"results/held_out"
PLAN=read_json(ROOT/"plans/whole-acpc.json")
TEMP=Stack.from_plan(PLAN)
SRC=landmarks(ATLAS/"afids.fcsv")
P=array(PLAN["referencePointsRAS"])
CC=array(read_json(ROOT/"plans/whole-callosal.json")["referencePointsRAS"])
PROJ=SRC[:2].copy()
PROJ[:,0]=0
np.testing.assert_allclose(P,PROJ,atol=1e-8)
assert TEMP.basis=="acpc"
assert abs((P[0]-P[1])@TEMP.n)<5e-5

def read_rows(f):
    with f.open(encoding="utf-8-sig",newline="") as h:
        return list(csv.DictReader(h))

def cohort(s):
    return "original" if s.startswith("sub-C") else "external"

def paths(s):
    if cohort(s)=="original":return native_file(s), ROOT/"data/ds004470"/(s+"_afids.fcsv")
    return EX/"data/images"/(s+".nii.gz"),EX/"data/reference"/(s+".fcsv")

def pt(p):return np.array(p,dtype=float)

class Case:
    def __init__(self,s,run=1,scheme=None):
        self.s=s
        self.c=scheme or cohort(s)
        self.run=run
        self.im_path,self.land_path=paths(s)
        self.raw=landmarks(self.land_path)
        if self.c=="original":
            folder=H/s/f"pose-{run}"
            self.motion=require_rigid(read_json(folder/"simulator/truth.json")["scanner_from_native"])
            self.matrices={k:require_rigid(read_json(folder/k/"registration.json")["scanner_from_atlas"]) for k in ("A","B","C")}
            self.packet=folder/"scouts/scout.npz"
        else:
            assert run==1
            rec=read_json(ER/"predictions"/self.c/(s+".json"))
            self.motion=require_rigid(rec["geometry"]["scanner_from_native"])
            self.matrices={k:require_rigid(item["scanner_from_atlas"]) for k,item in rec["models"].items() if "error" not in item}
            self.packet=EX/"work"/self.c/s/"scout.npz"
        self.xyz=points(self.motion,self.raw)
        self.ref=acpc_transform(self.xyz)
        self.plan=TEMP.transform(self.ref)
        self.mid=self.xyz[:2].mean(0)
        self.basis=np.stack([self.plan.u,self.plan.v,self.plan.n],axis=1)
    def image(self):
        im=nib.load(self.im_path)
        return np.asanyarray(im.dataobj),self.motion@im.affine
    def mapped(self,k="C",pts=P):
        return points(self.matrices[k],pts)

def scores(obj,m):
    out=TEMP.transform(m)
    a=compare(out,obj.plan)
    frame=obj.basis
    q=out.n@frame
    if q[-1]<0:q=-q
    a["pitch_deg"]=np.degrees(np.arctan2(-q[1],q[2]))
    a["roll_deg"]=np.degrees(np.arctan2(-q[0],q[2]))
    p=points(m,P)
    delta=(p-obj.xyz[:2])@frame
    unprojected=points(m,SRC[:2])
    for j,k in enumerate(("AC","PC")):
        for col,axis in enumerate(("lr","ap","normal")):a[f"{k}_{axis}_mm"]=delta[j,col]
        a[k+"_error_mm"]=np.linalg.norm(delta[j])
        a[k+"_raw_fiducial_tre_mm"]=np.linalg.norm(unprojected[j]-obj.xyz[j])
    a["anchormid_mm"]=np.linalg.norm(p.mean(0)-obj.mid)
    a["acpc_length_mm"]=np.linalg.norm(obj.xyz[0]-obj.xyz[1])
    a["delta_length_mm"]=np.linalg.norm(p[0]-p[1])-a["acpc_length_mm"]
    a["normal_difference_mm"]=delta[0,2]-delta[1,2]
    a["joint_pass"]=bool(a["angle_deg"]<=5 and a["normal_offset_mm"]<=3)
    return a

