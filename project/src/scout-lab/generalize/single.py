"""One post-hoc data ablation, never a model selection procedure.

Keep C2-R parameters, geometry, optimizer, training recipe and score unchanged.
Only estimate the two maps (appearance and variability) from SNSX training alone.
The worker override is process-local. No production code or artifact is changed.
"""
from concurrent.futures import ProcessPoolExecutor,as_completed
from functools import lru_cache
from time import perf_counter
import argparse
import numpy as np,nibabel as nib
from scipy import ndimage as ndi
from geometry import ATLAS,require_rigid,write_json
from train_control import DEV
from . import ROOT,WORK,HERE,ART,OUT,engine
from .collect import read,sha,dump
from .study import packets,verify,LOCK,DONE
from .fit import trimmed
D=WORK/"supplement_SNSX"
MAP=D/"support.npy"
CONFIG=D/"spec.json"
SEALED=D/"sealed.json"
def fit_single():
    verify()
    assert read(LOCK)["selected"]=="R"
    D.mkdir(exist_ok=True,parents=True)
    atlas=nib.load(ATLAS/"brain.nii.gz")
    source=ART/"SNSX.nii.gz"
    if not MAP.exists():
        rows=[dict(site="SNSX",id=i,split="train") for i in DEV]
        mean,var,good,k=trimmed(rows,"SNSX",atlas.shape)
        assert len(good)==12 and k==1
        np.testing.assert_array_equal(mean,np.asarray(nib.load(source).dataobj))
        scatter=np.sqrt(ndi.gaussian_filter(var,2.0))
        tissue=ndi.gaussian_filter(np.asarray(atlas.dataobj,dtype=np.float32),3.)
        confidence=(.17+.83*tissue)*(.35+.65/(1.+(scatter/.155)**2))
        np.save(MAP,confidence.astype(np.float32),allow_pickle=False)
    plan=dict(description="After primary comparison. No tuning or replacement. R12 compared with C2-R.",
              analysis="Same manual thresholds for LHSCPD and SNSX, same 3D agreement and pose repeatability on 26, same bilateral centroid distance on Chu.",
              legacy_lock=sha(LOCK),primary_commit=sha(DONE),estimator=sha(HERE/"engine.py"),
              fit=sha(__file__),control_ids=list(DEV),appearance=sha(source),support=sha(MAP),
              mix=.75,include=["LHSCPD","SNSX","UCLA","Guys","HH","IOP","Chu"])
    if not CONFIG.exists():dump(CONFIG,plan)
    assert read(CONFIG)==plan
@lru_cache(1)
def single_source():
    conf=read(CONFIG)
    p=ART/"SNSX.nii.gz"
    assert sha(p)==conf["appearance"] and sha(MAP)==conf["support"]
    a,origin=engine.old.atlas_images()
    template=np.ascontiguousarray(nib.load(p).dataobj,dtype=np.float32)
    pooled=.75*template+.25*a
    # Same weighting envelope and formulas as the locked engine.shared.
    xyz=np.ogrid[:182,:218,:182]
    w=np.exp(-.5*sum(((q+origin[i]-[0.,-16.,-2.][i])/[35.,48.,30.][i])**2 for i,q in enumerate(xyz))).astype(np.float32)
    w+=.035
    trust=np.load(MAP,allow_pickle=False)
    soft=w*(.25+.75*trust)+.006
    return pooled,w,soft,origin,template
def initialize():
    # Only ever invoked by the spawned, disposable control-prediction workers.
    engine.shared=single_source
    engine.common_level.cache_clear()
def target(k,j):return D/"predictions"/k/(str(j)+".json")
def run_one(k,j,path,sign):
    assert engine.shared is single_source
    out=target(k,j)
    checksum=sha(path)
    if out.exists():
        prev=read(out)
        assert prev["input_sha"]==checksum and prev["control"]==sign
        return
    try:
        q=engine.solve(path,"R")
        require_rigid(q["scanner_from_atlas"])
        q["diagnostics"]["model"]="R12-exploratory"
    except ValueError as e:q={"error":str(e)}
    write_json(out,dict(input_sha=checksum,control=sign,result=q))
def jobs():
    return [(k,j,p) for s,k,j,p in packets() if s!="CoBrA"]
def check():
    assert SEALED.exists() and CONFIG.exists()
    plan=read(CONFIG)
    assert plan["estimator"]==sha(HERE/"engine.py") and plan["fit"]==sha(__file__)
    assert plan["support"]==sha(MAP) and plan["appearance"]==sha(ART/"SNSX.nii.gz")
    manifest=read(SEALED)
    assert len(manifest)==156
    for k,j,path in jobs():
        p=target(k,j)
        row=read(p)
        assert manifest[k+"_"+str(j)]==sha(p) and row["control"]==sha(CONFIG)
        assert row["input_sha"]==sha(path)
def main(n):
    fit_single()
    queue=jobs()
    assert len(queue)==156
    before=sha(CONFIG)
    if not SEALED.exists():
        start=perf_counter()
        with ProcessPoolExecutor(max_workers=n,initializer=initialize) as pool:
            tasks=[pool.submit(run_one,*q,before) for q in queue]
            for i,f in enumerate(as_completed(tasks),1):
                f.result()
                if i%15==0:print(i,"/156",round(perf_counter()-start,1),"s",flush=True)
        assert before==sha(CONFIG)
        dump(SEALED,{k+"_"+str(j):sha(target(k,j)) for k,j,_ in queue})
    check()
    print("Supplementary predictions sealed",sha(SEALED))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=2)
    main(p.parse_args().workers)
