"""Compare C2 candidates only on validation. Save reviewed failures and freeze selection."""
import argparse,collections
import numpy as np
from . import HERE,ROOT,ART,WORK,OUT
from .cohort import participants,scout
from .collect import sha,read
from .predict import predict,fingerprint
from geometry import read_json,write_json,Stack,compare,array,points,require_rigid
from simulate import perturbation

PLAN=Stack.from_plan(read_json(ROOT/"plans/whole-acpc.json"))
V=("C","T","R","X")
D=WORK/"validation"
def generate(workers):
    assert not (HERE/"frozen.json").exists()
    batch=[]
    for r in participants(split="valid"):
        for t in (0,1):
            f=scout(r,t)
            batch.append((f,D/r["id"]/(str(t)+".json"),V))
    manifest=predict(batch,workers)
    write_json(D/"committed.json",manifest)
def displacement(a,b):
    vals=compare(PLAN.transform(a),PLAN.transform(b))
    return dict(angle_deg=vals["angle_deg"],normal_offset_mm=vals["normal_offset_mm"],center_mm=vals["center_mm"])
def loss(error):
    return min(12.,error["angle_deg"]/5.+error["normal_offset_mm"]/3.+error["center_mm"]/10.)
def score():
    if (HERE/"frozen.json").exists():raise RuntimeError("Already frozen")
    cohort=participants(split="valid")
    assert len(cohort)==26 and {r["id"] for r in cohort}==set(read(HERE/"cohort.json")["splits"]["valid"])
    data=read_json(D/"committed.json")
    assert len(data)==52 and all(sha(WORK/key)==sig for key,sig in data.items())
    rows=[]
    for r in cohort:
        name=r['id']
        truth=read_json(WORK/"alignment/valid"/(name+".json"))
        assert truth["split"]=="valid" and truth["diagnostics"]["kind"]=="full3D_MI_mni"
        reference=require_rigid(truth["native_from_atlas"])
        packet=[read_json(D/name/(str(j)+".json")) for j in (0,1)]
        assert all(z['signature']==fingerprint() for z in packet)
        for v in V:
            t=[z["models"][v] for z in packet]
            row=dict(id=name,site=r['site'],candidate=v,cost=12.,ref_qc=truth["flags"])
            if any("error" in z for z in t):
                row["error"]=" | ".join(z["error"] for z in t if "error" in z)
            else:
                a,b=[np.linalg.inv(perturbation(name,j))@require_rigid(z["scanner_from_atlas"]) for j,z in enumerate(t)]
                acc=displacement(b,reference)
                repeat=displacement(b,a)
                row.update(agreement=acc,repeatability=repeat,cost=loss(acc)+.25*loss(repeat),
                       review=t[1]["diagnostics"]["flags"],joint=int(acc["angle_deg"]<=5 and acc["normal_offset_mm"]<=3))
            rows.append(row)
    summary={}
    for v in V:
        bysite={k:float(np.mean([a["cost"] for a in rows if a["site"]==k and a["candidate"]==v])) for k in ("Guys","HH","IOP","UCLA")}
        good=[a for a in rows if a["candidate"]==v and "agreement" in a]
        summary[v]=dict(average=float(np.mean(list(bysite.values()))),per_source=bysite,valid=len(good),passed=sum(r["joint"] for r in good),
            agreement_median={k:np.median([o["agreement"][k] for o in good]) for k in good[0]["agreement"]},
            repeat_median={k:np.median([o["repeatability"][k] for o in good]) for k in good[0]["repeatability"]})
        print(v,summary[v],flush=True)
    best=min(summary[m]["average"] for m in V[1:])
    selected=next(m for m in V[1:] if summary[m]["average"]<=best+.02)
    write_json(OUT/"development.json",rows)
    write_json(ART/"selection.json",dict(n=len(cohort),selected=selected,
        protocol=sha(HERE/"protocol.json"),solver=fingerprint(),validation=sha(D/"committed.json"),
        costs=summary,method="26 participants, equal source weights, 0.02 tolerance, no label-based test tuning"))
    print("Selected",selected)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=2)
    a=p.parse_args()
    generate(a.workers)
    score()
