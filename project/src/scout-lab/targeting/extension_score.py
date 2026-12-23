"""Post-lock evaluation of the remaining Chu participants, with no algorithm updates.
Identity of subject 10/12 is used only for diagnostic registration cross-checks.
"""
import numpy as np
import nibabel as nib
from scipy.stats import binomtest
from .extension import ORDERED,VALIDATION,EXAMPLES,MODELS,OUT,STORE,files,commit
from . import agent,regions,coalign,HERE
from .score_roi import inclusion
from .compact import same_rank
from .score_midline import write_rows
from geometry import read_json,write_json,points,array,angle
from simulate import perturbation
from fetch_data import digest

def aligned(sub,t2,t1):
    dest=STORE/sub/"alignment.json"
    if dest.exists():
        old=read_json(dest)
        assert old["T2"]==digest(t2) and old["T1"]==digest(t1)
        return old
    a=coalign.small(t1,(2,2,2))
    b=coalign.small(t2,(3,1,3))
    A,mi=coalign.solve(b,a)
    B,other=coalign.solve(a,b)
    grid=np.asarray(np.mgrid[-40:41:40,-40:41:40,-40:41:40]).reshape(3,-1).T
    c=np.array(b.TransformContinuousIndexToPhysicalPoint(tuple((np.asarray(b.GetSize())-1)/2)))*[-1,-1,1]
    d=np.linalg.norm(points(B@A,grid+c)-(grid+c),axis=1)
    data=dict(T1_from_T2=A,T2_from_T1=B,MI=mi,reverse_MI=other,T1=digest(t1),T2=digest(t2),
              closure_mm=float(np.median(d)),worst_closure_mm=float(np.max(d)))
    write_json(dest,data)
    return read_json(dest)

def reference(sub,hashes):
    t1=files(sub,"predict")[0]
    t2,*labels=files(sub,"score")
    assert all(digest(f)==hashes[f.name] for f in (t2,*labels))
    u=nib.load(t2)
    align=aligned(sub,t2,t1)
    left,right=[],[]
    for file in labels:
        img=nib.load(file)
        a=np.asanyarray(img.dataobj)
        ix=np.nonzero((a!=0)&(a!=5))
        assert len(ix[0]) and set(np.unique(a[ix]))<={1,2,3,4,6,7}
        left.append(points(img.affine,np.column_stack(ix)))
        right.append(points(np.linalg.inv(u.affine),left[-1]))
        del a,img
    centroids=np.array([p.mean(0) for p in left])
    assert centroids[0,0]<centroids[1,0]
    ijk=np.vstack(right)
    support=100*((ijk>=-.5)&(ijk<array(u.shape)-.5)).all(axis=1).mean()
    tr=perturbation(sub,1)
    A=array(align["T1_from_T2"])
    frame={"primary":tr@A,"reverse":tr@np.linalg.inv(align["T2_from_T1"]),"header":tr}
    info=dict(subject=sub,cohort="control" if sub in EXAMPLES else "validation",
              label_support_in_T2_pct=support,closure_mm=align["closure_mm"],max_closure_mm=align["worst_closure_mm"],
              left_n=len(left[0]),right_n=len(left[1]))
    if sub in EXAMPLES:
        old=array(read_json(coalign.path_for(sub))["T1_from_T2"])
        info.update(centroid_check_mm=np.linalg.norm(points(A,centroids)-points(old,centroids),axis=1).mean())
    return info,frame,centroids,np.vstack(left)

def slab9(histogram,index,n):
    first=min(max(0,index-4),len(histogram)-9)
    return 100*sum(histogram[first:first+9])/n

