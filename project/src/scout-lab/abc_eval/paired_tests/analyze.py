"""Post-hoc, two-sided paired t tests of the participant-level MRI plot data."""
from collections import defaultdict
from pathlib import Path
import csv, hashlib, json, math, sys
import numpy as np
from scipy.stats import ttest_rel, t as student, binomtest

HOME=Path(__file__).resolve().parent
DATA=HOME.parent/'plots'/'data'
OUT=HOME/'results'
OVERVIEW=(
    'reg/all/pass',
    'reg_repeat/all/corner_rms_mm',
    'plan/UNC/band_rel_pct',
    'stability/poses/symmetric_offset_mm',
)
PAIRS=('B-A','C-A','C-B')
TOL=1e-8
MIN_PEOPLE=5
def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,o):
    p.write_text(json.dumps(o,ensure_ascii=False,indent=1,allow_nan=False)+'\n',encoding='utf-8')
def table(p,rows):
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def paired_input():
    obs=defaultdict(lambda:defaultdict(dict))
    with (DATA/'observations.csv').open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            k='/'.join(row[x] for x in ('domain','group','metric'))
            m=row['method']
            identifier=row['sample']
            if identifier in obs[k][m]:raise ValueError('Duplicate observation')
            obs[k][m][identifier]=float(row['value'])
    reference=read(DATA/'series.json')
    assert set(obs)==set(reference)
    for key in obs:
        r=reference[key]
        subjects=sorted(obs[key]['A'])
        assert len(subjects)==r['unit_count']
        assert set(obs[key])==set(r['methods'])
        assert r['unit_kind']=='session' or r['people']==len(subjects)
        for m,values in obs[key].items():
            assert set(values)==set(subjects)
            x=np.array([values[s] for s in subjects],dtype=float)
            assert np.all(np.isfinite(x)) and np.array_equal(x,r['methods'][m]['v'])
    return obs,reference
def exact_flip(d,rate):
    """Two-sided random sign reassignments of the unstudentized mean, counting ties."""
    z=np.array(d,dtype=float)
    z=z[np.abs(z)>TOL]
    if not len(z):return None
    if rate:
        # All reported pass rates are averages of 3 or 9 equally weighted binary outcomes.
        ints=np.rint(z*9/100).astype(int)
        if np.allclose(100.*ints/9,z,atol=TOL,rtol=0):
            counts={0:1}
            for w in abs(ints).tolist():
                updated=defaultdict(int)
                for s,ct in counts.items():
                    updated[s+w]+=ct
                    updated[s-w]+=ct
                counts=updated
            cutoff=abs(int(ints.sum()))
            assert sum(counts.values())==2**len(z)
            return sum(n for k,n in counts.items() if abs(k)>=cutoff)/2**len(z)
    if len(z)>16:return None
    sums=np.zeros(1)
    for v in z:sums=np.concatenate([sums+v,sums-v])
    return float((np.abs(sums)>=abs(z.sum())-1.e-10).mean())
