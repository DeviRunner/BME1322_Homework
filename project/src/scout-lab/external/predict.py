"""Fixed-model experiment. No external fiducials are opened in this file."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import argparse
from functools import lru_cache
import importlib.util
import time
import numpy as np
import nibabel as nib
from fetch import HERE,DATA,ids,inventory,validated
from audit import WORK,OUTPUT,freeze,LOCK
from geometry import ROOT, Stack, read_json, write_json, points, homogeneous, require_rigid, relative_rotation
from simulate import Scanner, perturbation, seed_for, save_scout
from infer import solve
import estimator as original
from fetch_data import digest

PROTOCOL=read_json(HERE/"protocol.json")
CFG=read_json(ROOT/"protocol.json")
PLAN=Stack.from_plan(read_json(ROOT/"plans/whole-acpc.json"))
SPLIT=read_json(OUTPUT/"split-audit.json")
MODELS=PROTOCOL["variants"]
assert set(SPLIT["test"]).isdisjoint(SPLIT["train"])
assert list(MODELS)[:2]==["A","C"]


def signatures():
    return {"frozen":digest(LOCK),"inference":digest(Path(__file__))}


@lru_cache(None)
def crossed_solver():
    """In a private copy of the same solver, cross only appearance & fixed support.

    For each smoothing level get the two precomputed appearance and weighting
    inputs of the original solver. No new image information enters either one.
    """
    spec=importlib.util.spec_from_file_location("crossed",ROOT/"estimator.py")
    crossed=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(crossed)
    def refs(sigma,variant):
        image_name,mask_name=MODELS[variant]
        image,_,base=original.references(sigma,image_name)
        _,mask,b=original.references(sigma,mask_name)
        np.testing.assert_array_equal(b,base)
        return image,mask,base
    crossed.references=refs
    return crossed


def run_model(packet,method):
    if method in ("A","C"):
        return solve(packet,model=MODELS[method][0])
    images,mats=original.load_scout(packet)
    T,info=crossed_solver().estimate(images,mats,method)
    return {"scanner_from_atlas":require_rigid(np.linalg.inv(T)),"atlas_from_scanner":T,
            "diagnostics":info}


def prediction_file(cohort,subject):
    return OUTPUT/"predictions"/cohort/(subject+".json")


def scan(row,subject,cohort):
    path=validated(row)
    key=digest(path)
    if key in set(SPLIT["sha256_by_subject"].values()):
        raise RuntimeError("Duplicate source scan in external cohort")
    image=nib.load(path)
    affine=image.affine
    spacing=tuple(float(n) for n in image.header.get_zooms())
    center=points(affine,(np.array(image.shape)-1)/2)
    meta={"sha256":key,"source_key":row["key"],"shape":list(image.shape),"spacing":spacing,
          "qform":int(image.header["qform_code"]),"sform":int(image.header["sform_code"]),
          "units":image.header.get_xyzt_units()[0],"grid_center_RAS":center,"source_affine":affine,
          "origin_voxel":points(np.linalg.inv(affine),np.zeros(3))}
    if meta["qform"] and meta["sform"]:
        meta["q_s_maxdiff"]=float(abs(image.get_qform()-image.get_sform()).max())
    if len(spacing)!=3 or meta["units"]!="mm" or not (meta["qform"] or meta["sform"]):
        return None,meta,"Unknown 3D scanner geometry or units"
    motion=perturbation(subject,1,CFG["seed"])
    if cohort=="grid_center":
        motion=motion@homogeneous(translation=-center)
    simulator=Scanner.from_file(path,motion)
    packet=simulator.scout(seed_for(subject,1,CFG["seed"]))
    output=WORK/cohort/subject
    output.mkdir(exist_ok=True,parents=True)
    dest=output/"scout.npz"
    np.savez_compressed(dest,**packet)
    meta["scanner_from_native"]=motion
    meta["motion_deg"]=relative_rotation(motion,np.eye(4))
    meta["scout_std"]=np.std(packet["images"],axis=(1,2))
    return dest,meta,None


def run(item):
    cohort,subject,row=item
    started=time.monotonic()
    out=prediction_file(cohort,subject)
    lock=signatures()
    if out.exists() and read_json(out)["signatures"]==lock:
        return
    info={"id":subject,"cohort":cohort,"signatures":lock,"models":{}}
    if cohort=="original":
        assert subject in SPLIT["test"]
        prior=ROOT/"results/held_out"/subject/"pose-1"
        packet=prior/"scouts/scout.npz"
        info["geometry"]={"scanner_from_native":read_json(prior/"simulator/truth.json")["scanner_from_native"],
                          "sha256":SPLIT["sha256_by_subject"][subject]}
    else:
        packet,meta,problem=scan(row,subject,cohort)
        info["geometry"]=meta
        if problem:info["problem"]=problem
    if packet:info["packet_sha256"]=digest(packet)
    for name in (MODELS if cohort!="grid_center" else ["A","C"]):
        if not packet:continue
        try:
            d=run_model(packet,name)
        except (ValueError,FloatingPointError,np.linalg.LinAlgError) as err:
            info["models"][name]={"error":str(err)}
            continue
        P=require_rigid(d["scanner_from_atlas"])
        x={"scanner_from_atlas":P,"diagnostics":d["diagnostics"],
           "center":PLAN.transform(P).center,"normal":PLAN.transform(P).n}
        if cohort=="original" and name in ["A","C"]:
            old=read_json(prior/name/"registration.json")["scanner_from_atlas"]
            x["rerun_matrix_error"]=float(abs(P-np.asarray(old)).max())
            np.testing.assert_allclose(P,old,atol=1e-6)
        info["models"][name]=x
    write_json(out,info)
    print(cohort,subject,"stored",round(time.monotonic()-started,1),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--jobs",type=int,default=2)
    parser.add_argument("--cohort",choices=["all","original","external","grid_center"],default="all")
    parser.add_argument("--available",action="store_true")
    args=parser.parse_args()
    frozen=freeze()
    items=inventory()
    spec=[args.cohort] if args.cohort!="all" else ["original","external","grid_center"]
    jobs=[]
    for cohort in spec:
        for subject in (CFG["held_out"] if cohort=="original" else frozen["external_ids"]):
            row=None if cohort=="original" else items["images/"+subject+".nii.gz"]
            if row and args.available and not (DATA/row["name"]).is_file():continue
            jobs.append((cohort,subject,row))
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(run,jobs))
    print("finished",len(jobs),flush=True)


if __name__=="__main__":main()

