"""Only scoring may open manual point files. No optimizer or predictor here."""
from . import *
from .metrics import measure,summarize
from abc_eval.motion import params,movement
from geometry import ATLAS,array,points,require_rigid,Stack
from references import landmarks
import csv,io
import numpy as np


def csv_file(path,rows):
    stream=io.StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data=stream.getvalue().encode("utf-8-sig")
    if path.exists():
        assert data==path.read_bytes()
    else:path.write_bytes(data)


def flat(r):
    out={}
    for k,v in r.items():
        if k in ("native","prediction","truth","translation"):
            out.update({k+"_"+ax:float(val) for ax,val in zip("RAS",v)})
        else:out[k]=v
    return out


def score():
    if not __debug__:raise RuntimeError("Checks must be enabled")
    check_seal()
    # Only below this point can ground-truth files be opened.
    template=landmarks(ATLAS/"afids.fcsv")
    assert len(template)==32
    plans=load(PLANS)
    records=[]
    reference={}
    for r in load(ROSTER):
        src=ROOT/r["reference"]
        assert sha(src)==r["label_sha"]
        manual=landmarks(src)
        assert np.isfinite(manual).all()
        for t in TRIALS:
            uid=packet_name(r,t)
            T=movement("reg",seed_key(r),t)
            pose=params(T)
            assert np.max(np.abs(T[:3,3]))<10 and pose["rotation_deg"]<10
            obs=sha(PACKETS/(uid+".npz"))
            predictions={mode:load(WORK/"predictions"/mode/(uid+".json")) for mode in "AB"}
            assert all(u["input"]==obs for u in predictions.values())
            reference[uid]=dict(id=r["id"],cohort=r["cohort"],trial=t,motion=T,
                   manual_native={k:manual[i-1] for k,i in TARGETS.items()})
            for name,afid in TARGETS.items():
                # Independent native point, exactly one synthetic motion.
                truth=points(T,manual[afid-1])
                template_plan=Stack.from_plan(plans[name]["plan"])
                for method in METHODS:
                    group=predictions["A" if method=="rigid" else "B"]
                    g=group["targets"][name]
                    M=require_rigid(group["pose"])
                    st=template_plan.transform(M)
                    np.testing.assert_allclose(g["axes"],[st.u,st.v,st.n])
                    np.testing.assert_allclose(g["fov"],st.fov)
                    assert (g["count"],g["preview"],g["thickness"])==(19,10,1)
                    if method=="labelled":
                        q=points(M,template[afid-1])
                    else:q=array(g[method if method in ("anchor","prior") else "estimate"])
                    status=g["evidence"]["status"] if method in ("agent","rigid") else "none"
                    meters=measure(q,truth,g["axes"],g["fov"],g["thickness"],g["count"])
                    native=points(np.linalg.inv(T),q)
                    np.testing.assert_allclose(np.linalg.norm(native-manual[afid-1]),meters["tre"],atol=1.e-7)
                    records.append(dict(cohort=r["cohort"],id=r["id"],trial=t,packet=uid,target=name,method=method,
                        rotation_deg=pose["rotation_deg"],translation=T[:3,3],review=group["review"],status=status,
                        prediction=q,truth=truth,native=native,**meters))
    assert len(records)==180*2*5 and len(reference)==180
    summary,people=summarize(records,GROUPS,TARGETS,METHODS)
    assert len(people)==600
    save(OUT/"reference.json",dict(seal=sha(SEALED),atlas_label_hash=sha(ATLAS/"afids.fcsv"),
         atlas_for_scoring_only={k:template[i-1] for k,i in TARGETS.items()},observations=reference),True)
    csv_file(OUT/"trials.csv",[flat(r) for r in records])
    csv_file(OUT/"people.csv",people)
    save(OUT/"summary.json",summary,True)
    files=sign(OUT/name for name in ("summary.json","reference.json","trials.csv","people.csv"))
    mark=OUT/"scored.json"
    save(mark,dict(utc=load(mark)["utc"] if mark.exists() else utc(),seal=sha(SEALED),files=files),True)
    for name in TARGETS:
        for group in GROUPS:
            data=summary[name][group]
            print(name,group,"n",data["n"])
            for method in METHODS:
                u=data["methods"][method]
                print(method,*[round(u[m]["mean"],3) for m in ("tre","within5","offset","slice1","slice5","stack","repeat")],
                      u["status"],"reviews",u["review"])
            for m in ("anchor","prior"):
                diff=data["differences"][m]
                print("paired vs",m,round(diff["mean"],3),diff["ci"].round(3),"pHolm",diff.get("p_holm"))


if __name__=="__main__":score()
