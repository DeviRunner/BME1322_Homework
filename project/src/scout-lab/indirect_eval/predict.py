"""Blind inference. Workers get an opaque packet ID, hashes, and two fixed plans.

Audit hooks restrict data file reads inside the inference workers. The parent
verifies project hashes but never loads labels or per-subject motion records.
"""
from . import *
from concurrent.futures import ProcessPoolExecutor, as_completed
from abc_eval.engine import solve_arrays
from geometry import points,require_rigid
from scan_agent.scanner import checked_plan, solve_registration, solve_plan
from scan_agent.indirect import prior, PC, parts
import numpy as np
import argparse, sys, time

PRED=WORK/"predictions"
ATLAS=ROOT.parent/"atlas-agent"/"atlas-data.js"
MODE=None
RULES=None


def guard(mode):
    allowed={ROOT/"data/atlas/T1w.nii.gz",ATLAS,PLANS}
    if mode=="B":
        allowed.update(MODELS/k for k in ("cnn/cnn.json","cnn/portable.npz","fit.json"))
    for c in (("MNI",) if mode=="A" else ("T1","T2","PD")):
        allowed.update(MODELS/"pyramid"/(c+str(i)+".npy") for i in range(3))
    def block(event,args):
        if event=="socket.connect":raise PermissionError("No network in blind inference")
        if event!="open" or not isinstance(args[0],(str,bytes)):return
        p=Path(os.fsdecode(args[0])).absolute()
        if p in allowed or (p.parent==PACKETS and p.suffix==".npz"):return
        if p.parent==PRED/mode and p.name.endswith((".json.tmp",".json")):return
        if p.suffix.lower() in (".fcsv",".csv",".nii",".gz",".npy",".npz",".mat",".tsv",".mgz",".h5",".pt"):
            raise PermissionError("Unexpected data file in inference: "+p.name)
        if ROOT.parent in p.parents and (ROOT/".venv") not in p.parents and p.suffix not in (".py",".pyc",".pyd",".dll"):
            raise PermissionError("Unexpected project resource: "+p.name)
    sys.addaudithook(block)
    denied=[ROOT/"data/atlas/forbidden.fcsv",ROOT/"abc_eval/results/manual/reference.json",
            ROOT/"data/ds004470/forbidden.nii.gz",ROSTER,ROOT/"models/control_mean.nii.gz"]
    if mode=="A":denied.append(MODELS/"cnn/portable.npz")
    for f in denied:
        try:sys.audit("open",str(f),"rb",0)
        except PermissionError:continue
        raise RuntimeError("Audit hook did not reject protected read")
    global MODE,RULES
    MODE=mode
    RULES={k:v["plan"] for k,v in load(PLANS).items()}
    for p in RULES.values():checked_plan(p)


def process(packet_id,digest,lock):
    path=PACKETS/(packet_id+".npz")
    dst=PRED/MODE/(packet_id+".json")
    assert digest==sha(path)
    if dst.exists():
        x=load(dst)
        assert (x["input"],x["freeze"],x["mode"])==(digest,lock,MODE)
        return
    with np.load(path,allow_pickle=False) as obj:
        assert set(obj.files)=={"images","pixel_to_scanner"}
        scouts={k:obj[k] for k in obj.files}
    if MODE=="B":
        M,review=solve_registration(scouts)
    else:
        a=solve_arrays(scouts["images"],scouts["pixel_to_scanner"],"A",criterion="NMI")
        M,review=require_rigid(a["scanner_from_atlas"]),bool(a["diagnostics"]["review"])
    out={}
    for key,p in RULES.items():
        details={}
        stack,search=solve_plan(M,p,scouts,details)
        ev=details["indirect"]
        np.testing.assert_allclose(stack.center,ev["estimatedPointRAS"],atol=1.e-6)
        np.testing.assert_allclose(points(M,prior(key)),ev["priorPointRAS"],atol=1.e-6)
        assert stack.count==19 and stack.preview==10
        anchor=PC if key=="pineal" else parts("brainstem")[0].mean(0)
        out[key]=dict(estimate=stack.center,prior=ev["priorPointRAS"],anchor=points(M,anchor),
                      search=search,evidence=ev,axes=np.stack([stack.u,stack.v,stack.n]),
                      fov=stack.fov,thickness=stack.thickness,count=stack.count,preview=stack.preview)
    save(dst,dict(input=digest,freeze=lock,mode=MODE,pose=M,review=review,targets=out),True)


def run(workers):
    if not __debug__:raise RuntimeError("Checks must be enabled")
    if SEALED.exists():
        check_seal()
        return
    inputs=check_packets()["scouts"]
    lock=sha(LOCK)
    start=time.monotonic()
    files=[]
    for mode in ("B","A"):
        (PRED/mode).mkdir(exist_ok=True,parents=True)
        with ProcessPoolExecutor(workers,initializer=guard,initargs=(mode,)) as pool:
            pending=[pool.submit(process,Path(p).stem,h,lock) for p,h in inputs.items()]
            for i,fut in enumerate(as_completed(pending),1):
                fut.result()
                if i%15==0 or i==1:print(mode,i,"of",len(inputs),round(time.monotonic()-start,1),"s",flush=True)
        for p,h in inputs.items():
            path=PRED/mode/(Path(p).stem+".json")
            a=load(path)
            assert a["input"]==h and a["mode"]==mode and a["freeze"]==lock
            require_rigid(a["pose"])
            assert set(a["targets"])==set(TARGETS)
            for y in a["targets"].values():
                assert y["evidence"]["hasTargetMask"] is False
                assert np.isfinite(np.array([y["estimate"],y["prior"],y["anchor"]])).all()
            files.append(path)
    check_packets()
    assert len(files)==360 and len(set(files))==360
    save(SEALED,dict(utc=utc(),freeze=lock,input=sha(INPUT),files=sign(files),
         note="180 new input packets. Separate process pools for B and fixed MNI A. "
              "Both targets and all positional controls, including fallbacks, were frozen before scoring."),True)
    print("Sealed",len(files),"prediction files",sha(SEALED),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=5)
    run(parser.parse_args().workers)
