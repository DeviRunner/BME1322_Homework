"""Select a millimetre calibration using only development scans (no NFBS or AFID evaluation data)."""
import time,sys
from pathlib import Path
from functools import lru_cache
import numpy as np
from .acquire import roster,grid,LOC,DATA,OUT,path,sha,load,save
from .box_geometry import AT_FRAME,reference,projected,centre_size
from .fit_scout import template

@lru_cache(None)
def signatures():return load(OUT/'fit_seal.json')
def read_features(k):
    p=LOC/'fit'/(k+'.json')
    assert sha(p)==signatures()['records'][k]
    x=load(p)
    b=load(path(k))
    return x,b
def train_examples():
    t0=time.time();out=[]
    for i,r in enumerate([x for x in roster() if x['role'] in ('train','valid')],1):
        ref=reference(r)
        for t in r['trials']:
            k=t['packet'];x,b=read_features(k)
            T=np.asarray(t['M']);M=np.asarray(b['M'])@AT_FRAME
            Y=projected(ref['hull'],np.linalg.solve(M,T@ref['V']),np.eye(3))
            center,width=centre_size(Y)
            out.append(dict(split=r['role'],id=r['id'],pose=t['pose'],key=k,tgt=np.r_[center,width],
                 features=x['first']['features'] if x['first'] is not None else None))
        if i%20==0:print('dev masks',i,round(time.time()-t0,2),flush=True)
    assert len(out)==354
    return out
def fit(X,Y,d,alpha):
    avg=X[:,:d].mean(0);s=X[:,:d].std(0).clip(.25)
    U=(X[:,:d]-avg)/s
    y=Y.mean(0)
    A=np.linalg.solve((U.T@U+alpha*np.eye(d)),U.T@(Y-y))
    return dict(d=d,avg=avg,std=s,coeff=A,mean=y,alpha=alpha)
def apply(X,r):
    if r['d']==0:return X[...,:6]
    if r['d']==-1:return X[...,:6]+np.array(r['intercept'])
    return ((X[...,:r['d']]-r['avg'])/r['std'])@r['coeff']+np.array(r['mean'])
def estimate(info,r):
    T=template()
    if info is None:return np.r_[T['mean_centre'],T['sizes']]
    a=apply(np.array(info['features']),r)
    return np.r_[np.clip(a[:3],T['mean_centre']-24,T['mean_centre']+24),
                 np.clip(a[3:],T['sizes']*T['lo'],T['sizes']*T['hi'])]
def select(a):
    train=[r for r in a if r['split']=='train' and r['features'] is not None]
    valid=[r for r in a if r['split']=='valid']
    assert len({r['id'] for r in train})==92 and len(valid)==78
    X=np.stack([r['features'] for r in train])
    Y=np.stack([r['tgt'] for r in train])
    candidates=[dict(d=0),dict(d=-1,intercept=np.median(Y-X[:,:6],axis=0))]
    for n in [6,12,18,20]:
        for reg in [3.,30.,100.,300.]:candidates.append(fit(X,Y,n,reg))
    def score(item):
        errors=[];sizes=[]
        for v in valid:
            p=estimate(dict(features=v['features']) if v['features'] is not None else None,item)
            c=p[:3]-v['tgt'][:3];d=(p[3:]-v['tgt'][3:])/2
            y=np.stack((d-c,d+c))
            errors.append(np.mean(np.abs(y[:,[0,1,1,2]])))
            sizes.append(p[3:])
        return dict(d=item['d'],alpha=item.get('alpha',0),mean_mae=float(np.mean(errors)),
            median_mae=float(np.median(errors)),sds=np.std(sizes,axis=0))
    scores=list(map(score,candidates));i=min(range(len(candidates)),key=lambda k:scores[k]['mean_mae'])
    print('train',X.shape,'validation',len(valid),'calibration selection',[(s['d'],s['alpha'],round(s['mean_mae'],3)) for s in scores],flush=True)
    print('winner',i,flush=True)
    return dict(model=candidates[i],validation=scores,choice=i,people=[92,26],
                fixed=template()['sizes'],centre=template()['mean_centre'],
                goal='Minimise pooled mean absolute edge error for direct mask projections in the two views on 26 validation subjects only.')
def secondary(bundle):
    # The original proposal's 20/20 retrospective recalibration. Only the
    # prescribed nominal extents change between this analysis and the external one.
    rows=[r for r in roster() if r['role']=='lhsdev']
    assert len(rows)==20
    box=np.array([reference(r)['box'] for r in rows])
    return dict(centre=np.median(box.mean(1),0),fixed=np.median(box[:,1]-box[:,0],0),
                ids=[r['id'] for r in rows],role='Retrospective LHSCPD 20:20. Only training medians replace the generic fixed box and set size scale.')
def main():
    d=DATA/'dev_measures.json'
    if not d.exists():save(d,train_examples(),True)
    v=select(load(d))
    v.update(secondary=secondary(v),source=sha(__file__),inputs=sha(d),fit=sha(OUT/'fit_seal.json'))
    save(DATA/'calibration.json',v,True)
if __name__=='__main__':main()
