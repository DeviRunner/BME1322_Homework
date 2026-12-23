"""Cross-check every reported test and reconstruct the four overview endpoints from raw evaluation rows if available."""
import hashlib,csv,json,math,statistics
from collections import defaultdict
from pathlib import Path
import mpmath as mp
import numpy as np
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.weightstats import DescrStatsW

HERE=Path(__file__).resolve().parent
DATA=HERE.parent/'plots'/'data'
RESULTS=HERE/'results'
ORIG=HERE.parent/'results'
def csvread(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def jsonread(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def ok(x,y,abs_tol=1e-10):assert math.isclose(x,y,rel_tol=1e-9,abs_tol=abs_tol),(x,y)
def raw_checks(data):
    digest=jsonread(DATA/'verification.json')['sources_sha256']
    for name,h in digest.items():assert hashlib.sha256((ORIG/name).read_bytes()).hexdigest()==h
    definitions=[
       ('reg/all/pass','registration/trials.csv','pass',390,"AB"),
       ('reg_repeat/all/corner_rms_mm','registration/repeatability.csv','corner_rms_mm',390,"ABC"),
       ('plan/UNC/band_rel_pct','planning/trials.csv','band_rel_pct',300,"ABC"),
       ('stability/poses/symmetric_offset_mm','repeat_plan/pairs.csv','symmetric_offset_mm',300,"ABC")]
    tally=0
    for key,file,k,n,methods in definitions:
        keep=defaultdict(list)
        matched=defaultdict(set)
        for r in csvread(ORIG/file):
            if r['method'] not in methods:continue
            if k in ('pass','corner_rms_mm'):
                if r['contrast']=='T1map':continue
            elif r['study']!='UNC' or r.get('trial')=='0':continue
            ident=tuple(r.get(k) for k in ('id','scan','task','trial','pose_pair'))
            assert r['method'] not in matched[ident]
            matched[ident].add(r['method'])
            if k=='pass':
                correct=int(float(r['angle_deg'])<=5 and float(r['normal_offset_mm'])<=3)
                assert correct==int(r[k])
            if k=='band_rel_pct':
                inside=float(r['band_fraction_pct'])*int(r['label_voxels'])/100
                ok(inside,round(inside))
                ok(float(r[k]),100*round(inside)/int(r['ideal_5mm_voxels']))
            keep[r['method'],r['id']].append(float(r[k]))
        assert len(matched)==n and all(set(methods)==ms for ms in matched.values())
        for (m,s),x in keep.items():
            ok(statistics.mean(x)*(100 if k=='pass' else 1),data[key,m][s])
            tally+=1
    return tally
def main():
    mp.mp.dps=50
    stats=jsonread(RESULTS/'comparisons.json')
    data=defaultdict(dict)
    for r in csvread(DATA/'observations.csv'):
        k='/'.join(r[z] for z in ['domain','group','metric'])
        data[k,r['method']][r['sample']]=float(r['value'])
    report={}
    if (ORIG/'registration'/'trials.csv').is_file():report['matched_raw_subject_means']=raw_checks(data)
    test=[r for r in stats if r['status']=='tested']
    diffs=[]
    for r in test:
        a=data[r['series'],r['first']]
        b=data[r['series'],r['second']]
        assert a.keys()==b.keys()
        y=[a[s]-b[s] for s in sorted(a)]
        w=DescrStatsW(y)
        stat,p,df=w.ttest_mean()
        ok(r['t'],stat)
        ok(r['p_raw'],p,1e-50)
        ok(r['df'],df)
        ci=w.tconfint_mean()
        ok(r['lower95'],ci[0])
        ok(r['upper95'],ci[1])
        tt=statistics.mean(y)*math.sqrt(len(y))/statistics.stdev(y)
        df=len(y)-1
        p2=float(mp.betainc(mp.mpf(df)/2,mp.mpf('0.5'),0,mp.mpf(df)/(df+tt**2),regularized=True))
        ok(p2,r['p_raw'],1.e-50)
        diffs.append(abs(p2-r['p_raw']))
    for g in ('overview','supplement','all'):
        tt=[r for r in test if r['holm_family']==g or g=='all']
        adj=multipletests([r['p_raw'] for r in tt],alpha=.05,method='holm')[1]
        for x,r in zip(adj,tt):ok(x,r['p_holm_all' if g=='all' else 'p_holm'],1.e-50)
    assert all(r['p_raw'] is None and r['p_holm'] is None for r in stats if r['status']!='tested')
    # Recompute AC-PC sign flips using integer polynomial coefficients (no simulation).
    d=[round((data['reg/all/pass','B'][i]-v)*9/100) for i,v in data['reg/all/pass','A'].items()]
    coeff=[1]
    for weight in map(abs,d):
        coeff=[x+y for x,y in zip(coeff+[0]*weight,[0]*weight+coeff)]
    tot=sum(map(abs,d))
    prob=sum(c for i,c in enumerate(coeff) if abs(2*i-tot)>=abs(sum(d)))/2**len(d)
    ok(prob,stats[0]['p_flip_exact'])
    report.update(verified_t_tests=len(test),verified_holm_families=['overview','supplement','all'],max_p_absolute_error=max(diffs),
        exact_ACPC_sign_flip=prob,descriptive_contrasts_without_p=len(stats)-len(test))
    print(report)
    (RESULTS/'audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
