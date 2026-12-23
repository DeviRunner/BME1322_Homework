"""Offline paired analysis of original acquisition vs native Agent output.
Requires Python 3 and NumPy. The analysis never uses a person's label or mask for planning.
Use --write for initial export. No argument verifies, without modifying saved scores.
"""
from pathlib import Path
import csv,sys,numpy as np
D=Path(__file__).resolve().parent
GROUPS=[('NFBS',125,8),('SNSX',20,32),('IXI',40,8)]
def read(name):
    with (D/(name+'.csv')).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def export(name,rows):
    path=D/(name+'.csv')
    if '--write' in sys.argv:
        with path.open('w',encoding='utf-8-sig',newline='')as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    prev=read(name);assert len(rows)==len(prev)
    for a,b in zip(prev,rows):
        assert list(a)==list(b)
        for k,v in b.items():
            if isinstance(v,str):assert a[k]==v
            else:np.testing.assert_allclose(float(a[k]),v,atol=2e-8,rtol=1e-8)
def cohort(g,mask=False):
    grids={(r['person'],r['method']):r for r in read('grids') if r['cohort']==g}
    pts=[r for r in read('points')if r['cohort']==g and (g!='NFBS' or (int(r['point'])==1)==mask)]
    ids=sorted({r['person']for r in pts})
    keys=sorted({(int(r['point']),r['name'])for r in pts})
    p={(r['person'],int(r['point'])):r for r in pts}
    assert len(ids)*len(keys)==len(pts)==len(p)
    for i in ids:
        assert all(p[i,k]['name']==s for k,s in keys)
    out=[]
    for m in ('acquired','gui'):
        xy=np.array([[[p[i,q][m+'_x_mm'],p[i,q][m+'_y_mm']]for q,s in keys]for i in ids],float)
        wh=np.array([[grids[i,m]['width_mm'],grids[i,m]['height_mm']] for i in ids],float)
        assert (wh>0).all()
        # Never remove or truncate a projection at the edge of a frame.
        assert np.isfinite(xy).all()
        if m=='gui':assert np.allclose(wh,220.)
        uv=50+xy*[100,-100]/wh[:,None,:]
        out.append((xy,uv,wh))
    return out,[s for k,s in keys]
def dist(x):
    return np.sqrt(2*np.sum(x.var(axis=0,ddof=1))/x.shape[1])
def manual(x):
    i,j=np.triu_indices(len(x),k=1)
    return np.sqrt(((x[i]-x[j])**2).sum(-1).mean())
def paired_bootstrap(x,y,seed):
    n,k=x.shape[:2]
    rng=np.random.default_rng(seed)
    def metric(v,w):
        z=(v-v.mean(axis=0)).reshape(n,-1)
        sums=w@(z*z).sum(axis=1)-((w@z)**2).sum(axis=1)/n
        return np.sqrt(np.maximum(0,sums)*(2/(k*(n-1))))
    diff=[]
    for _ in range(10):
        w=rng.multinomial(n,np.ones(n)/n,size=2000).astype(float)
        diff.append(metric(y,w)-metric(x,w))
    return np.percentile(np.concatenate(diff),[2.5,97.5])
