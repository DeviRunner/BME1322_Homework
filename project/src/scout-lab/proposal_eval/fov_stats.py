"""Standalone: python fov_stats.py [--out <directory>]. Needs NumPy and SciPy."""
from pathlib import Path
from collections import Counter
import csv,hashlib,json,argparse
import numpy as np
from scipy.stats import ttest_rel,t as student_t,binomtest

BASE=Path(__file__).resolve().parent
SRC=BASE/'out' if (BASE/'out/fov.csv').exists() else BASE
ROLES={'nfbs':125,'lhstest':20,'snsx':20}
VIEWS=['axial','sagittal']
METHODS=['gui','standard','fixed','adaptive','fixed_after','checked']
EDGES=['left','right','top','bottom']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(f):
    with f.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def write(f,rows):
    with f.open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
def vec(group,k):return np.array([float(r[k]) for r in group])
def values(g,cols):return np.stack([vec(g,k) for k in cols],axis=1)
def check(g,pre):
    a=values(g,[pre+k for k in EDGES])
    assert np.allclose(np.mean(abs(a-5),axis=1),vec(g,pre+'mae'))
    assert np.all((a.min(axis=1)<0)==vec(g,pre+'cut'))
    assert np.all((a.max(axis=1)>10)==vec(g,pre+'wide'))
    assert np.all((~np.any((a<0)|(a>10),axis=1))==vec(g,pre+'all4'))
    assert np.all(vec(g,pre+'success')+vec(g,pre+'incorrect')==vec(g,'release'))
def brief(g,pre):
    def total(k):return int(vec(g,k).sum())
    x=vec(g,pre+'mae')
    q1,m,q3=np.percentile(x,[25,50,75]) if len(x) else [None]*3
    return dict(n=len(x),median=m,q1=q1,q3=q3,iqr=q3-q1 if len(x) else None,
        mean=x.mean() if len(x) else None,sd=x.std(ddof=1) if len(x)>1 else None,
        **{k:total(pre+k) for k in ['cut','wide','all4','joint','success','incorrect']},
        **{k:total(k) for k in ['release','review','retry','used_retry','failure','geom','ref_review','edge_source']},
        angle_median=np.median(vec(g,'angle')) if len(x) else None,plane_median=np.median(vec(g,'plane')) if len(x) else None,
        width_median=np.median(vec(g,'width')) if len(x) else None,height_median=np.median(vec(g,'height')) if len(x) else None)
def holm(c,key):
    best=0.
    for j,v in enumerate(sorted(c,key=lambda r:r[key])):
        best=max(best,min(1.,(len(c)-j)*v[key]));v[key+'_holm']=best
def pair(a,b,ids):
    x=vec(a,'mae');y=vec(b,'mae')
    assert [r['id'] for r in a]==[r['id'] for r in b]
    d=x-y;se=d.std(ddof=1)/np.sqrt(len(d));h=student_t.ppf(.975,len(d)-1)*se
    t=ttest_rel(x,y)
    def sample(t):
        l,m,u=np.percentile(t,[25,50,75],axis=-1)
        return m,u-l
    m1,i1=sample(x);m0,i0=sample(y)
    m1b,i1b=sample(x[ids]);m0b,i0b=sample(y[ids])
    ml,mu=np.percentile(m1b-m0b,[2.5,97.5]);il,iu=np.percentile(i1b-i0b,[2.5,97.5])
    out=dict(n=len(x),mean_diff=d.mean(),mean_lo=d.mean()-h,mean_hi=d.mean()+h,t=t.statistic,df=len(d)-1,p=t.pvalue,
         median_diff=m1-m0,median_lo=ml,median_hi=mu,iqr_diff=i1-i0,iqr_lo=il,iqr_hi=iu,
         mae_smaller=int(sum(d<0)),mae_larger=int(sum(d>0)),mae_tie=int(sum(d==0)))
    for k in ['cut','all4']:
        z=vec(a,k)-vec(b,k)
        new=int(sum(z>0));lost=int(sum(z<0))
        out[k+'_only_a']=new;out[k+'_only_b']=lost
        out[k+'_p']=float(binomtest(new,new+lost).pvalue) if new+lost else 1.
    out['observed_criterion']=int((m1<m0) and (i1<i0) and (vec(a,'cut').sum()<=vec(b,'cut').sum()))
    return out