def eval_plan(p,plan,t,centroids,voxels):
    if "error" in p:return dict(error=p["error"])
    m=array(p["registration"]["scanner_from_atlas"])
    left_right=[points(m,w) for w in regions.groups(plan)]
    expected=np.vstack([v.mean(0) for v in left_right])
    true=points(t,centroids)
    xyz=points(t,voxels)
    r=dict(error="",qc="|".join(p["registration"]["diagnostics"]["flags"]))
    for branch in ("base","strict","local"):
        rec=p[branch]
        stack=agent.stack_from_export(rec["plan"])
        assert stack.thickness==1 and stack.gap==0. and stack.count==58
        evidence=rec.get("evidence",{})
        local=array(evidence.get("estimated_centroids_RAS",expected))
        err=np.linalg.norm(local-true,axis=1)
        hist=inclusion(stack,xyz)[0]
        i=stack.preview-1
        data=dict(center_mm=err.mean(),left_mm=err[0],right_mm=err[1],
                  normal_abs_mm=np.mean(abs((true-local)@stack.n)),volume_pct=100*hist.sum()/len(xyz),
                  preview=stack.preview,slab9_pct=slab9(hist,i,len(xyz)),area_pct=100*hist[i]/max(1,hist.max()),
                  sides_matched=sum(not v["flags"] for v in evidence.get("parts",[])),
                  flags="|".join(evidence.get("flags",[])))
        if branch=="base":
            j=same_rank(stack,left_right)
            r.update(rerank_preview=j+1,rerank_slab9_pct=slab9(hist,j,len(xyz)),rerank_area_pct=100*hist[j]/max(1,hist.max()))
        for k,v in data.items():r[branch+"_"+k]=v
    r["change_mm"]=r["local_center_mm"]-r["base_center_mm"]
    return r

def summary(rows):
    n=len(rows)
    keep=[p for p in rows if not p["error"]]
    m=len(keep)
    if not m:return {"total":n,"valid":0}
    def x(k):return array([v[k] for v in keep])
    diff=x("change_mm")
    better=int((diff<-.0001).sum())
    worse=int((diff>.0001).sum())
    rng=np.random.default_rng(41976)
    boots=np.median(diff[rng.integers(0,m,size=(20000,m))],axis=1)
    s=dict(total=n,valid=m,better=better,worse=worse,tied=m-better-worse,
        median_change_mm=np.median(diff),median_change_ci=np.percentile(boots,[2.5,97.5]),
        exact_p=binomtest(better,better+worse,p=.5).pvalue if better+worse else 1.,
        qc=sum(bool(v["qc"]) for v in keep),
        strict_used=sum(int(k>0) for k in x("strict_sides_matched")),
        local_used=sum(int(k>0) for k in x("local_sides_matched")),
        worse_ids=[p["subject"] for p in keep if p["change_mm"]>.0001],
        minimum_stack_pct={k:np.min(x(k+"_volume_pct")) for k in ("base","strict","local")})
    for field in ("center_mm","slab9_pct","normal_abs_mm","volume_pct","area_pct"):
        s[field]={k:np.median(x(k+"_"+field)) for k in ("base","strict","rerank","local") if k+"_"+field in keep[0]}
    return s

def run():
    manifest=commit()
    assert len(manifest)==40
    hashes=read_json(HERE/"extension_score_sources.json")
    plan=read_json(OUT/"template_plans.json")["hippocampus"]
    report=[]
    qc=[]
    for sub in ORDERED:
        meta,frames,centroids,v=reference(sub,hashes)
        qc.append(meta)
        for model in MODELS:
            pred=read_json(STORE/sub/(model+".json"))
            for variant,t in frames.items():
                report.append(dict(subject=sub,cohort=meta["cohort"],model=model,variant=variant,
                             **eval_plan(pred,plan,t,centroids,v)))
        print("Scored",sub,"closure",round(meta["closure_mm"],3),"mm",flush=True)
    assert len(report)==120 and len(qc)==20
    write_rows(OUT/"extension.csv",report)
    write_rows(OUT/"extension_geometry.csv",qc)
    stats={}
    for model in MODELS:
        stats[model]={}
        for variant in frames:
            r=[a for a in report if a["subject"] in VALIDATION and a["model"]==model and a["variant"]==variant]
            assert len({a["subject"] for a in r})==len(VALIDATION)==len(r)
            s=stats[model][variant]=summary(r)
            print(model,variant,s["better"],s["worse"],s["center_mm"],s["median_change_mm"],s["exact_p"],flush=True)
    write_json(OUT/"extension_summary.json",stats)
if __name__=="__main__":run()
