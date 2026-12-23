"""Exploratory matched simulation. Input origin is an acquisition condition.

Each subject gets exactly the previous random transforms and scanner noise.
Only the virtual acquisition origin changes, using grid geometry alone.
Native volumes stay inside the simulator. No physical file is modified.
"""
from . import *
from .replay import plan_point,verify_sources
from concurrent.futures import ProcessPoolExecutor,as_completed
from unittest.mock import patch
from geometry import points,homogeneous,require_rigid
from indirect_eval import packet_name,seed_key
from abc_eval.motion import observe
from abc_eval import portable
from abc_eval.engine import solve_arrays
import nibabel as nib
import numpy as np
import time,sys


def estimate(obs):
    assert set(obs)=={"images","pixel_to_scanner"}
    args=(obs["images"],obs["pixel_to_scanner"],"B")
    result=solve_arrays(*args,prior_weight=1.)
    d=result["diagnostics"]
    seed,c,prob=d["initial_cnn"],d["contrast_route"],d["probability"]
    M=require_rigid(result["scanner_from_atlas"])
    fixed=M
    if c!="T1":
        with patch.object(portable,"infer",return_value=(seed,"T1",prob)):
            alt=solve_arrays(*args,prior_weight=1.)
        np.testing.assert_array_equal(alt["diagnostics"]["initial_cnn"],seed)
        assert alt["diagnostics"]["contrast_route"]=="T1"
        fixed=require_rigid(alt["scanner_from_atlas"])
    return dict(cnn=seed,route=c,prob=prob,B=M,fixed=fixed)


def run_subject(r,orig):
    path=ROOT/r["source"]
    assert sha(path)==r["sha"]
    nii=nib.load(path)
    np.testing.assert_allclose(nii.affine,r["affine"])
    assert list(nii.shape)==r["shape"] and nii.header.get_xyzt_units()[0]=="mm"
    v=np.asanyarray(nii.dataobj,dtype=np.float32)
    center=(np.array(nii.shape)-1)/2
    H=homogeneous(translation=-points(nii.affine,center))
    F=H@nii.affine
    np.testing.assert_allclose(points(F,center),0.,atol=1.e-9)
    plans={k:m["plan"] for k,m in load(PLANS).items()}
    out={}
    for t in (1,2,3):
        uid=packet_name(r,t)
        ref=orig[uid]
        native=observe(v,nii.affine,"reg",seed_key(r),t)
        with np.load(IWORK/"scouts"/(uid+".npz"),allow_pickle=False) as f:
            for k in native:np.testing.assert_array_equal(native[k],f[k])
        scan=observe(v,F,"reg",seed_key(r),t)
        np.testing.assert_array_equal(native["pixel_to_scanner"],scan["pixel_to_scanner"])
        grid=estimate(scan)
        aux={}
        for name,source in (("auto","B"),("t1","fixed")):
            aux[name]=plan_point(require_rigid(ref[source]),plans["pmj"],native)
            for target,p in plans.items():
                grid[name if target=="pineal" else name+"_pmj"]=plan_point(grid[source],p,scan)
        frozen=load(IWORK/"predictions/B"/(uid+".json"))
        np.testing.assert_allclose(aux["auto"]["agent"],frozen["targets"]["pmj"]["estimate"],atol=1.e-6)
        out[uid]=dict(grid=grid,H=H,new_pmj=aux)
    return out


def run(workers):
    start=time.perf_counter()
    manifest=verify_sources()
    replay=load(HERE/"replays.json")
    assert replay["configuration"]==dict(manifest,code=sha(HERE/"replay.py"))
    config=dict(manifest,code=sha(Path(__file__)),input=sha(HERE/"replays.json"))
    dst=HERE/"centered.json"
    if dst.exists():
        assert load(dst)["configuration"]==config
        return
    results={}
    with ProcessPoolExecutor(workers) as ex:
        tasks=[ex.submit(run_subject,r,{packet_name(r,t):replay["results"]["new"][packet_name(r,t)]
                                      for t in (1,2,3)}) for r in load(ROSTER)]
        for i,f in enumerate(as_completed(tasks),1):
            results.update(f.result())
            if i%10==0:print(i,"/60", round(time.perf_counter()-start,1),"s",flush=True)
    assert set(results)==set(replay["results"]["new"])
    save(dst,dict(configuration=config,results=results),True)
    print("Saved",sha(dst),flush=True)


if __name__=="__main__":
    run(int(sys.argv[1]) if len(sys.argv)>1 else 6)
