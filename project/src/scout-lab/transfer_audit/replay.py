"""Reapply the same planning code to old B poses, then isolate the contrast router.

Known T1w is an exploratory intervention, never a change to the production model.
The paired branch holds the image, the CNN pose and all optimizer options fixed.
Only the atlas contrast string consumed by the refinement step can change.
"""
from . import *
from concurrent.futures import ProcessPoolExecutor,as_completed
from unittest.mock import patch
from abc_eval import portable
from abc_eval.engine import solve_arrays
from scan_agent.scanner import solve_plan,checked_plan
from geometry import require_rigid
import numpy as np
import sys,time

def verify_sources():
    check_seal()
    reg=load(MAN/"reg_frozen.json")
    old=load(MAN/"manual_frozen.json")
    ready=load(MAN/"manual_ready.json")
    assert ready["protocol"]==sha(MAN/"manual_frozen.json")
    assert old["primary"]==sha(MAN/"reg_frozen.json")
    verify_files(ready["files"])
    assert reg["selection"]["B"]==dict(prior_weight=1.)
    study=load(ILOCK)
    common=["abc_eval/engine.py","abc_eval/portable.py","abc_eval/pyramid.py","abc_eval/models/cnn/portable.npz",
            "abc_eval/models/fit.json","abc_eval/models/cnn/cnn.json","abc_eval/models/pyramid/index.json",
            "estimator.py","abc_eval/motion.py","simulate.py"]
    for p in common:
        assert reg["files"][p]==study["files"][p]==sha(ROOT/p)
    levels=load(MODELS/"pyramid/index.json")["files"]
    for path,h in levels.items():
        assert h==study["files"][path]==sha(ROOT/path)
    return {"same_files":common+list(levels),"prior_weight":1.0,"manual_ready":sha(MAN/"manual_ready.json"),
            "indirect_seal":sha(IRESULT/"sealed.json")}

def plan_point(pose,plan,obs):
    details={}
    st,_=solve_plan(pose,plan,obs,details)
    assert np.allclose(st.center,details["indirect"]["estimatedPointRAS"])
    return dict(agent=st.center,status=details["indirect"]["status"])

def evaluate(task):
    run,tag,path,auto,plan,oldroute,oldseed,newpoint=task
    auto=require_rigid(auto)
    with np.load(path,allow_pickle=False) as f:
        assert set(f.files)=={"images","pixel_to_scanner"}
        obs={k:f[k] for k in f.files}
    im=obs["images"];frames=obs["pixel_to_scanner"]
    seed,route,prob=portable.infer(im,frames)
    if oldroute is not None:
        assert oldroute==route
        np.testing.assert_allclose(seed,oldseed,atol=1.e-6)
    actual=plan_point(auto,plan,obs)
    if newpoint is not None:
        np.testing.assert_allclose(newpoint,actual["agent"],atol=1.e-6)
    # Does not use any per-participant manual point or test metric.
    if route=="T1":
        forced=auto
        check=actual
    else:
        with patch.object(portable,"infer",return_value=(seed,"T1",prob)):
            fixed=solve_arrays(im,frames,"B",prior_weight=1.0)
        assert fixed["diagnostics"]["contrast_route"]=="T1"
        np.testing.assert_array_equal(fixed["diagnostics"]["initial_cnn"],seed)
        forced=require_rigid(fixed["scanner_from_atlas"])
        check=plan_point(forced,plan,obs)
    return dict(run=run,tag=tag,route=route,prob=prob,cnn=seed,B=auto,fixed=forced,
                auto=actual,t1=check,packet_sha=sha(path))

def jobs():
    plan=load(PLANS)["pineal"]["plan"]
    checked_plan(plan)
    for r in load(ROSTER):
        name="history_"+r["cohort"]+"_"+r["id"]
        hist=load(WORK/"manual"/(name+".json"))
        assert r["sha"]==hist["sha"]
        for t in (1,2,3):
            from indirect_eval import packet_name
            tag=packet_name(r,t)
            p=load(IWORK/"predictions/B"/(tag+".json"))
            yield ("new",tag,IWORK/"scouts"/(tag+".npz"),p["pose"],plan,None,None,p["targets"]["pineal"]["estimate"])
            y=hist["results"]["B"][t]
            diag=y["diagnostics"]
            assert y["trial"]==t and y["status"]=="ok"
            yield ("old",tag,WORK/"scouts/manual"/name/(str(t)+".npz"),y["scanner_from_atlas"],
                   plan,diag["contrast_route"],diag["initial_cnn"],None)

def run(workers):
    t0=time.perf_counter()
    manifest=verify_sources()
    path=HERE/"replays.json"
    manifest["code"]=sha(Path(__file__))
    if path.exists():
        assert load(path)["configuration"]==manifest
        return
    output={"old":{},"new":{}}
    with ProcessPoolExecutor(workers) as ex:
        pending=[ex.submit(evaluate,task) for task in jobs()]
        for i,item in enumerate(as_completed(pending),1):
            row=item.result()
            output[row["run"]][row["tag"]]=row
            if i%60==0:print("Processed",i,"/360,",round(time.perf_counter()-t0,1),"s",flush=True)
    assert len(output["old"])==len(output["new"])==180 and set(output["old"])==set(output["new"])
    assert len({x["packet_sha"] for m in output.values() for x in m.values()})==360
    save(path,dict(configuration=manifest,results=output),True)
    print("Saved",sha(path),flush=True)

if __name__=="__main__":
    run(int(sys.argv[1]) if len(sys.argv)>1 else 6)
