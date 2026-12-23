"""Scanner geometry positive control only. Never scored as participant performance.

For each known pose render scouts from the solver's own atlas appearance.
No subject voxels are used here. A subject frame only defines the virtual pose.
This checks geometric transport with a perfectly matched appearance, not anatomy.
"""
from audit_core import *
import argparse
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor
from simulate import Scanner,seed_for
from estimator import appearance, estimate
from evaluate import save_rows
from fetch_data import digest

@lru_cache(None)
def source(model):
    A,_,orig=appearance(model)
    return A*4096.,homogeneous(translation=orig)

def test(args):
    subject,run,k=args
    model={"C":"calibrated","A":"mni"}[k]
    key=f"{subject}_{run}_{k}"
    dest=OUT/"work"/"pose-controls"/(key+".json")
    if dest.exists():return read_json(dest)
    T=np.eye(4) if subject=="identity" else Case(subject,run).ref
    image,aff=source(model)
    scanner=Scanner(image,T@aff)
    packet=scanner.scout(seed_for(subject,run,1332))
    assert set(packet.keys())=={"images","pixel_to_scanner"}
    row={"subject_pose":subject,"trial":run,"method":k,"input":"matched_template","valid":False,"joint_pass":False}
    try:
        m,d=estimate(packet["images"],packet["pixel_to_scanner"],model)
        recovered=require_rigid(np.linalg.inv(m))
    except (ValueError,np.linalg.LinAlgError,FloatingPointError) as e:
        row["error"]=str(e)
    else:
        metrics=compare(TEMP.transform(recovered),TEMP.transform(T))
        row.update({"angle_deg":metrics["angle_deg"],"normal_offset_mm":metrics["normal_offset_mm"],
          "center_mm":metrics["center_mm"],"rot3d_deg":relative_rotation(recovered,T),
          "valid":True,"joint_pass":bool(metrics["angle_deg"]<=5 and metrics["normal_offset_mm"]<=3),
          "score":d["score"],"qc":d["review"]})
    write_json(dest,row)
    print(key,row["valid"],round(row.get("angle_deg",-1),3),flush=True)
    return row

if __name__=="__main__":
    lock=read_json(EX/"frozen.json")
    for f,h in lock["source"].items(): assert digest(ROOT/f)==h
    assert digest(ATLAS/"T1w.nii.gz")==lock["atlas"]
    assert digest(ROOT/"models/control_mean.nii.gz")==lock["model"]
    args=argparse.ArgumentParser()
    args.add_argument("--jobs",type=int,default=2)
    a=args.parse_args()
    subjects=read_json(ER/"original.json")["participants"]+read_json(ER/"external.json")["participants"]
    known=[("sub-C032",1),("identity",1),("sub-C032",0),("sub-C032",2),("sub-C034",1),("sub-C018",1),("sub-156",1)]
    cases=known+[(s,1) for s in subjects if (s,1) not in known]
    jobs=[(s,t,k) for s,t in cases for k in ["C","A"]]
    assert len(jobs)==len(set(jobs))==126
    with ProcessPoolExecutor(max_workers=a.jobs) as pool: rr=list(pool.map(test,jobs))
    save_rows(OUT/"template-controls.csv",rr)
    summary={}
    for c in ("original","external"):
        for k in ("A","C"):
            rows=[r for r in rr if r["subject_pose"] in subjects and cohort(r["subject_pose"])==c and r["trial"]==1 and r["method"]==k]
            valid=[r for r in rows if r["valid"]]
            summary[c+"_"+k]={"n":len(rows),"valid":len(valid),"passed":sum(r["joint_pass"] for r in rows),
                **{m:np.median([r[m] for r in valid]) for m in ["angle_deg","normal_offset_mm","center_mm"]}}
    write_json(OUT/"template-controls.json",summary)
    print("complete",len(rr),summary)

