"""Estimate standard errors from frozen individual observations, independent of the plotting code.
Run this file before all_figures.py. Original p values and estimands stay fixed.
"""
import sys, json, itertools, collections, math, csv
from pathlib import Path
import numpy as np
from scipy.stats import sem
from drawing import R, H, DEST, ROOT, read
sys.path.insert(0, str(R))
import recompute as fov
OUT={}
def compare(x,y):
    np.testing.assert_allclose(np.asarray(x,float),np.asarray(y,float),rtol=1.5e-8,atol=1.e-10)
def add(code,est,e,n,unit,kind,source,*,seed=None,reps=None):
    assert np.isfinite(e) and e>=0 and np.isfinite(est)
    rec=dict(value=float(est),err=float(e),n=int(n),unit=unit,kind=kind,source=source,seed=seed,reps=reps)
    OUT.setdefault(code,[]).append(rec)
def addmean(code,x,unit,source):
    x=np.array(x,dtype=float)
    assert x.ndim==1 and len(x)>1
    se=float(sem(x,ddof=1))
    compare(se, math.sqrt(sum((v-x.mean())**2 for v in x)/(x.size*(x.size-1))))
    add(code,x.mean(),se,len(x),unit,'SEM',source)
def addboot(code,est,draws,n,unit,src,seed):
    assert len(draws)>=10000
    add(code,est,np.std(draws,ddof=1),n,unit,'Bootstrap SE',src,seed=seed,reps=len(draws))
def language():
    labels=['axial','sagittal','clarify','manual']
    qs=read('questions')
    assert len(qs)==40
    truth=np.asarray([labels.index(q['gold']) for q in qs])
    assert np.bincount(truth).tolist()==[10]*4
    seed=13419
    rng=np.random.default_rng(seed)
    idx=np.concatenate([rng.choice(np.flatnonzero(truth==i),(10000,10)) for i in range(4)],axis=1)
    for method in ('local','agent','sol'):
        pred=np.asarray([(labels+['other']).index(r[method]) for r in qs])
        def macro(y,z):
            return np.mean([2*((y==k)&(z==k)).sum(-1)/((y==k).sum(-1)+(z==k).sum(-1)) for k in range(4)],axis=0)
        v=macro(truth,pred);boot=macro(truth[idx],pred[idx])
        prev=next(r for r in read('language') if r['method']==method)
        compare(v,prev['macro_f1'])
        compare(np.percentile(boot,[2.5,97.5]),[prev['ci_low'],prev['ci_high']])
        addboot('02a',v,boot,len(qs),'题（四类分层）','report_v6/questions.csv',seed)
def protocols():
    raw=[r for r in read('by_prompt',H) if r['family']!='stop']
    ids=sorted(set(r['group'] for r in raw));assert len(ids)==24
    src='protocol_guides/by_prompt.csv'
    records={}
    for m in ['V1','V2','V3']:
        rows=sorted([r for r in raw if r['arm']==m],key=lambda t:(t['group'],t['lang']))
        assert [(r['group'],r['lang']) for r in rows]==list(itertools.product(ids,['en','zh']))
        x=100*np.array([int(r['correct'])for r in rows]).reshape(24,2).mean(1)
        addmean('03a',x,'组双语任务',src)
        records[m]=x
    rng=np.random.default_rng(12162026);ii=rng.integers(0,24,size=(20000,24))
    for r in read('comparisons',H):
        x=records[r['method']]-records[r['reference']]
        compare(x.mean(),r['change_pp'])
        compare(np.percentile(x[ii].mean(1),[2.5,97.5]),[r['lo'],r['hi']])
        addmean('03b',x,'组双语任务（组内配对差）',src)
def hippocampus():
    subj=read('physical_subjects',H);poses=read('physical_poses',H)
    ids=sorted({r['person']for r in subj},key=int)
    assert len(ids)==18
    for k,code,individual in [('angle_deg','04a','S04a'),('offset_mm','04b','S04b'),('pca_deg','04c',None),('coverage_pct','04d',None)]:
        mv={}
        for m in ['V1','V2','V3']:
            y=[float(r[k])for r in sorted(subj,key=lambda t:int(t['person'])) if r['arm']==m]
            rows=sorted([r for r in poses if r['arm']==m],key=lambda t:(int(t['person']),int(t['trial'])))
            assert [(r['person'],r['trial']) for r in rows]==list(itertools.product(ids,('1','2','3')))
            z=np.asarray([r[k]for r in rows],float).reshape(18,3)
            compare(y,z.mean(1));mv[m]=z
            addmean(code,y,'人（先合并三次摆位）','protocol_guides/physical_subjects.csv')
        compare(mv['V2'],mv['V3'])
        if individual:
            for diff in mv['V1']-mv['V2']:
                addmean(individual,diff,'次模拟摆位（同一人内配对）','protocol_guides/physical_poses.csv')
