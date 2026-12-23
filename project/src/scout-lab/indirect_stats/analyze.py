"""Rebuild bar estimates and paired tests without loading any MRI volume or model.

Data are subject averages. Four prespecified tests keep their original Holm
family. All extra tests and the historical comparisons are exploratory.
"""
from pathlib import Path
from collections import defaultdict, Counter
import csv, hashlib, json, math, itertools
import numpy as np
from scipy.stats import ttest_rel, t, binomtest

BASE=Path(__file__).resolve().parent
IN=BASE/"inputs"
OUT=BASE/"results"
COHORTS={"SNSX":20,"LHSCPD":40}
METHODS=("anchor","prior","agent","rigid","labelled")
TARGETS=("pineal","pmj")
CONDS=("new_auto","new_t1","grid_auto","grid_t1")
OUTCOMES=("pineal_tre","pmj_tre","pineal_within5","pmj_within5","acpc_pass")
FAMILIES={"P":4,"E":28,"C":40,"H":4}

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def records(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def write(path,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        out.writeheader()
        out.writerows(rows)

def holm(tests,col):
    prev=0.
    # Reserve the full comparison family if a contrast has zero variance.
    # Its own t and p are undefined and must remain missing in the report.
    valid=sorted([r for r in tests if r["p_raw"] is not None],key=lambda r:r["p_raw"])
    for i,r in enumerate(valid):
        prev=min(1.,max(prev,(len(tests)-i)*r["p_raw"]))
        r[col]=prev

def randomization_rate(d):
    # Three binary trials per participant. Sign flip on each subject's
    # count difference retains the pairing across the three poses.
    raw=np.rint(d*.03).astype(int)
    np.testing.assert_allclose(raw,d*.03,atol=1.e-8)
    freq=Counter({0:1})
    for value in raw:
        new=Counter()
        for s,f in freq.items():
            new[s+int(value)]+=f
            new[s-int(value)]+=f
        freq=new
    return sum(f for v,f in freq.items() if abs(v)>=abs(raw.sum()))/(2**len(raw))

def stats(a,b,indices):
    assert a.shape==b.shape and np.isfinite(a).all() and np.isfinite(b).all()
    d=a-b
    n=len(d)
    sd=float(np.std(d,ddof=1))
    med=float(np.median(d))
    delta=float(d.mean())
    pos,neg=int((d>1.e-6).sum()),int((d< -1.e-6).sum())
    lower,upper=np.percentile(d[indices].mean(1),[2.5,97.5])
    est=ttest_rel(a,b,alternative="two-sided") if sd>1.e-12 else None
    width=float(t.ppf(.975,n-1)*sd/math.sqrt(n))
    return dict(n=n,df=n-1,mean_left=a.mean(),mean_right=b.mean(),delta=delta,median_delta=med,
                sd_delta=sd,ci_t_low=delta-width if est else None,ci_t_high=delta+width if est else None,
                ci_boot_low=lower,ci_boot_high=upper,t=float(est.statistic) if est else None,
                p_raw=float(est.pvalue) if est else None,p_holm=None,p_holm_all=None,
                cohen_dz=delta/sd if est else None,n_lower=neg,n_tied=n-pos-neg,n_higher=pos,
                sign_p=binomtest(pos,pos+neg).pvalue if pos+neg else None,flip_p=None)

def main():
    if not __debug__:raise RuntimeError("Do not disable assertions")
    for name,detail in read(IN/"provenance.json")["inputs"].items():
        assert hashlib.sha256((IN/name).read_bytes()).hexdigest()==detail["sha256"]
    people=records(IN/"people.csv")
    replay=records(IN/"paired.csv")
    orig=read(IN/"original.json")
    assert len(people)==600 and len(replay)==1080
    ids={g:sorted({r["id"] for r in people if r["cohort"]==g}) for g in COHORTS}
    for g,n in COHORTS.items():assert len(ids[g])==n
    assert set(ids["SNSX"]).isdisjoint(ids["LHSCPD"])
    dynamic=defaultdict(dict)
    for r in replay:
        k=(r["cohort"],r["id"],r["run"]+"_"+r["setting"])
        i=int(r["trial"])
        assert i not in dynamic[k]
        dynamic[k][i]=r
    assert len(dynamic)==360 and all(set(x)=={1,2,3} for x in dynamic.values())
    D={}
    tests=[]
    bars=[]
    values=[]
    diffrows=[]
    labels={}
    bootstrap={}
    rng=np.random.default_rng(13321404)
    def series(scene,g,outcome,k,v,boot):
        v=np.asarray(v,dtype=float)
        assert np.isfinite(v).all() and v.shape==(len(ids[g]),)
        key=(scene,g,outcome,k)
        assert key not in D
        D[key]=v
        rate=not outcome.endswith("_tre")
        if rate:
            np.testing.assert_allclose(v*.03,np.rint(v*.03),atol=1.e-8)
            assert min(v)>=0 and max(v)<=100.
        unit="%" if rate else "mm"
        lo,hi=np.percentile(v[boot].mean(1),[2.5,97.5])
        bars.append(dict(scene=scene,cohort=g,outcome=outcome,method=k,unit=unit,n=len(v),
                         mean=np.mean(v),sd=np.std(v,ddof=1),median=np.median(v),
                         ci_boot_low=lo,ci_boot_high=hi,successes=int(round(sum(v)*.03)) if rate else None,
                         trials=3*len(v)))
        for sub,value in zip(ids[g],v):
            values.append(dict(scene=scene,cohort=g,id=sub,outcome=outcome,method=k,unit=unit,value=value))
    def compare(scene,g,outcome,L,R,fam,boot,interaction=False):
        rate=not outcome.endswith("_tre")
        get=lambda method:D[scene,g,outcome,method]
        a,b=(get("grid_t1")-get("grid_auto"),get("new_t1")-get("new_auto")) if interaction else (get(L),get(R))
        test=stats(a,b,boot)
        if rate:test["flip_p"]=randomization_rate(a-b)
        key=".".join((scene,g,outcome,L,R))
        assert key not in labels
        labels[key]=True
        r=dict(key=key,family=fam,family_size=FAMILIES[fam],prespecified=int(fam=="P"),
               scene=scene,cohort=g,outcome=outcome,left=L,right=R,unit="pp" if rate else "mm",
               kind="interaction" if interaction else "pair",**test)
        tests.append(r)
        for sub,x,y in zip(ids[g],a,b):
            diffrows.append(dict(key=key,id=sub,left_value=x,right_value=y,difference=x-y))
    # Reproduce the original participant-resampling order exactly.
    for target in TARGETS:
        for g,n in COHORTS.items():
            idx=rng.integers(0,n,(10000,n))
            for metric in ("tre","within5"):
                outcome=target+"_"+metric
                bootstrap[g,outcome]=idx
                factor=1 if metric=="tre" else 100
                for m in METHODS:
                    recs=sorted([r for r in people if (r["target"],r["cohort"],r["method"])==(target,g,m)],
                                key=lambda r:r["id"])
                    assert [r["id"] for r in recs]==ids[g]
                    series("methods",g,outcome,m,[float(r[metric])*factor for r in recs],idx)
                    ref=orig[target][g]["methods"][m][metric]
                    np.testing.assert_allclose([bars[-1][k] for k in ("mean","ci_boot_low","ci_boot_high")],
                                               np.array([ref["mean"],*ref["ci"]])*factor,atol=1.e-8)
                for m in ("anchor","prior","rigid","labelled"):
                    fam="P" if outcome=="pineal_tre" and m in ("anchor","prior") else "E"
                    compare("methods",g,outcome,"agent",m,fam,idx)
    for g,n in COHORTS.items():
        idx=np.random.default_rng(20261219).integers(0,n,(10000,n))
        def avg(k,out):
            field=out.replace("_tre","_agent")
            scale=1 if out.endswith("_tre") else 100
            return np.array([np.mean([float(dynamic[g,sub,k][t][field]) for t in [1,2,3]])*scale for sub in ids[g]])
        for out in OUTCOMES:
            for k in CONDS:series("controls",g,out,k,avg(k,out),bootstrap.get((g,out),idx))
            if out!="acpc_pass":
                np.testing.assert_allclose(D["controls",g,out,"new_auto"],D["methods",g,out,"agent"],atol=1.e-7)
            if g=="LHSCPD":
                for ref,alt in itertools.combinations(CONDS,2):
                    compare("controls",g,out,alt,ref,"C",idx)
                compare("controls",g,out,"grid_t1-grid_auto","new_t1-new_auto","C",idx,interaction=True)
            else:
                for origin in ("new","grid"):
                    for sub in ids[g]:
                        assert all(r["auto_route"]=="T1" for r in dynamic[g,sub,origin+"_auto"].values())
                    np.testing.assert_allclose(avg(origin+"_auto",out),avg(origin+"_t1",out),atol=1.e-9)
                compare("controls",g,out,"grid_auto","new_auto","C",idx)
        for out in ("acpc_pass","pineal_tre"):
            for k in ("old_auto","new_auto"):series("history",g,out,k,avg(k,out),bootstrap.get((g,out),idx))
            compare("history",g,out,"new_auto","old_auto","H",idx)
    assert Counter(r["family"] for r in tests)==FAMILIES
    for r in tests:
        if r["p_raw"] is None:print("Constant contrast",r["key"],r["delta"])
    for f in FAMILIES:holm([r for r in tests if r["family"]==f],"p_holm")
    holm(tests,"p_holm_all")
    for row in tests:
        if row["family"]=="P":
            prior=orig["pineal"][row["cohort"]]["differences"][row["right"]]
            np.testing.assert_allclose([row[k] for k in ("delta","t","p_raw","p_holm","ci_boot_low","ci_boot_high")],
               [prior["mean"],prior["t"],prior["p"],prior["p_holm"],*prior["ci"]],rtol=1.e-9,atol=1.e-12)
    OUT.mkdir(exist_ok=True)
    for name,rows in [("tests",tests),("bar_means",bars),("subject_values",values),("paired_differences",diffrows),
                      ("primary",[r for r in tests if r["family"]=="P"]),
                      ("controls",[r for r in tests if r["family"]=="C"])]:
        write(OUT/(name+".csv"),rows)
    (OUT/"summary.json").write_text(json.dumps(dict(families=FAMILIES,bars=bars,tests=tests),
                 indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf8")
    print(len(bars),"bars,",len(tests),"paired comparisons,",len(diffrows),"paired subject differences.")
    for r in tests:
        if r["family"] in ("P","H") or (r["right"]=="labelled" and r["outcome"].endswith("_tre")) or (
                r["family"]=="C" and r["cohort"]=="LHSCPD" and r["outcome"]=="pineal_tre"):
            print(r["key"],"delta %.5f t %.4f raw %.6g adjusted %.6g"%(r["delta"],r["t"],r["p_raw"],r["p_holm"]))

if __name__=="__main__":main()
