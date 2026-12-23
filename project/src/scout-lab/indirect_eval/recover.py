"""Pre-score amendment. Preserve all 180 B predictions and the original 176 A successes.

The fixed MNI A solver raises 'Visible anatomy too small' if one scout fails
its foreground test. Record these failures explicitly. Only in those cases
use the remaining views for centre initialization in a separate A* sensitivity
arm. No changes to the released registration solver or application.
"""
from . import *
from . import predict
from abc_eval.engine import pre
from geometry import points
from scipy import ndimage as ndi
from unittest.mock import patch
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import estimator

AMEND=HERE/"amendment.json"
RECORD=OUT/"supplement.json"
ORIGINAL=estimator.foreground_center


def available(x,mats):
    edges=[]
    for im,M in zip(x,mats):
        y,u=np.where(ndi.gaussian_filter(im,1.25)>.28)
        if len(y)<.028*im.size:
            edges.append(None)
        else:
            xyz=points(M,np.column_stack([u,y,np.zeros_like(y)]))
            edges.append(np.percentile(xyz,[1,99],axis=0))
    if sum(e is not None for e in edges)!=2:raise ValueError("Two foreground planes required")
    # Keep the original estimates when available. Use sagittal AP extent if
    # axial is missing. All thresholds, costs, rigid optimization and C are fixed.
    u=np.mean([e[:,0].mean() for e in edges[:2] if e is not None])
    v=(edges[0] if edges[0] is not None else edges[2])[:,1].mean()
    w=max(e[1,2] for e in edges[1:] if e is not None)-78.
    return np.array([u,v,w])


def recover_one(task):
    with patch.object(estimator,"foreground_center",available):
        predict.process(*task)


def run(workers=6):
    if not __debug__:raise RuntimeError("Checks must be enabled")
    inputs=check_packets()["scouts"]
    if AMEND.exists():
        doc=load(AMEND)
        assert doc["freeze"]==sha(LOCK) and doc["code"]==sha(Path(__file__)) and doc["input"]==sha(INPUT)
        verify_files(doc["preserved"])
        failures=doc["failures"]
    else:
        assert not SEALED.exists() and not (OUT/"scored.json").exists()
        failures={}
        preserved=[]
        for file,h in inputs.items():
            path=ROOT/file
            uid=path.stem
            b=predict.PRED/"B"/(uid+".json")
            a=predict.PRED/"A"/(uid+".json")
            preserved.append(b)
            with np.load(path,allow_pickle=False) as f:
                x=pre(f["images"])
                try:ORIGINAL(x,f["pixel_to_scanner"])
                except ValueError as e:
                    if str(e)!="Visible anatomy too small":raise
                    assert not a.exists()
                    failures[uid]=dict(sha=h,reason=str(e),fractions=[
                        (ndi.gaussian_filter(im,1.25)>.28).mean() for im in x])
                    continue
            preserved.append(a)
        assert len(failures)==4 and len(preserved)==356
        doc=dict(utc=utc(),freeze=sha(LOCK),input=sha(INPUT),code=sha(Path(__file__)),
                 preserved=sign(preserved),failures=failures,
                 note="Before any reference loads. Original A completed 176/180; non-returns stay failures. "
                 "For the all-participant auxiliary A* row only, replace four A failures with available-foreground "
                 "initialization, using only the same 3 images. Score original A separately with failures explicit. "
                 "No B, C rule, analysis population, pose, target, threshold or primary test change.")
        save(AMEND,doc,True)
    if not SEALED.exists():
        tasks=[(uid,entry["sha"],sha(LOCK)) for uid,entry in failures.items()]
        with ProcessPoolExecutor(min(workers,len(tasks)),initializer=predict.guard,initargs=("A",)) as pool:
            list(pool.map(recover_one,tasks))
        verify_files(doc["preserved"])
        paths=sign(predict.PRED/"A"/(uid+".json") for uid in failures)
        save(RECORD,dict(amendment=sha(AMEND),supplemental=paths),True)
        predict.run(workers)
    check_seal()
    assert load(RECORD)["amendment"]==sha(AMEND)
    verify_files(load(RECORD)["supplemental"])
    print("Verified unchanged original files",len(doc["preserved"]),"A* supplement",len(failures),flush=True)


if __name__=="__main__":run()
