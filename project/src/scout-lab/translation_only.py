"""Post-hoc sensitivity analysis. Reuse each primary translation and noise, omit rotation.

The frozen main run and main evaluation are never overwritten. Data from manual
landmarks are read only after all three estimators have produced all plans.
"""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np

from geometry import (ROOT, Stack, points, require_rigid, compare, array, read_json, write_json,
                      relative_rotation, CONVENTIONS)
from run_experiment import CONFIG,PRIMARY,protocol_signature,validate_data
from simulate import Scanner, perturbation, seed_for, save_scout, native_file
from infer import solve
from fetch_data import digest
from full_model import estimate_3d

BASE=ROOT/"results"/"translation_only"
PROTOCOL="Exploratory after main evaluation. Same participant, translation, acquisition, noise seed and estimator. No extra rotation."


def translation(subject):
    M=perturbation(subject,1)
    M[:3,:3]=np.eye(3)
    return M


def one(subject):
    folder=BASE/subject
    stamp=folder/"complete.json"
    lock={"subject":subject,"note":PROTOCOL,"frozen":protocol_signature(),
          "script":digest(Path(__file__))}
    if stamp.is_file() and read_json(stamp)==lock:
        return
    validate_data(subject)
    motion=translation(subject)
    sim=Scanner.from_file(native_file(subject),motion)
    write_json(folder/"simulator/truth.json",{"subject":subject,"scanner_from_native":motion,
        "native_voxel_to_scanner":sim.voxel_to_scanner,"simulationOnly":True})
    save_scout(folder/"scouts",sim.scout(seed_for(subject,1)))
    plan=Stack.from_plan(read_json(PRIMARY))
    packet=folder/"scouts/scout.npz"
    methods={"A":solve(packet),"C":solve(packet,"calibrated")}
    v,grid=sim.volume(CONFIG["control_input_mm"])
    B,diag=estimate_3d(v,grid)
    del v
    methods["B"]={"coordinates":CONVENTIONS,"scanner_from_atlas":B,"atlas_from_scanner":np.linalg.inv(B),
                   "simulationOnly":True,"diagnostics":diag}
    for key,result in methods.items():
        write_json(folder/key/"registration.json",result)
        sim.export_scan(folder/key,plan.transform(result["scanner_from_atlas"]))
    write_json(stamp,lock)
    print("acquired",subject,flush=True)


def score():
    from evaluate import save_rows,passes,summary,image_ncc
    from references import manual,metrics
    ref=Stack.from_plan(read_json(PRIMARY))
    rows,repeat=[],[]
    for subject in CONFIG["held_out"]:
        folder=BASE/subject
        assert read_json(folder/"complete.json")["frozen"]==protocol_signature()
        M=translation(subject)
        assert np.linalg.norm(M[:3,3])<1 and np.allclose(array(read_json(folder/"simulator/truth.json")["scanner_from_native"]),M)
        actual,frame=manual(subject,M)
        transforms={"manual":frame,"identity":np.eye(4)}
        start={"identity":np.eye(4)}
        for k in ("A","B","C"):
            transforms[k]=require_rigid(read_json(folder/k/"registration.json")["scanner_from_atlas"])
            start[k]=require_rigid(read_json(ROOT/"results/held_out"/subject/"pose-0"/k/"registration.json")["scanner_from_atlas"])
            predicted=ref.transform(transforms[k])
            points_saved=array([s["centerRAS"] for s in read_json(folder/k/"plan.json")["slices"]])
            np.testing.assert_allclose(predicted.centers(),points_saved,atol=1.e-5)
        header={"subject":subject,"shift_mm":float(np.linalg.norm(M[:3,3])),"motion_deg":0.0}
        for left,right in (("A","B"),("C","B"),("A","manual"),("B","manual"),("C","manual"),("identity","manual")):
            a,b=transforms[left],transforms[right]
            row={**header,"comparison":left+"_vs_"+right,**compare(ref.transform(a),ref.transform(b)),
                 "rotation_deg":relative_rotation(a,b)}
            if right=="manual":row.update(metrics(a,actual,frame))
            else:row["image_ncc"]=image_ncc(folder/left/"stack.nii.gz",folder/right/"stack.nii.gz")
            row["joint_pass"]=passes(row)
            rows.append(row)
        for k,base in start.items():
            expected=M@base
            repeat.append({**header,"comparison":k,
                "rotation_deg":relative_rotation(transforms[k],expected),
                **compare(ref.transform(transforms[k]),ref.transform(expected))})
    out=BASE/"evaluation"
    out.mkdir(parents=True,exist_ok=True)
    save_rows(out/"paired.csv",rows)
    save_rows(out/"stability.csv",repeat)
    results={"note":PROTOCOL,"primary":summary(rows),"stability":summary(repeat)}
    write_json(out/"summary.json",results)
    for k,v in results["primary"].items():
        print(k,round(v["angle_deg"]["median"],3),round(v["normal_offset_mm"]["median"],3),v["joint_pass"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--jobs",type=int,default=2)
    args=parser.parse_args()
    if not (ROOT/"results/held_out/evaluation/summary.json").is_file():
        raise ValueError("Run the primary experiment and evaluation first")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(one,CONFIG["held_out"]))
    score()