def run_pair(key,pair,obs,g):
    m1,m0=pair.split('-')
    people=g['people']
    session=g['unit_kind']=='session'
    ids=sorted(obs[m0])
    a=np.array([obs[m1][s] for s in ids])
    b=np.array([obs[m0][s] for s in ids])
    d=a-b
    assert np.allclose(d,g['paired'][pair]['v'],rtol=0,atol=1.e-11)
    # For the single-volunteer series only the within-volunteer mean is descriptive.
    positive=int(np.sum(d>TOL))
    negative=int(np.sum(d<-TOL))
    ties=len(d)-positive-negative
    r=dict(series=key,domain=g['domain'],group=g['group'],metric=g['metric'],
       units='pp' if g['unit']=='%' else g['unit'],contrast=pair,
       people=people,observations=len(ids),observation_type=g['unit_kind'],
       first=m1,second=m0,mean_first=float(a.mean()),mean_second=float(b.mean()),delta=float(d.mean()),
       lower95=None,upper95=None,t=None,df=None,p_raw=None,p_holm=None,holm_family='overview' if key in OVERVIEW else 'supplement',
       family_size=None,p_holm_all=None,sd_delta=None,se_delta=None,cohen_dz=None,
       n_positive=None if session else positive,n_negative=None if session else negative,n_tied=None if session else ties,
       p_sign_exact=None,p_flip_exact=None,status='tested')
    if session:
        r['status']='repeated_sessions_one_person'
        return r
    if people<MIN_PEOPLE:
        r['status']='descriptive_small_n'
        return r
    if np.ptp(d)<TOL:
        r['status']='zero_variance'
        return r
    assert len(ids)==people and np.all(np.isfinite(d))
    test=ttest_rel(a,b,alternative='two-sided',nan_policy='raise')
    ci=test.confidence_interval(confidence_level=.95)
    df=people-1
    sd=float(np.std(d,ddof=1))
    se=sd/math.sqrt(people)
    t=float(d.mean()/se)
    half=float(student.ppf(.975,df)*se)
    assert math.isclose(t,test.statistic,rel_tol=1.e-10,abs_tol=1.e-10)
    assert int(test.df)==df
    assert np.allclose(ci,[d.mean()-half,d.mean()+half],rtol=1.e-10,atol=1.e-10)
    raw=float(test.pvalue)
    assert 0<raw<=1 and math.isclose(raw,2*student.sf(abs(t),df),rel_tol=1.e-10)
    r.update(lower95=float(ci.low),upper95=float(ci.high),df=df,t=t,p_raw=raw,
             sd_delta=sd,se_delta=se,cohen_dz=float(d.mean()/sd),
             p_sign_exact=float(binomtest(positive,positive+negative,p=.5,alternative='two-sided').pvalue)
               if positive+negative else None,
             p_flip_exact=exact_flip(d,g['metric'].endswith('pass')))
    return r
def adjust(rows,col):
    tested=sorted([r for r in rows if r['status']=='tested'],key=lambda r:r['p_raw'])
    m=len(tested)
    largest=0.
    for i,r in enumerate(tested):
        largest=max(largest,(m-i)*r['p_raw'])
        r[col]=min(1.,largest)
        if col=='p_holm':r['family_size']=m
        assert r['p_raw']<=r[col]<=1.
    return m
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    obs,ref=paired_input()
    rows=[]
    ordered=list(OVERVIEW)+[k for k in ref if k not in OVERVIEW]
    for key in ordered:
        for pair in PAIRS:
            if pair in ref[key]['paired']:rows.append(run_pair(key,pair,obs[key],ref[key]))
    main=[r for r in rows if r['holm_family']=='overview']
    secondary=[r for r in rows if r['holm_family']=='supplement']
    sizes=[adjust(rr,'p_holm') for rr in [main,secondary]]
    assert sizes[0]==len(main)==10
    n=adjust(rows,'p_holm_all')
    assert n==sum(sizes)
    table(OUT/'overview.csv',main)
    table(OUT/'all_comparisons.csv',rows)
    dump(OUT/'comparisons.json',rows)
    report=dict(source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [DATA/'observations.csv',DATA/'series.json']},
      groups=len(ref),contrasts=len(rows),holm_overview=sizes[0],holm_supplement=sizes[1],
      status={s:sum(r['status']==s for r in rows) for s in sorted(set(r['status'] for r in rows))},
      alpha=.05,alternative='two-sided',correction='Holm, two exploratory families; all tested contrasts in p_holm_all',
      minimum_independent_people=MIN_PEOPLE,near_zero_tolerance=TOL)
    dump(OUT/'analysis.json',report)
    print(report['status'],sizes)
    for r in main:
        print(r['series'],r['contrast'],f"n={r['people']}, Δ={r['delta']:+.5f} [{r['lower95']:+.5f},{r['upper95']:+.5f}], t={r['t']:+.4f}, p={r['p_raw']:.7g}, Holm={r['p_holm']:.7g}, dz={r['cohen_dz']:.3f}, flip={r['p_flip_exact']}")
if __name__=='__main__':main()