def swap(x,y,seed):
    # Labels switch for all landmarks of one person together. The pair sum does
    # not depend on a switch, so the D^2 difference is linear in each sign.
    n,k=x.shape[:2]
    coeff=((x+y-(x+y).mean(axis=0))*(y-x)).sum(axis=(1,2))*(2./(k*(n-1)))
    test=dist(y)**2-dist(x)**2
    np.testing.assert_allclose(coeff.sum(),test,atol=1e-10)
    flips=np.random.default_rng(103).integers(0,2,size=n).astype(bool)
    a=x.copy();b=y.copy();a[flips]=y[flips];b[flips]=x[flips]
    np.testing.assert_allclose(np.dot(1-2*flips.astype(int),coeff),manual(b)**2-manual(a)**2,atol=1e-10)
    eps=max(1e-11,1e-10*abs(test));threshold=abs(test)-eps
    if n<=20:
        def halves(z):
            t=(np.arange(1<<len(z))[:,None]>>np.arange(len(z)))&1
            return (t*2-1)@z
        q=halves(coeff[:n//2])[:,None]+halves(coeff[n//2:])
        return float((abs(q)>=threshold).sum()/q.size),q.size
    rng=np.random.default_rng(seed)
    count=0
    for _ in range(100):
        signs=2*rng.integers(0,2,size=(2000,n),dtype=np.int8)-1
        count+=int(np.count_nonzero(abs(signs@coeff)>=threshold))
    return (count+1)/200001,200000
def holm(rows):
    prev=0.
    for j,r in enumerate(sorted(rows,key=lambda d:d['p_raw'])):
        prev=min(1.,max(prev,(len(rows)-j)*r['p_raw']))
        r['p_holm']=prev
def analyze():
    points=[];result=[];physical=[]
    for ix,(g,n,k) in enumerate(GROUPS):
        [(a,u,w),(b,v,z)],names=cohort(g)
        assert u.shape==v.shape==(n,k,2) and len(names)==k
        # The distance calculation is checked against all unique subject pairs.
        for x in [a,b,u,v]:np.testing.assert_allclose(manual(x),dist(x),atol=1.e-10)
        ctr=lambda x:x-x.mean(axis=1,keepdims=True)
        equal=50+b*[100,-100]/w[:,None,:]
        lo,hi=paired_bootstrap(u,v,91220+ix)
        raw,num=swap(u,v,91320+ix)
        result.append(dict(cohort=g,n=n,targets=k,original_width_mm=w[:,0].mean(),agent_width_mm=z[:,0].mean(),
            original_pp=dist(u),agent_pp=dist(v),delta_pp=dist(v)-dist(u),change_percent=100*(dist(v)/dist(u)-1),
            low_pp=lo,high_pp=hi,raw_mm=dist(a),agent_mm=dist(b),equal_size_pp=dist(equal),
            demeaned_original_pp=dist(ctr(u)),demeaned_agent_pp=dist(ctr(v)),
            demeaned_original_mm=dist(ctr(a)),demeaned_agent_mm=dist(ctr(b)),
            leave_one_out_min=min(dist(np.delete(v,i,0))-dist(np.delete(u,i,0)) for i in range(n)),
            leave_one_out_max=max(dist(np.delete(v,i,0))-dist(np.delete(u,i,0)) for i in range(n)),
            boot_seed=91220+ix,swap_seed=91320+ix,permutations=num,p_raw=raw))
        for j,label in enumerate(names):
            vals=[dist(x[:,j:j+1])for x in [u,v,a,b]]
            points.append(dict(cohort=g,reference=label,n=n,original_pp=vals[0],agent_pp=vals[1],delta_pp=vals[1]-vals[0],original_mm=vals[2],agent_mm=vals[3]))
        j=['NFBS','IXI','SNSX'].index(g)
        if g=='NFBS':[(a,u,w),(b,v,z)],_=cohort(g,mask=True)
        for x in [a,b,u,v]:np.testing.assert_allclose(manual(x),dist(x),atol=1.e-10)
        lo,hi=paired_bootstrap(a,b,735021+j)
        raw,num=swap(a,b,735121+j)
        loo=[dist(np.delete(b,i,axis=0))-dist(np.delete(a,i,axis=0)) for i in range(n)]
        warnings=sum(int(r['review'])for r in read('grids')if r['cohort']==g and r['method']=='gui')
        clipped=sum(int(r['clipped_xyz'])for r in read('grids')if r['cohort']==g and r['method']=='gui')
        physical.append(dict(cohort=g,view='sagittal',n_people=n,n_targets=a.shape[1],acquired_D_mm=dist(a),gui_D_mm=dist(b),
            change_mm=dist(b)-dist(a),relative_pct=100*(dist(b)/dist(a)-1),low_mm=lo,high_mm=hi,min_loo_mm=min(loo),
            max_loo_mm=max(loo),p_raw=raw,swaps=num,procedure='exact' if n<=20 else 'Monte Carlo + 1',
            acquired_D_pp=dist(u),matched_D_pp=dist(50+b*[100,-100]/w[:,None,:]),gui_D_pp=dist(v),
            boot_seed=735021+j,swap_seed=735121+j,warning_n=warnings,clipped_xyz_n=clipped))
    holm(result);holm(physical)
    export('relative',result);export('relative_by_point',points);export('frames',physical)
    for d in result:
        print(d['cohort'],{k:round(float(d[k]),7)for k in ['original_pp','agent_pp','delta_pp','change_percent','low_pp','high_pp','p_raw','p_holm','equal_size_pp','demeaned_original_pp','demeaned_agent_pp','leave_one_out_min','leave_one_out_max']})
    print('PASS 185 people, 1960 internal paired points, 125 mask centroids. Physical and relative scores checked separately.')
if __name__=='__main__':analyze()
