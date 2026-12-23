"""Run an immutable variant against a file of 3 observed slices. No score code imports."""
from time import perf_counter
from concurrent.futures import ProcessPoolExecutor,as_completed
from functools import lru_cache
import numpy as np
from . import HERE,ROOT,WORK,ART
from . import engine
from .collect import sha,read
from geometry import write_json,read_json,require_rigid
from infer import solve as original
import estimator

def fingerprint():
    return {str(p.relative_to(ROOT).as_posix()):sha(p) for p in [HERE/"predict.py",HERE/"engine.py",ROOT/"infer.py",ROOT/"estimator.py",ROOT/"geometry.py",ART/"training.json"]}

def infer_one(info):
    packet,store,models,expected=info
    if fingerprint()!=expected:raise RuntimeError("Inference has been changed")
    sig=sha(packet)
    if store.is_file():
        q=read_json(store)
        if q["signature"]!=expected or sig!=q["input_sha"] or set(q["models"])!=set(models):raise RuntimeError("Stale result "+str(store))
        return 0
    out={"input_sha":sig,"signature":expected,"models":{}}
    # The input passed to every solver is the packet alone.
    for v in sorted(models,reverse=True):
        if v in out["models"]:continue
        try:
            if v in ("A","C"):
                r=original(packet,"mni" if v=="A" else "calibrated")
            elif v=="X" and "R" in models:
                r,parent=engine.solve(packet,v,with_parent=True)
                out["models"]["R"]=parent
            else:
                r=engine.solve(packet,v)
            require_rigid(r["scanner_from_atlas"])
            np.testing.assert_allclose(r["scanner_from_atlas"]@r["atlas_from_scanner"],np.eye(4),atol=2e-6)
        except ValueError as e:
            r={"error":str(e)}
        out["models"][v]=r
    assert set(out["models"])==set(models)
    temp=store.with_suffix(".pending")
    write_json(temp,out)
    temp.replace(store)
    return 1
def predict(items,workers=2):
    fp=fingerprint()
    if len(set(t[1] for t in items))!=len(items):raise ValueError("Repeated output")
    assert all(p.is_file() for p,_,_ in items)
    started=perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs={pool.submit(infer_one,(*v,fp)):v[1] for v in items}
        count=0
        for n,f in enumerate(as_completed(jobs),1):
            count+=f.result()
            if n%5==0 or n==len(items):
                print(f"{n}/{len(items)} packets done, {count} new, {perf_counter()-started:.1f}s",flush=True)
    assert fp==fingerprint()
    return {str(f.relative_to(WORK).as_posix()):sha(f) for _,f,_ in items}
