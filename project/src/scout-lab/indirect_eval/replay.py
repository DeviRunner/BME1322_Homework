"""Optional CPU replay of the sealed predictions, without native volumes.

Each worker reuses the original file-access guard. Fresh results go into a
new local folder. Compare to sealed files only in the parent process.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
from . import *
from . import predict
from .recover import AMEND,recover_one
import numpy as np


def start(mode,directory):
    predict.PRED=Path(directory)
    predict.guard(mode)


def validate(path,baseline):
    a,b=load(path),load(baseline)
    for k in ("freeze","mode","input","review"):assert a[k]==b[k]
    np.testing.assert_allclose(a["pose"],b["pose"],atol=2.e-4,rtol=1.e-6)
    diff=0.
    for k in a["targets"]:
        actual=a["targets"][k]
        ref=b["targets"][k]
        assert actual["search"]==ref["search"] and actual["evidence"]["status"]==ref["evidence"]["status"]
        for field in ("estimate","prior","anchor"):
            diff=max(diff,float(np.linalg.norm(np.array(actual[field])-ref[field])))
        assert diff<.001
    return diff,sha(path)==sha(baseline)


def run(workers,smoke):
    if not __debug__:raise RuntimeError("Checks must be enabled")
    check_seal()
    spec=load(AMEND)
    assert spec["code"]==sha(HERE/"recover.py")
    bad=set(spec["failures"])
    items={Path(p).stem:h for p,h in load(INPUT)["scouts"].items()}
    if smoke:
        # Two ordinary records and one supplemental input, selected by packet ID.
        wanted=sorted(set(items)-bad)[:2]+[sorted(bad)[0]]
        items={k:items[k] for k in wanted}
    root=WORK/"replay"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    locked=sha(LOCK)
    identical=0
    maximum=0.
    for mode in ("B","A"):
        (root/mode).mkdir(parents=True)
        with ProcessPoolExecutor(workers,initializer=start,initargs=(mode,root)) as pool:
            jobs=[]
            for key,digest in items.items():
                task=(key,digest,locked)
                if mode=="A" and key in bad:
                    jobs.append(pool.submit(recover_one,task))
                else:
                    jobs.append(pool.submit(predict.process,*task))
            for i,job in enumerate(as_completed(jobs),1):
                job.result()
                if i%30==0 or i==len(jobs):print("fresh",mode,i,len(jobs),flush=True)
        for k in items:
            rel=Path(mode)/(k+".json")
            delta,same=validate(root/rel,predict.PRED/rel)
            identical+=int(same)
            maximum=max(maximum,delta)
    report=dict(when=utc(),freeze=locked,seal=sha(SEALED),packets=len(items),
                predictions=2*len(items),byte_identical=identical,largest_point_difference_mm=maximum)
    save(root/"check.json",report,True)
    print("PASS",report)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--smoke",action="store_true")
    p.add_argument("--workers",type=int,default=4)
    args=p.parse_args()
    run(args.workers,args.smoke)
