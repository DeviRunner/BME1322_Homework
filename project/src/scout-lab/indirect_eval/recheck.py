"""Independent audit from the original RAS/LPS annotation files and locked predictions.

Run as a plain script. Deliberately no import from any project module.
"""
import csv
import hashlib
import json
from pathlib import Path
from collections import defaultdict
import numpy as np
from scipy.stats import t as student_t

BASE=Path(__file__).resolve().parent
LAB=BASE.parent
RES=BASE/"results"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def table(name):
    with (RES/name).open("r",encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def same(x,y):
    np.testing.assert_allclose(np.asarray(x,float),np.asarray(y,float),atol=1.e-7,rtol=1.e-7)


def point(f,key):
    lines=f.read_text(encoding="utf-8-sig").splitlines()
    system=next(s for s in lines if "CoordinateSystem" in s).partition("=")[-1].strip().upper()
    assert system in {"LPS","RAS","1","0"}
    header=next(s for s in lines if "columns" in s).partition("=")[-1].strip().split(",")
    rows=list(csv.DictReader([s for s in lines if s and s[0]!="#"],fieldnames=header))
    assert len(rows)==32 and len({s["label"] for s in rows})==32
    row=next(r for r in rows if int(r["label"])==key)
    orient=np.array([-1,-1,1]) if system in ("LPS","1") else np.ones(3)
    return np.array([float(row[a]) for a in "xyz"])*orient


def transform(m,q):
    return (np.array(m)@np.r_[q,1.])[:3]


def run():
    if not __debug__:raise RuntimeError("Do not run with -O.")
    lock=read(BASE/"frozen.json")
    inputs=read(BASE/"inputs.json")
    amend=read(BASE/"amendment.json")
    seal=read(RES/"sealed.json")
    score=read(RES/"scored.json")
    supplement=read(RES/"supplement.json")
    assert lock["utc"]<inputs["utc"]<amend["utc"]<seal["utc"]<score["utc"]
    assert inputs["freeze"]==amend["freeze"]==seal["freeze"]==sha(BASE/"frozen.json")
    assert supplement["amendment"]==sha(BASE/"amendment.json")
    assert inputs["scouts"] and seal["input"]==amend["input"]==sha(BASE/"inputs.json")
    assert score["seal"]==sha(RES/"sealed.json")
    assert len(seal["files"])==360 and len(inputs["scouts"])==180
    assert len(amend["preserved"])==356 and len(amend["failures"])==4
    assert seal["files"]=={**amend["preserved"],**supplement["supplemental"]}
    for files in (lock["files"],inputs["scouts"],seal["files"],score["files"]):
        for name,h in files.items():assert sha(LAB/name)==h,name
    for name,h in lock["shared_atlas"].items():assert sha(LAB.parent/"atlas-agent"/name)==h
    ref=read(RES/"reference.json")
    assert ref["seal"]==score["seal"] and ref["atlas_label_hash"]==sha(LAB/"data/atlas/afids.fcsv")
    roster={v["id"]:v for v in read(LAB/"abc_eval/manifests/manual_subjects.json")}
    ids=set(roster);files={r["sha"] for r in roster.values()}
    assert len(roster)==len(files)==60
    for filename in ["images.json","field_images.json","plan_subjects.json"]:
        other=read(LAB/"abc_eval/manifests"/filename)
        if isinstance(other,dict):other=other["rows"]
        for x in other:
            assert x["id"] not in ids and x.get("image",x)["sha"] not in files
    labelids={"pineal":14,"pmj":4}
    for r in roster.values():
        assert r["label_sha"]==sha(LAB/r["reference"])
        r["manual"]={k:point(LAB/r["reference"],i) for k,i in labelids.items()}
    test=table("trials.csv")
    raw={(r["packet"],r["target"],r["method"]):r for r in test}
    assert len(test)==len(raw)==1800
    people=defaultdict(list)
    for uid,meta in ref["observations"].items():
        rec=roster[meta["id"]]
        assert meta["cohort"]==rec["cohort"]
        motion=np.array(meta["motion"])
        same(motion[:3,:3]@motion[:3,:3].T,np.eye(3))
        assert np.max(abs(motion[:3,3]))<10
        angle=np.degrees(np.arccos((np.trace(motion[:3,:3])-1)/2))
        assert (meta["trial"]-1)*10/3<=angle<meta["trial"]*10/3
        path=BASE/"work/scouts"/(uid+".npz")
        with np.load(path,allow_pickle=False) as inp:
            assert set(inp.files)=={"pixel_to_scanner","images"} and inp["images"].shape==(3,161,161)
            same(inp["pixel_to_scanner"]@np.array([80.,80.,0.,1.]),np.tile([0.,0.,0.,1.],(3,1)))
        branches={reg:read(BASE/"work/predictions"/reg/(uid+".json")) for reg in "AB"}
        assert all(b["input"]==sha(path) and b["freeze"]==seal["freeze"] for b in branches.values())
        for k,index in labelids.items():
            true=transform(motion,rec["manual"][k])
            same(meta["manual_native"][k],rec["manual"][k])
            atlas=point(LAB/"data/atlas/afids.fcsv",index)
            for m in ("anchor","prior","agent","rigid","labelled"):
                row=raw[(uid,k,m)]
                assert row["id"]==meta["id"] and int(row["trial"])==meta["trial"]
                same(angle,row["rotation_deg"])
                b=branches["A" if m=="rigid" else "B"]
                output=b["targets"][k]
                assert not output["evidence"]["hasTargetMask"]
                if m=="labelled":q=transform(b["pose"],atlas)
                else:q=np.array(output[{"agent":"estimate","rigid":"estimate"}.get(m,m)])
                same(true,[row["truth_"+a] for a in "RAS"])
                same(q,[row["prediction_"+a] for a in "RAS"])
                R=np.array(b["pose"])[:3,:3]
                local=np.linalg.solve(R,true-q)
                same(np.array(output["axes"])@R,[[0,-1,0],[0,0,1],[1,0,0]])
                assert output["count"]==19 and output["preview"]==10 and output["thickness"]==1
                fov=np.array([72,68 if k=="pineal" else 72])
                same(output["fov"],fov)
                inside=np.all(np.abs(local[1:])<=fov/2)
                offset=abs(local[0])
                tre=np.linalg.norm(true-q)
                v=[tre,int(tre<=3),int(tre<=5),offset,*[int(inside and offset<=w) for w in (.5,2.5,9.5)]]
                keys=["tre","within3","within5","offset","slice1","slice5","stack"]
                same(v,[row[a] for a in keys])
                native=np.linalg.solve(motion,np.r_[q,1.])[:3]
                people[k,rec["cohort"],m,meta["id"]].append((v,native))
    assert len(people)==600
    stats=read(RES/"summary.json")
    rng=np.random.default_rng(13321404)
    tests=[]
    for k in labelids:
        for g,n in [("SNSX",20),("LHSCPD",40)]:
            by_method={}
            idx=rng.integers(n,size=(10000,n))
            s=stats[k][g]
            for m in ("anchor","prior","agent","rigid","labelled"):
                obs=[people[k,g,m,i] for i in sorted(roster) if roster[i]["cohort"]==g]
                assert len(obs)==n and all(len(r)==3 for r in obs)
                per=[]
                for observations in obs:
                    values,coords=map(np.array,zip(*observations))
                    repeat=np.sqrt(np.var(coords,axis=0).sum())
                    per.append([*values.mean(0),repeat])
                x=np.array(per)
                by_method[m]=x[:,0]
                for j,field in enumerate(keys+["repeat"]):
                    z=x[:,j]
                    a=s["methods"][m][field]
                    same([a["mean"],a["median"],a["p95"]],[z.mean(),np.median(z),np.percentile(z,95)])
                    same(a["ci"],np.percentile(z[idx].mean(1),[2.5,97.5]))
            for m,base in by_method.items():
                if m=="agent":continue
                delta=by_method["agent"]-base
                d=s["differences"][m]
                same(d["ci"],np.percentile(delta[idx].mean(1),[2.5,97.5]))
                same(d["mean"],delta.mean())
                if k=="pineal" and m in ("anchor","prior"):
                    t=delta.mean()*np.sqrt(n)/delta.std(ddof=1)
                    p=2*student_t.sf(abs(t),df=n-1)
                    same([t,p],[d["t"],d["p"]])
                    tests.append((p,d["p_holm"]))
            print(g,k,round(by_method["agent"].mean(),4),"mm",flush=True)
    assert len(tests)==4
    adj=0.
    for i,(p,holm) in enumerate(sorted(tests)):
        adj=min(1,max(adj,p*(4-i)))
        same(holm,adj)
    print("PASS. Source hashes, 180 packets, 360 predictions, 1800 rows, 600 person means, bootstrap CIs and 4 corrected tests.")


if __name__=="__main__":run()
