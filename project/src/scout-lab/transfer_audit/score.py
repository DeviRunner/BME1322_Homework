"""Paired retrospective checks. Subject AFIDs enter here, only for scoring."""
from . import *
from .replay import verify_sources
from collections import Counter
from abc_eval.motion import movement
from abc_eval.reg_scores import agreement
from geometry import points,array,require_rigid,homogeneous
from indirect_eval import TARGETS,seed_key,packet_name
from indirect_eval.score import csv_file
from indirect_eval.diagnostic import manual_pose
import csv
import numpy as np


def read_csv(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def rows():
    cfg=verify_sources()
    verify_files(load(IRESULT/"scored.json")["files"])
    rep=load(HERE/"replays.json")
    cen=load(HERE/"centered.json")
    assert rep["configuration"]==dict(cfg,code=sha(HERE/"replay.py"))
    assert cen["configuration"]==dict(cfg,code=sha(HERE/"centering.py"),input=sha(HERE/"replays.json"))
    a=load(OUT/"manual/reference.json")
    b=load(IRESULT/"reference.json")
    history={(r["id"],int(r["trial"])):r for r in read_csv(OUT/"manual/trials.csv") if r["method"]=="B"}
    official={(r["packet"],r["target"],r["method"]):float(r["tre"]) for r in read_csv(IRESULT/"trials.csv")}
    template=array(a["atlas_afids"])
    midpoint=template[:2].mean(0)
    midpoint[0]=0.
    Q={k:array(v["plan"]["estimatedPointRAS"]) for k,v in load(PLANS).items()}
    people={r["id"]:r for r in load(ROSTER)}
    for uid,x in sorted(b["observations"].items()):
        sub=x["id"]
        t=x["trial"]
        r=people[sub]
        assert x["cohort"]==r["cohort"] and packet_name(r,t)==uid
        v=a["cases"][sub]
        N=array(v["afids_ras"])
        for k,j in TARGETS.items():
            np.testing.assert_allclose(N[j-1],x["manual_native"][k])
            np.testing.assert_allclose(template[j-1],b["atlas_for_scoring_only"][k])
        N30=N.copy()
        N30[[3,13]]=np.nan
        frame30=manual_pose(N30)
        extra=cen["results"][uid]
        center=points(array(r["affine"]),(array(r["shape"])-1)/2)
        H=homogeneous(translation=-center)
        np.testing.assert_allclose(H,extra["H"])
        fresh=require_rigid(x["motion"])
        np.testing.assert_allclose(fresh,movement("reg",seed_key(r),t))
        hist=require_rigid(v["motion"][str(t)]["scanner_from_native"])
        assert not np.allclose(fresh,hist)
        for run,T in (("old",hist),("new",fresh),("grid",fresh@H)):
            z=points(T,N)
            ref=T@array(v["native_frame"])
            d=extra["grid"] if run=="grid" else rep["results"][run][uid]
            if run=="new":
                np.testing.assert_allclose(require_rigid(d["B"]),
                                           load(IWORK/"predictions/B"/(uid+".json"))["pose"])
            seed=agreement(require_rigid(d["cnn"]),ref)
            for route,name in (("auto","B"),("t1","fixed")):
                P=require_rigid(d[name])
                if d["route"]=="T1":
                    np.testing.assert_array_equal(P,d["B"])
                y=agreement(P,ref)
                o=dict(cohort=x["cohort"],id=sub,trial=t,run=run,setting=route,
                       auto_route=d["route"],used=d["route"] if route=="auto" else "T1",
                       cnn_pass=seed["pass"],acpc_pass=y["pass"],angle_deg=y["angle_deg"],
                       normal_mm=y["normal_offset_mm"],
                       acpc_mid_mm=np.linalg.norm(points(P,midpoint)-z[:2].mean(0)),
                       native_grid_displacement_mm=np.linalg.norm(center),
                       acpc_before_motion_mm=np.linalg.norm(N[:2].mean(0)-(center if run=="grid" else 0)))
                if run=="old" and route=="auto":
                    truth=history[sub,t]
                    for key,field in (("pass","acpc_pass"),("angle_deg","angle_deg"),
                                      ("normal_offset_mm","normal_mm"),("acpc_mid_mm","acpc_mid_mm")):
                        np.testing.assert_allclose(o[field],float(truth[key]),atol=1.e-6)
                for target,afid in TARGETS.items():
                    truth=z[afid-1]
                    direct=points(P,template[afid-1])
                    prior=points(P,Q[target])
                    final=None
                    if target=="pineal":
                        final=d[route]["agent"]
                    elif run=="new":
                        final=extra["new_pmj"][route]["agent"]
                    elif run=="grid":
                        final=d[route+"_pmj"]["agent"]
                    errs={"labelled":np.linalg.norm(direct-truth),"prior":np.linalg.norm(prior-truth),
                          "agent":np.linalg.norm(array(final)-truth) if final is not None else None}
                    if run=="new" and route=="auto":
                        for k,val in errs.items():
                            np.testing.assert_allclose(val,official[uid,target,k],atol=1.e-6)
                    for k,val in errs.items():o[target+"_"+k]=val
                    o[target+"_within5"]=int(errs["agent"]<=5.) if final is not None else None
                    o[target+"_proxy30"]=np.linalg.norm(points(T@frame30,Q[target])-truth)
                yield o


def summarize(rows):
    out={}
    metrics=[k for k in rows[0] if k in ("acpc_pass","cnn_pass","normal_mm","angle_deg","acpc_mid_mm",
              "acpc_before_motion_mm","native_grid_displacement_mm") or k.startswith(("pineal_","pmj_"))]
    for g in ("SNSX","LHSCPD"):
        group=[r for r in rows if r["cohort"]==g]
        ids=sorted({r["id"] for r in group})
        n=len(ids)
        boot=np.random.default_rng(20261219).integers(0,n,(10000,n))
        mat={}
        summary=out[g]={"n":n,"conditions":{},"paired_deltas":{}}
        for run in ("old","new","grid"):
            for method in ("auto","t1"):
                name=run+"_"+method
                rr=sorted((r for r in group if r["run"]==run and r["setting"]==method),
                          key=lambda r:(r["id"],r["trial"]))
                assert [(r["id"],r["trial"]) for r in rr]==[(i,t) for i in ids for t in (1,2,3)]
                table=summary["conditions"][name]={"trials":len(rr),"routes":dict(Counter(r["used"] for r in rr))}
                mat[name]={}
                for key in metrics:
                    if rr[0][key] is None:continue
                    v=array([r[key] for r in rr])
                    s=mat[name][key]=v.reshape(n,3).mean(1)
                    table[key]=dict(mean=s.mean(),median_subject=np.median(s),median_trial=np.median(v),
                                    p90_trial=np.percentile(v,90))
                table["wrong_vs_T1"]={}
                for cat in [False,True]:
                    bad=[r for r in rr if (r["auto_route"]!="T1")==cat]
                    if bad:
                        table["wrong_vs_T1"]["nonT1" if cat else "T1"]=dict(trials=len(bad),people=len({r["id"] for r in bad}),
                           **{k:np.mean([r[k] for r in bad]) for k in ("acpc_pass","pineal_agent","acpc_mid_mm")})
        for v,u in [("old_t1","old_auto"),("new_t1","new_auto"),("grid_auto","new_auto"),
                    ("grid_t1","new_t1"),("grid_t1","new_auto"),("grid_t1","grid_auto"),("new_auto","old_auto")]:
            dest=summary["paired_deltas"][v+"-minus-"+u]={}
            for key in sorted(mat[v].keys() & mat[u].keys()):
                d=mat[v][key]-mat[u][key]
                dest[key]=dict(mean=d.mean(),ci95=np.percentile(d[boot].mean(1),[2.5,97.5]),
                               lower_n=int((d< -1.e-6).sum()),higher_n=int((d>1.e-6).sum()))
        for name,D in mat.items():
            for k in TARGETS:
                if k+"_agent" not in D:continue
                d=D[k+"_agent"]-D[k+"_labelled"]
                summary["conditions"][name][k+"_agent_minus_labelled"]=dict(mean=d.mean(),
                                      ci95=np.percentile(d[boot].mean(1),[2.5,97.5]))
    return out


def main():
    if not __debug__:raise RuntimeError("Enable Python assertions")
    data=list(rows())
    assert len(data)==1080
    result=summarize(data)
    csv_file(HERE/"paired.csv",data)
    save(HERE/"summary.json",dict(results=result,checks={str(f.relative_to(ROOT)):sha(f) for f in
          (HERE/"replays.json",HERE/"centered.json",HERE/"paired.csv",Path(__file__),
           OUT/"manual/trials.csv",OUT/"manual/reference.json",IRESULT/"scored.json")}),True)
    for group,report in result.items():
        for k,cond in report["conditions"].items():
            print(group,k,cond["routes"],*[round(cond[m]["mean"],4) for m in
                 ("acpc_pass","acpc_mid_mm","pineal_labelled","pineal_prior","pineal_agent","pineal_within5",
                  "pmj_labelled","pmj_agent","acpc_before_motion_mm") if m in cond])


if __name__=="__main__":main()