def paired_means():
    paired=read('paired')
    src='report_v6/paired.csv'
    for key,code,n in [('corner_rms_mm','05a',58),('pass','05b',58),('band_rel_pct','06a',10),('symmetric_offset_mm','06b',10)]:
        for m in ('AB' if key=='pass' else 'ABC'):
            rows=[t for t in paired if t['measure']==key and t['method']==m]
            assert len(rows)==len({t['person']for t in rows})==n
            addmean(code,[float(t['value'])for t in rows],'人',src)
    plan=read('planning_qc')
    for m in 'ABC':
        rows=[t for t in plan if t['method']==m]
        people=sorted(set(t['case_id']for t in rows));assert len(people)==10
        obs=[[float(r['coverage_pct'])for r in rows if r['case_id']==id]for id in people]
        assert np.asarray(obs).shape==(10,30)
        addmean('06c',np.asarray(obs).mean(1),'人（先合并 30 个场景）','report_v6/planning_qc.csv')
    for code,refs in [('T2a',[('05a',0),('05a',1),('06b',0),('06b',2)]),('T2b',[('05b',0),('05b',1),('06a',0),('06a',2)])]:
        OUT[code]=[OUT[other][i].copy() for other,i in refs]
def boot_d(x,y,seed):
    """Paired participant bootstrap. RMS distances are U-statistic transforms, not independent pairs."""
    n,k=x.shape[:2];assert x.shape==y.shape
    def setup(points):
        z=(points-points.mean(0)).reshape(n,-1)
        z2=(z*z).sum(1)
        def calc(weights):
            # Compute mean squared distance over all pairs of bootstrap slots.
            sums=weights@z2-((weights@z)**2).sum(1)/n
            return np.sqrt(np.maximum(0,sums)*(2/(k*(n-1))))
        return calc
    left,right=setup(x),setup(y)
    rng=np.random.default_rng(int(seed))
    both=[]
    for i in range(10):
        w=rng.multinomial(n,np.ones(n)/n,size=2000).astype(float)
        l,r=left(w),right(w)
        assert (l>0).all()
        if i==0:
            for j in (0,3,17):
                idx=np.repeat(np.arange(n),w[j].astype(int))
                compare(l[j],fov.manual(x[idx]));compare(r[j],fov.manual(y[idx]))
        both.append(np.stack([l,r]))
    return np.concatenate(both,axis=1)
def between():
    src='report_v6/points.csv + grids.csv'
    for g,n,k in fov.GROUPS:
        rel=next(r for r in read('relative') if r['cohort']==g)
        fr=next(r for r in read('frames') if r['cohort']==g)
        [(x,u,_),(y,v,_)],_=fov.cohort(g)
        seed=int(rel['boot_seed'])
        assert len(u)==n
        for code,xx,yy in [('07a',u,v),('07b',u-u.mean(1,keepdims=True),v-v.mean(1,keepdims=True))]:
            a,b=boot_d(xx,yy,seed)
            for z,draws in [(xx,a),(yy,b)]:
                addboot(code,fov.dist(z),draws,n,'人（同人全部点与两种方法一起抽样）',src,seed)
            if code=='07a':
                compare(np.percentile(b-a,[2.5,97.5]),[rel['low_pp'],rel['high_pp']])
                addboot('S07',100*(1-fov.dist(yy)/fov.dist(xx)),100*(1-b/a),n,'人（配对后重算降幅）',src,seed)
        if g=='NFBS':
            [(x,_,_),(y,_,_)],_=fov.cohort(g,mask=True)
            assert x.shape[1]==1
        seed=int(fr['boot_seed']);a,b=boot_d(x,y,seed)
        compare(np.percentile(b-a,[2.5,97.5]),[fr['low_mm'],fr['high_mm']])
        for z,draws in [(x,a),(y,b)]:
            addboot('08a',fov.dist(z),draws,n,'人（同人全部点与两种方法一起抽样）',src,seed)
        addboot('08b',fov.dist(x)-fov.dist(y),a-b,n,'人（配对后重算距离差）',src,seed)
        review=[100*int(r['review'])for r in read('grids')if r['method']=='gui' and r['cohort']==g]
        assert len(review)==n and sum(review)==int(fr['warning_n'])*100
        addmean('S08b',review,'人（复核为 100，未复核为 0）','report_v6/grids.csv')
def main():
    language();protocols();hippocampus();paired_means();between()
    prior=list(csv.DictReader((ROOT/'figures'/'report_vertical_p'/'values.csv').open(encoding='utf-8-sig')))
    for code,rec in OUT.items():
        rows=[x for x in prior if x['子图'].split('_')[0]==code]
        compare([x['value']for x in rec],[x['值']for x in rows])
        print(code,len(rec),rec[0]['kind'],', '.join(format(x['err'],'.5g')for x in rec[:6]))
    print('Error bars by type',collections.Counter(x['kind']for arr in OUT.values()for x in arr))
    (DEST/'uncertainty.json').write_text(json.dumps(OUT,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf-8')
if __name__=='__main__':main()
