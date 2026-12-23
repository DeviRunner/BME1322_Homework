"""Numerics only. Unit of statistical inference is the person, never a pose."""
from collections import Counter
import numpy as np
from scipy.stats import ttest_rel

SEED=13321404
MEASURES=("tre","within3","within5","offset","slice1","slice5","stack","repeat")


def measure(q,truth,axes,fov,dz,count):
    residual=np.array(q)-np.array(truth)
    uvn=np.abs(np.array(axes)@residual)
    tre=float(np.linalg.norm(residual))
    inplane=bool((uvn[:2]<=np.array(fov)/2).all())
    return dict(tre=tre, within3=int(tre<=3.), within5=int(tre<=5.), offset=float(uvn[2]),
                slice1=int(inplane and uvn[2]<=dz/2), slice5=int(inplane and uvn[2]<=dz*2.5),
                stack=int(inplane and uvn[2]<=dz*count/2))


def subject(rows):
    assert len(rows)==3 and len({r["trial"] for r in rows})==3
    x=np.array([r["native"] for r in rows])
    repeat=np.sqrt(np.mean(np.sum((x-x.mean(0))**2,axis=1)))
    r=rows[0]
    return dict(cohort=r["cohort"],id=r["id"],target=r["target"],method=r["method"],repeat=repeat,
                **{m:np.mean([x[m] for x in rows]) for m in MEASURES if m!="repeat"})


def estimate(x,idx):
    mean=x.mean()
    ci=np.quantile(x[idx].mean(1),[.025,.975])
    q1,median,q3,p95=np.quantile(x,[.25,.5,.75,.95])
    return dict(mean=mean,ci=ci,median=median,q1=q1,q3=q3,sd=np.std(x,ddof=1),p95=p95)


def summarize(records,groups,targets,methods):
    rng=np.random.default_rng(SEED)
    out={}
    persons=[]
    ptests=[]
    for target in targets:
        out[target]={}
        for cohort in groups:
            rows=[r for r in records if r["target"]==target and r["cohort"]==cohort]
            ids=sorted(set(r["id"] for r in rows))
            n=len(ids)
            idx=rng.integers(0,n,size=(10000,n))
            assert len(rows)==n*3*len(methods)
            current=out[target][cohort]=dict(n=n,trials=n*3,methods={},differences={})
            arrays={}
            for m in methods:
                group=[r for r in rows if r["method"]==m]
                people=[subject([r for r in group if r["id"]==i]) for i in ids]
                persons.extend(people)
                data=arrays[m]={field:np.array([r[field] for r in people],float) for field in MEASURES}
                current["methods"][m]={k:estimate(v,idx) for k,v in data.items()}
                current["methods"][m]["review"]=sum(r["review"] for r in group)
                current["methods"][m]["status"]=dict(Counter(r["status"] for r in group))
            for m in methods:
                if m=="agent":continue
                a,b=arrays["agent"]["tre"],arrays[m]["tre"]
                d=a-b
                diff=estimate(d,idx)
                diff.update(better=int((d< -1.e-6).sum()),worse=int((d>1.e-6).sum()),tie=int((abs(d)<=1.e-6).sum()))
                if target=="pineal" and m in ("anchor","prior"):
                    if np.std(d)<1.e-12:
                        diff.update(t=None,p=1.0)
                    else:
                        test=ttest_rel(a,b)
                        diff.update(t=float(test.statistic),p=float(test.pvalue))
                    ptests.append(diff)
                current["differences"][m]=diff
    assert len(ptests)==4
    prev=0.
    for i,test in enumerate(sorted(ptests,key=lambda t:t["p"])):
        prev=min(1.,max(prev,test["p"]*(len(ptests)-i)))
        test["p_holm"]=prev
    return out,persons
