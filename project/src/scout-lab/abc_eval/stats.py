"""Person-level descriptive summaries and paired cluster bootstrap. No independence assumption across a person's trials."""
import numpy as np,csv
from collections import defaultdict
def csvfile(path,rows,keys=None):
    path.parent.mkdir(exist_ok=True,parents=True)
    if keys is None:keys=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys)
        w.writeheader()
        for r in rows:w.writerow(r)
def one_vote(rows,key):
    by=defaultdict(list)
    for r in rows:
        val=r.get(key)
        if val is None or not np.isfinite(val):continue
        by[r['id']].append(float(val))
    return {i:float(np.mean(by[i])) for i in sorted(by)}
def describe(x):
    x=np.array(x,dtype=float)
    if not len(x):return dict(n=0,mean=None,median=None,p90=None,ci=None)
    ci=None
    if len(x)>1:
        rng=np.random.default_rng(1332)
        indices=rng.integers(0,len(x),size=(5000,len(x)))
        ci=np.percentile(np.mean(x[indices],axis=1),[2.5,97.5]).tolist()
    return dict(n=len(x),mean=float(np.mean(x)),median=float(np.median(x)),p90=float(np.percentile(x,90)),ci=ci)
def report(rows,keys):
    return {k:describe(list(one_vote(rows,k).values())) for k in keys}
def paired(rows,keys,methods,pair_keys=('id','scan','trial'),method_key="method"):
    m0,m1=methods
    def subset(m):
        rr=[r for r in rows if r[method_key]==m]
        ans={tuple(r[k] for k in pair_keys):r for r in rr}
        assert len(rr)==len(ans)
        return ans
    a,b=subset(m0),subset(m1)
    assert set(a)==set(b)
    diffs=[]
    for i in sorted(a):
        x,y=a[i],b[i];r={'id':x['id']}
        for k in keys:
            if x.get(k) is not None and y.get(k) is not None:r[k]=float(y[k])-float(x[k])
        diffs.append(r)
    output={}
    for k in keys:
        vals=np.array(list(one_vote(diffs,k).values()))
        output[k]=dict(**describe(vals),positive=int((vals>1.e-8).sum()),negative=int((vals< -1.e-8).sum()),
                       equal=int((abs(vals)<=1.e-8).sum()))
    return output
