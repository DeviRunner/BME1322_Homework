"""Sanity-checked data partitions. Separate from the estimator and any downstream task."""
import argparse,collections,os
from pathlib import Path
import numpy as np
import nibabel as nib
from . import HERE,ROOT,DATA,WORK
from .collect import read,dump,sha,location,SITES
from geometry import read_json,points,ATLAS
from simulate import Scanner,native_file,seed_for,perturbation
from train_control import DEV

GROUPS=("SNSX","Guys","HH","IOP","UCLA")
def participants(sources=("ucla","ixi"),split=None):
    records=[]
    if "snsx" in sources:
        records.extend(dict(id=id,site="SNSX",split="train") for id in DEV)
    for s in sources:
        if s=="snsx":continue
        assert s in ("ucla","ixi")
        records+=read(HERE/("selection_"+s+".json"))
    assert len(records)==len(set(t["id"] for t in records))
    if split is not None:records=[t for t in records if t["split"]==split]
    return records

def path(row):
    if row['site']=="SNSX":
        assert row["id"] in DEV
        return native_file(row['id'])
    return location(row)

def load(row):
    f=path(row)
    if row["site"]!="SNSX" and sha(f)!=read(f.with_suffix(".sha.json"))['sha']:
        raise ValueError(f"Incorrect input {row['id']}")
    obj=nib.load(f)
    pix=np.linalg.norm(obj.affine[:3,:3],axis=0)
    assert len(obj.shape)==3 and np.all((pix>.42)&(pix<2.2))
    if obj.header.get_xyzt_units()[0]!="mm":raise ValueError("Verify spatial units: "+row['id'])
    data=np.asanyarray(obj.dataobj,dtype=np.float32)
    if not np.isfinite(data).all() or data.max()<=0:raise ValueError("Invalid T1")
    return data,obj.affine

def scout(row,pose=1):
    f=WORK/"scouts"/row["id"]/f"pose-{pose}.npz"
    if not f.exists():
        v,F=load(row)
        s=Scanner(v,perturbation(row['id'],pose)@F)
        packet=s.scout(seed_for(row['id'],pose))
        f.parent.mkdir(parents=True,exist_ok=True)
        np.savez_compressed(f,**packet)
    return f

def audit():
    rows=participants(("snsx","ixi","ucla"))
    ids={k:{r["id"] for r in rows if r["split"]==k} for k in ("train","valid","test")}
    assert (len(ids["train"]),len(ids["valid"]),len(ids["test"]))==(108,26,26)
    assert all(not (ids[a]&ids[b]) for a in ids for b in ids if a!=b)
    old=read(ROOT/"external/results/split-audit.json")
    protected={old["sha256_by_subject"][x] for x in old["test"]}
    protected|={read(f)["geometry"]["sha256"] for f in (ROOT/"external/results/predictions/external").glob("sub-*.json")}
    protected|=set(read(ROOT/"targeting/extension_predict_sources.json").values())
    protected|={v for k,v in read(ROOT/"targeting/public_inputs.json")["sha256"].items() if k.endswith(".mnc")}
    assert len(protected)==85
    logs=[]
    for r in rows:
        f=path(r); im=nib.load(f)
        assert im.header.get_xyzt_units()[0]=="mm" and len(im.shape)==3
        assert im.header["qform_code"] or im.header["sform_code"]
        sig=sha(f)
        if r["site"]=="SNSX":assert sig==old["sha256_by_subject"][r["id"]]
        else:assert sig==read(f.with_suffix(".sha.json"))["sha"]
        assert sig not in protected
        logs.append(dict(id=r['id'],site=r["site"],split=r["split"],sha=sig,
                     shape=list(im.shape),spacing=np.linalg.norm(im.affine[:3,:3],axis=0).round(5).tolist(),
                     origin_vox=np.linalg.inv(im.affine)[:3,3].round(3).tolist(),
                     axes="".join(nib.aff2axcodes(im.affine))))
    assert len(logs)==len({l["sha"] for l in logs})
    group_stats=[]
    for t in ("train","valid","test"):
        for k in GROUPS:
            a=[r for r in rows if r["split"]==t and r["site"]==k]
            if not a:continue
            d={"split":t,"site":k,"n":len(a)}
            if k!="SNSX":
                d.update(min_age=min(r["age"] for r in a),max_age=max(r["age"] for r in a),
                    sex=dict(collections.Counter(r["sex"] for r in a)),groups=dict(collections.Counter(r["group"] for r in a)),
                    scanners=dict(collections.Counter(r["device"] for r in a)))
            group_stats.append(d)
    result=dict(records=logs,counts=group_stats,splits={k:sorted(v) for k,v in ids.items()},
               protected=len(protected),sha256_overlap=0,metadata={k:sha(DATA/k) for k in ("participants.tsv","IXI.xls","dataset_description.json")})
    out=HERE/"cohort.json"
    if out.exists() and read(out)!=result:raise RuntimeError("Previously fixed input cohort differs")
    if not out.exists():dump(out,result)
    print("Study group sizes",[(v["site"],v["n"],v.get('min_age'),v.get('max_age')) for v in group_stats])
    print("Protected",len(protected),"subjects, 0 shared file hashes")
    return result
if __name__=="__main__":audit()
