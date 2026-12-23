"""Generate scouts, plan, and virtually acquire a stack. Real devices are never contacted."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
from geometry import ROOT, DATA, ATLAS, Stack, homogeneous, read_json, write_json, CONVENTIONS
from simulate import (Scanner, perturbation, seed_for, native_file, save_scout, save_nifti)
from fetch_data import digest, file_ok, manifest
from infer import solve
from full_model import estimate_3d

CONFIG=read_json(ROOT/"protocol.json")
PRIMARY=ROOT/"plans/whole-acpc.json"
MODEL_NAMES={"A":"3 scouts / MNI","B":"Full 3D / trained control","C":"3 scouts / calibrated"}


def protocol_signature():
    files=["protocol.json","estimator.py","infer.py","geometry.py","simulate.py","full_model.py",
           "train_control.py","run_experiment.py","references.py","models/model.json","plans/whole-acpc.json"]
    return {f:digest(ROOT/f) for f in files}


def validate_data(subject):
    entries=[e for e in manifest() if e["name"]==subject+"_T1w.nii.gz"]
    if len(entries)!=1 or not file_ok(native_file(subject),entries[0]["size"],entries[0]["md5"]):
        raise ValueError("Missing or incomplete T1 for "+subject+"; run fetch_data.py")


def plan_from_request(plan_path,prompts,folder):
    if prompts:
        plan_path=folder/"requested-template.json"
        folder.mkdir(parents=True,exist_ok=True)
        subprocess.run(["node",str(ROOT/"template_plan.cjs"),str(plan_path),*prompts],check=True)
    return read_json(plan_path)


def run_case(subject,trial,folder,plan,acquire=True,save_moved=False,seed=1332,calibrate=True):
    """The simulator owns the full image. solve() is given ONLY a two-array scout file."""
    start=time.monotonic()
    validate_data(subject)
    folder=Path(folder)
    packet=folder/"scouts/scout.npz"
    template=Stack.from_plan(plan)
    write_json(folder/"template-plan.json",plan)
    motion=perturbation(subject,trial,seed)
    simulator=Scanner.from_file(native_file(subject),motion)
    write_json(folder/"simulator/truth.json",{
        "subject":subject,"trial":trial,"seed":seed,"scanner_from_native":motion,
        "native_voxel_to_scanner":simulator.voxel_to_scanner,"simulationOnly":True})
    save_scout(packet.parent,simulator.scout(seed_for(subject,trial,seed)))
    # No native image handle, scan affine or perturbation is passed to the 2D/3D model.
    models={"A":solve(packet,model="mni")}
    if calibrate:
        models["C"]=solve(packet,model="calibrated")
    # Freshly rasterized 3D input with a standard, constant grid across subjects/trials.
    volume,grid=simulator.volume(CONFIG["control_input_mm"])
    if save_moved:
        save_nifti(folder/"simulator/control_input_1p5mm.nii.gz",volume,grid)
    B,info=estimate_3d(volume,grid)
    del volume
    models["B"]={"coordinates":CONVENTIONS,"scanner_from_atlas":B,"atlas_from_scanner":np.linalg.inv(B),
                 "simulationOnly":True,"diagnostics":info}
    for name,result in models.items():
        dest=folder/name
        write_json(dest/"registration.json",result)
        moved=template.transform(result["scanner_from_atlas"])
        if acquire:
            simulator.export_scan(dest,moved)
        else:
            write_json(dest/"plan.json",moved.export())
    if save_moved:
        # Exact 0.7 mm isotropic output for inspection. The simulation above samples
        # from the original source with a single pull interpolation, not this copy.
        full,m=simulator.volume(.7)
        save_nifti(folder/"simulator/moved_0p7mm.nii.gz",np.rint(full).astype("int16"),m)
        del full
    write_json(folder/"complete.json",{"subject":subject,"trial":trial,"models":list(models),
        "acquired":acquire,"isotropic_copy":save_moved,"elapsed_seconds":time.monotonic()-start,
        "fingerprint":protocol_signature()})
    print(subject,trial,"OK",round(time.monotonic()-start,1),"s",flush=True)


def batch_one(args):
    subject,base,repeats,acquire=args
    plan=read_json(PRIMARY)
    for trial in repeats:
        folder=base/subject/f"pose-{trial}"
        status=folder/"complete.json"
        if status.exists():
            previous=read_json(status)
            if previous["fingerprint"]==protocol_signature() and (previous["acquired"] or not (acquire and trial==1)):
                continue
        run_case(subject,trial,folder,plan,acquire=acquire and trial==1)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--subject",default="sub-C013",choices=CONFIG["development"]+CONFIG["held_out"])
    p.add_argument("--trial",type=int,default=1)
    p.add_argument("--seed",type=int,default=1332)
    p.add_argument("--out",type=Path)
    p.add_argument("--plan",type=Path,default=PRIMARY)
    p.add_argument("--prompt",action="append",help="Natural-language command. Repeat for a dialogue.")
    p.add_argument("--save-moved",action="store_true")
    p.add_argument("--no-scan",action="store_true")
    p.add_argument("--batch",choices=["development","held_out"])
    p.add_argument("--available",action="store_true",help="Run complete downloads only, then rerun to resume")
    p.add_argument("--jobs",type=int,default=2)
    p.add_argument("--primary-only",action="store_true")
    args=p.parse_args()
    if not args.batch:
        out=(args.out or ROOT/"results/example").resolve()
        plan=plan_from_request(args.plan,args.prompt,out)
        run_case(args.subject,args.trial,out,plan,not args.no_scan,args.save_moved,args.seed)
        return
    if args.prompt or args.plan!=PRIMARY or args.seed!=1332 or args.save_moved or args.trial!=1:
        p.error("Batch uses the frozen protocol. Specify a single subject for custom parameters.")
    base=args.out or ROOT/"results"/args.batch
    base.mkdir(exist_ok=True,parents=True)
    subjects=CONFIG[args.batch]
    if args.available:
        subjects=[x for x in subjects if native_file(x).exists()]
    signature=protocol_signature()
    write_json(base/"protocol-lock.json",signature)
    meta=read_json(ROOT/"models/model.json")
    assert [x["id"] for x in meta["training"]]==CONFIG["development"]
    assert not set(CONFIG["held_out"]).intersection(CONFIG["development"])
    assert digest(ROOT/"models/control_mean.nii.gz")==meta["mean_sha256"]
    repeats=[CONFIG["primary_trial"]]+([] if args.primary_only else CONFIG["stability_trials"])
    print("Subjects",subjects,"trials",repeats,flush=True)
    with ProcessPoolExecutor(max_workers=args.jobs) as workers:
        list(workers.map(batch_one,[(s,base,repeats,not args.no_scan) for s in subjects]))
    print("Batch finished",len(subjects),flush=True)


if __name__=="__main__":
    main()

