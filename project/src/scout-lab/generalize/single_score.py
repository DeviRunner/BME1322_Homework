"""Matched training-source control. Score all cases only after sealing."""
from itertools import combinations
import numpy as np
from geometry import require_rigid,points,Stack,compare,write_json
from simulate import perturbation
from references import metrics
from . import ROOT,OUT
from .evaluation import PLAN,MANUAL,NEW,auto,human,detail,take,med,summarize,csvout,paired_delta
from .study import verify,packets,TGT
from .single import target,check,CONFIG,SEALED
from .collect import read,sha

def single(k,j):return read(target(k,j))["result"]
def measure(site,k):
    p=single(k,1)
    a=detail(k,site,"R12",p)
    if site!="Chu":a["joint"]=0
    if not a["valid"]:return a
    M=require_rigid(p["scanner_from_atlas"])
    if site=="Chu":
        from targeting.extension_score import reference
        from targeting.regions import groups
        plan=read(TGT/"results/template_plans.json")["hippocampus"]
        _,frames,centroids,_=reference(k,read(TGT/"extension_score_sources.json"))
        expected=np.vstack([points(M,w.mean(0)) for w in groups(plan)])
        actual=points(frames["primary"],centroids)
        a["center_mm"]=np.linalg.norm(actual-expected,axis=1).mean()
        a["target"]="hippocampus"
        return a
    if site in MANUAL:
        coords,ref=human(site,k)
        a.update(metrics(M,coords,ref))
    else:
        ref,flags=auto(site,k)
        plans=[]
        for trial in range(3):
            q=single(k,trial)
            if "error" in q:break
            plans.append(PLAN.transform(np.linalg.inv(perturbation(k,trial))@require_rigid(q["scanner_from_atlas"])))
        if len(plans)==3:
            v=[compare(u,w) for u,w in combinations(plans,2)]
            a.update(repeat_deg=med([z["angle_deg"] for z in v]),repeat_center_mm=med([z["center_mm"] for z in v]),
                     repeat_corner_mm=med([z["corner_rms_mm"] for z in v]))
    a.update(compare(PLAN.transform(M),PLAN.transform(ref)))
    a["joint"]=int(a["angle_deg"]<=5 and a["normal_offset_mm"]<=3)
    return a
def score():
    verify()
    check()
    a=read(OUT/"individual.json")
    R=[measure(s,k) for s,k,j,p in packets() if s!="CoBrA" and j==1]
    assert len(R)==104
    report={"purpose":"Exploratory R12 vs C2-R using identical solver and training recipe, no selection.",
            "lock":sha(CONFIG),"commit":sha(SEALED)}
    for site in MANUAL+("IXI_UCLA","Chu"):
        sites=set(NEW) if site=="IXI_UCLA" else {site}
        treat=[z for z in a["registration"]+a["targets"] if z["site"] in sites and z["model"]=="C2"]
        controls=[dict(z,model="C") for z in R if z["site"] in sites]
        assert {z["id"] for z in treat}=={z["id"] for z in controls}
        entry=summarize(controls+treat,site!="Chu")
        entry["R12"]=entry.pop("C")
        report[site]=entry
        if site=="IXI_UCLA":entry["R12"]["repeat_corner_mm"]=med([z["repeat_corner_mm"] for z in controls if "repeat_corner_mm" in z])
        print(site,[(k,entry[k].get("passed"),entry[k]["center_mm"]["median"]) for k in ("R12","C2")],entry.get("joint",{}).get("exact_p"))
    csvout("single_source.csv",R)
    write_json(OUT/"single_source.json",report)
if __name__=="__main__":score()
