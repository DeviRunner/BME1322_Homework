"""Post-score attribution, strictly outside the Agent and the frozen primary comparisons.

Derive a pose proxy using published manual points EXCEPT both outcome points.
Separately identify every A non-return. No threshold, choice or pose feeds back.
"""
from . import *
from .score import csv_file
from references import landmarks,frame
from geometry import array,homogeneous,points,require_rigid,relative_rotation
from scan_agent.indirect import prior,AC,PC
import numpy as np
import csv


def manual_pose(x):
    pairs=np.array([6,8,12,15,17,21,23,25,27,29,31])-1
    single=np.array([1,2,3,5,10,11,19,20])-1
    assert set(np.r_[single,pairs,pairs+1])==set(range(32))-{3,13}
    mid=np.vstack([x[single],(x[pairs]+x[pairs+1])/2])
    _,_,v=np.linalg.svd(mid-mid.mean(0),full_matrices=False)
    lr=v[-1]
    if lr@(x[pairs]-x[pairs+1]).mean(0)<0:lr=-lr
    R=frame(x[0],x[1],lr)@frame(AC,PC,array([1,0,0])).T
    return require_rigid(homogeneous(R,x[:2].mean(0)-R@((AC+PC)/2)))


def read_csv(filename):
    with (OUT/filename).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))


def diagnose():
    check_seal()
    verify_files(load(OUT/"scored.json")["files"])
    ground=load(OUT/"reference.json")["observations"]
    failures=load(HERE/"amendment.json")["failures"]
    rows=read_csv("trials.csv")
    roster={r["id"]:r for r in load(ROSTER)}
    refs={}
    for k,r in roster.items():
        assert sha(ROOT/r["reference"])==r["label_sha"]
        raw=landmarks(ROOT/r["reference"])
        raw[[3,13]]=np.nan
        refs[k]=(manual_pose(raw),raw[:2].copy())
    metrics=[]
    for row in rows:
        if row["method"]!="agent":continue
        uid=row["packet"]
        k=row["target"]
        ref=ground[uid]
        proxy,actual=refs[row["id"]]
        template=prior(k)
        T=np.array(ref["motion"])
        truth=np.array(ref["manual_native"][k])
        pred=load(WORK/"predictions/B"/(uid+".json"))
        region=pred["targets"][k]
        native=np.linalg.inv(T)@require_rigid(pred["pose"])
        prior30=points(proxy,template)
        moved=points(native,template)
        final=points(np.linalg.inv(T),region["estimate"])
        shift=final-moved
        pose=moved-prior30
        rule=prior30-truth
        err=final-truth
        np.testing.assert_allclose(err,pose+rule+shift,atol=1.e-7)
        assert abs(np.linalg.norm(err)-float(row["tre"]))<1.e-6
        metrics.append(dict(cohort=ref["cohort"],id=ref["id"],trial=ref["trial"],packet=uid,target=k,
            pose_gap_mm=np.linalg.norm(pose),proxy_rule_mm=np.linalg.norm(rule),local_shift_mm=np.linalg.norm(shift),
            acpc_mm=np.linalg.norm(points(native,array([AC,PC]))-actual,axis=1).mean(),
            angle_deg=relative_rotation(proxy,native),tre=np.linalg.norm(err),
            signed_right=err[0],signed_anterior=err[1],signed_superior=err[2],a_failed=int(uid in failures)))
    csv_file(OUT/"diagnostic.csv",metrics)
    out={}
    for k in TARGETS:
        out[k]={}
        for g in GROUPS:
            subset=[x for x in metrics if x["target"]==k and x["cohort"]==g]
            good=[x for x in rows if x["target"]==k and x["cohort"]==g and x["method"]=="rigid" and x["packet"] not in failures]
            failed={x["id"] for x in subset if x["a_failed"]}
            complete=[x for x in good if x["id"] not in failed]
            means={m:np.mean([x[m] for x in subset]) for m in ("tre","proxy_rule_mm","pose_gap_mm","local_shift_mm","acpc_mm","angle_deg")}
            means["corr_tre_pose_descriptive"]=np.corrcoef([x["tre"] for x in subset],[x["pose_gap_mm"] for x in subset])[0,1]
            means.update(strict_A_success=len(good),strict_A_complete_n=len(complete)//3,
                         strict_A_mean_complete=np.mean([float(x["tre"]) for x in complete]),
                         strict_A_mean_poses=np.mean([float(x["tre"]) for x in good]),
                         strict_A_5mm_including_failures=sum(int(x["within5"]) for x in good)/len(subset),
                         agent_mean_complete=np.mean([float(x["tre"]) for x in subset if x["id"] not in failed]))
            out[k][g]=means
            print(k,g,{m:round(float(v),3) for m,v in means.items()})
    save(OUT/"diagnostic.json",out,True)


if __name__=="__main__":diagnose()