def repeat(g):
    assert [int(x['pose']) for x in g]==[1,2,3]
    c=values(g,['cx','cy','cz']);n=values(g,['nx','ny','nz'])
    n=n/np.linalg.norm(n,axis=1,keepdims=True)
    wh=values(g,['width','height'])
    dif=np.column_stack((np.linalg.norm(c[1:]-c[0],axis=1),np.rad2deg(np.arccos(
         np.clip(abs(n[1:]@n[0]),0.,1.))),abs(wh[1:]-wh[0])))
    a=vec(g,'release')
    return dict(id=g[0]['id'],missing_poses=int(3-a.sum()),missing_pairs=int(2-a[0]*(a[1]+a[2])),
        **dict(zip(['centre','turn','w_delta','h_delta'],dif.mean(0))))
def summarize_repeat(b):
    out=dict(n=len(b),participants_any_review=int(np.count_nonzero(vec(b,'missing_poses'))),
        missing_poses=int(vec(b,'missing_poses').sum()),missing_pairs=int(vec(b,'missing_pairs').sum()))
    for k in ['centre','turn','w_delta','h_delta']:
        v=vec(b,k)
        for a,x in zip(['p25','median','p75','p95'],np.percentile(v,[25,50,75,95])):out[k+'_'+a]=x
    return out
def main(out):
    out.mkdir(exist_ok=True,parents=True)
    score=SRC/'fov.csv'
    assert sha(score)==json.loads((SRC/'score_seal.json').read_text(encoding='utf8'))['file']
    data=read(score);assert len(data)==5940
    assert len({(x['packet'],x['view'],x['method']) for x in data})==5940
    summaries=[];repeated=[];reps=[];edges=[];tests=[];states=[];sensitivity=[]
    rng=np.random.default_rng(12472)
    for role,n in ROLES.items():
        ids=rng.integers(0,n,size=(10000,n))
        for view in VIEWS:
            groups={}
            for method in METHODS:
                domain=dict(role=role,view=view,method=method)
                g=sorted([x for x in data if all(x[k]==v for k,v in domain.items())],key=lambda a:(a['id'],a['pose']))
                assert len(g)==3*n and len({r['id'] for r in g})==n
                b=[dict(**domain,**repeat(g[j:j+3])) for j in range(0,len(g),3)]
                repeated.extend(b)
                for sub,h in [('all',b),('released_all_3',[z for z in b if z['missing_poses']==0])]:
                    reps.append(dict(**domain,subset=sub,**(summarize_repeat(h) if h else {'n':0})))
                f=groups[method]=g[::3]
                assert all(x['pose']=='1' for x in f)
                for flag,count in Counter(q for x in f for q in x['flags'].split('|') if q).items():
                    states.append(dict(**domain,flag=flag,n=count))
                for kind,pre in [('mask',''),('box','box_')]:
                    check(g,pre)
                    for sub,h in [('all',f),('released',[z for z in f if z['release']=='1'])]:
                        summaries.append(dict(**domain,measure=kind,subset=sub,**brief(h,pre)))
                    for i in range(3):
                        sensitivity.append(dict(**domain,pose=i+1,measure=kind,**brief(g[i::3],pre)))
                    for e in EDGES:
                        values_=vec(f,pre+e)
                        edges.append(dict(**domain,measure=kind,edge=e,n=n,median=np.median(values_),
                            mean=values_.mean(),mean_error=np.mean(abs(values_-5)),p25=np.percentile(values_,25),
                            p75=np.percentile(values_,75),cut=int(sum(values_<0)),wide=int(sum(values_>10))))
            if role=='nfbs':
                for a in ['adaptive','checked']:
                    tests.append(dict(view=view,a=a,b='fixed',**pair(groups[a],groups['fixed'],ids)))
    for k in ['p','cut_p','all4_p']:holm(tests,k)
    write(out/'fov_summary.csv',summaries);write(out/'fov_paired_tests.csv',tests)
    write(out/'repeat.csv',repeated);write(out/'repeat_summary.csv',reps)
    write(out/'fov_edges.csv',edges);write(out/'fov_flags.csv',states)
    write(out/'by_pose.csv',sensitivity)
    for s in tests:print(s['view'],s['a'],' '.join(f'{k}={s[k]:.6g}' for k in ['mean_diff','median_diff','iqr_diff','p_holm','cut_p_holm','all4_p_holm','observed_criterion']))
    print('rows',len(data),'summaries',len(summaries),'repeated',len(repeated))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=SRC)
    main(p.parse_args().out)
