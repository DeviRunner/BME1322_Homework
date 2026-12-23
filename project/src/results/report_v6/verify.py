"""Check the original semantic, registration, planning and English paper results.
See verify_protocols.py for the three knowledge-base variants, bilingual prompts and scans.
Use recompute.py for sections 4.6–4.7. No network, model, API, or volumes.
"""
from collections import Counter, defaultdict
from itertools import product
from statistics import median
import json
import numpy as np
from scipy.stats import ttest_rel
from recompute import D, read

def compare(actual, reference):
    np.testing.assert_allclose(actual, np.asarray(reference, dtype=float), rtol=2e-7, atol=2e-12)

def adjusted(raw):
    p = np.asarray(raw, dtype=float)
    ix = np.argsort(p)
    out = np.zeros_like(p)
    out[ix] = np.minimum(1, np.maximum.accumulate(p[ix] * np.arange(len(p), 0, -1)))
    return out

def semantic():
    q = read('questions')
    labels = ['axial', 'sagittal', 'clarify', 'manual']
    gold = [r['gold'] for r in q]
    assert Counter(gold) == {k:10 for k in labels}
    assert len({r['id'] for r in q}) == 40
    assert sum(r['used_by_agent'] == '1' for r in q) == 27
    assert sum(r['stage'] == 'preflight' for r in q) == 13
    def f1(pred):
        tp = Counter(x for x,y in zip(pred,gold) if x==y)
        return np.mean([2*tp[k]/(10+pred.count(k)) for k in labels])
    assert {r['method'] for r in read('language')} == {'local','agent','sol'}
    for r in read('language'):
        y = [x[r['method']] for x in q]
        compare(f1(y),r['macro_f1'])
        assert sum(x==z for x,z in zip(y,gold))==int(r['correct'])
        assert sum(x in labels[:2] and z in labels[2:] for x,z in zip(y,gold))==int(r['any_false_plan'])
    family = [float(r['p']) for r in read('language_family')]
    assert len(family)==6 and len(read('language_tests'))==2
    for r in read('language_tests'):
        a = [x[r['left']] for x in q]
        b = [x[r['right']] for x in q]
        diff = [i for i in range(len(q)) if a[i]!=b[i]]
        observed = f1(a)-f1(b)
        compare(observed,r['macro_delta'])
        extreme = 0
        for flags in product([0,1], repeat=len(diff)):
            x,y=a.copy(),b.copy()
            for i,swap in zip(diff,flags):
                if swap: x[i],y[i]=y[i],x[i]
            extreme += int(abs(f1(x)-f1(y))>=abs(observed)-1e-12)
        p=extreme/(2**len(diff))
        compare([p,adjusted(family)[family.index(p)]],[r['p'],r['p_holm']])
    print('PASS 40 paired questions, 3 methods, 2 exact tests, original 6-test adjustment')

def paired():
    values=defaultdict(dict)
    for r in read('paired'):
        vec=values[r['measure'],r['method']]
        assert r['person'] not in vec
        vec[r['person']]=float(r['value'])
    def arr(key):
        return np.array([values[key][k]for k in sorted(values[key])])
    assert len(values)==len(read('bar_means'))==11
    for row in read('bar_means'):
        x=arr((row['measure'],row['method']))
        assert len(x)==int(row['n'])
        idx=np.random.default_rng(1332).integers(0,len(x),size=(5000,len(x)))
        interval = np.percentile(x[idx].mean(1),[2.5,97.5])
        compare([x.mean(),np.median(x),*interval],[row[k] for k in ('mean','median','low','high')])
    tests=read('results')
    family=read('family_344')
    assert len(tests)==10 and len(family)==344
    assert {r['series'].split('/')[1]for r in family if r['series'].startswith('manual/')}=={'SNSX'}
    compare(adjusted([r['p_raw'] for r in family]),[r['p_holm_all'] for r in family])
    pvals=[]
    for r in tests:
        ka,kb=(r['measure'],r['left']),(r['measure'],r['right'])
        assert set(values[ka])==set(values[kb])
        a,b=arr(ka),arr(kb)
        t=ttest_rel(a,b,alternative='two-sided')
        pvals.append(t.pvalue)
        compare([a.mean(),b.mean(),(a-b).mean(),*t.confidence_interval(),t.statistic,t.pvalue],
                [r[k] for k in ('left_mean','right_mean','difference','ci_low','ci_high','t','p_raw')])
        matches=[j for j in family if j['series'].split('/')[-1]==r['measure'] and
                 (j['first'],j['second'])==(r['left'],r['right']) and j['p_raw']==r['p_raw']]
        assert matches and all(j['p_holm_all']==r['p_all_source'] for j in matches)
    compare(adjusted(pvals),[r['p_holm'] for r in tests])
    a,b = (arr(('corner_rms_mm',m)) for m in 'AB')
    assert len(a)==58 and (a>b).sum()==53 and (a<b).sum()==5
    print('PASS 11 bars and intervals, 53/58 improvements, 10 paired tests, 10 and 344 adjustments')
    reg=read('registration_qc')
    assert len(reg)==390 and len({r['case_id']for r in reg})==58
    assert len({(r['case_id'],r['contrast'],r['field_T']) for r in reg})==130
    assert all((float(r['angle_deg'])<=5 and abs(float(r['normal_offset_mm']))<=3)==(r['pass']=='1') for r in reg)
    unflagged=[r for r in reg if r['review']=='0']
    assert len(unflagged)==122 and sum(r['pass']=='0'for r in unflagged)==18
    plan=read('planning_qc')
    assert len(plan)==900 and len({r['case_id']for r in plan})==10
    for m,coverage in zip('ABC',[98.29,98.29,98.30]):
        selected=[r for r in plan if r['method']==m]
        assert len({(r['case_id'],r['trial'],r['field_T'],r['task']) for r in selected})==300
        assert sum(float(r['search_apply_pct'])==100 for r in selected)==(114 if m=='C' else 0)
        assert round(np.mean([float(r['coverage_pct']) for r in selected]),2)==coverage
        compare(np.mean([float(r['band_rel_pct']) for r in selected]),arr(('band_rel_pct',m)).mean())
    grids=read('grids')
    assert Counter(r['cohort'] for r in grids)==dict(IXI=80,NFBS=250,SNSX=40)
    assert {r['view'] for r in grids}=={'sagittal'}
    for x in read('frames'):
        ppl=[r for r in grids if r['cohort']==x['cohort'] and r['method']=='gui']
        assert len(ppl)==int(x['n_people'])
        assert sum(int(r['review'])for r in ppl)==int(x['warning_n'])
        assert sum(int(r['clipped_xyz'])for r in ppl)==int(x['clipped_xyz_n'])
    assert len(read('ixi_qc'))==80 and len(read('ixi_mirror'))==320
    roster=read('ixi_sampling')
    assert len(roster)==len({r['public_id'] for r in roster})==len({r['image_sha256'] for r in roster})==40
    assert len({r['protocol_sha256'] for r in roster})==1 and {r['site'] for r in roster}=={'Guys'}
    assert all(r['original_file'].startswith(r['public_id']+'-Guys-') for r in roster)
    qc=read('ixi_qc')
    assert all(int(r['targets_in_stack'])==8 and int(r['min_edge'])>0 for r in qc)
    assert sum(int(r['review']) for r in qc if r['method']=='gui')==24
    from recompute import manual
    for k in ('raw','flip'):
        a,b=[manual(np.array([[r[j+'_'+k+'_'+u+'_mm'] for u in 'xy']for r in sorted(read('ixi_mirror'),
                  key=lambda x:(x['person'],int(x['point'])))],float).reshape(40,8,2))for j in 'ag']
        assert round(a,2)==18.28 and round(b,2)=={'raw':2.87,'flip':2.90}[k]
    pts=read('points')
    assert len(pts)==2085
    assert {q['name']for q in pts if q['cohort']=='IXI'}=={q['name']for q in pts if q['cohort']=='NFBS' and q['point']!='1'}
    assert {r['person']for r in read('ixi_qc')}=={r['person'] for r in pts if r['cohort']=='IXI'}
    for r in read('ixi_qc'):
        v=next(t for t in grids if t['person']==r['person'] and t['method']==r['method'])
        assert int(v['clipped_xyz'])==int(min(float(r[k]) for k in ('min_margin_xy_mm','min_margin_z_mm')) < -1e-4)
    print('PASS review and coverage counts, accepted searches and mask clipping')

def papers():
    rows=read('paper_trials')
    actions={r['id'][:2]:r for r in read('paper_actions')}
    assert len(actions)==len(read('paper_sources'))==6
    assert len(rows)==63 and len({r['window']for r in rows})==21 and len({r['volume'] for r in rows})==7
    planned=[r for r in rows if r['state']=='acquired']
    assert len({r['study']for r in planned})==4
    assert all(r['plane']==actions[r['study']]['api_plane']==actions[r['study']]['plane'] for r in planned)
    assert actions['NF']['api_decision']=='whole' and actions['NF']['stage']=='interpret'
    assert actions['UN']['stage']=='preflight'
    scans={r['run']:r for r in planned}
    assert len(scans)==12 and sum(r['review']=='True' for r in scans.values())==10
    assert all(r['search']=='transferred' for r in planned)
    same=[r for r in planned if r['same_plane']=='True']
    assert {r['study'] for r in same}=={'TU','CH'}
    for r in planned:
        ok=(r['same_plane']=='True' and float(r['angle_deg'])<=5 and float(r['offset_mm'])<=3 and r['center_in_fov']=='True')
        assert ok==(r['strict']=='True')
    assert Counter(r['study'] for r in planned if r['strict']=='True')=={'TU':2}
    tu=sorted([r for r in same if r['study']=='TU'],key=lambda r:r['trial'])
    assert [r['trial'] for r in tu]==['1','2','3']
    for key,nums in [('angle_deg',[4.72,5.31,1.57]),('offset_mm',[0.82,10.16,1.29])]:
        assert [round(float(r[key]),2) for r in tu]==nums
    assert round(median(float(r['angle_deg']) for r in same if r['study']=='CH'),2)==21.97
    fig=json.loads((D/'evidence'/'tullo.json').read_text(encoding='utf8'))
    assert fig['run']==tu[0]['run'] and int(tu[0]['preview'])==fig['preview']
    for k in ('angle_deg','offset_mm'): compare(fig[k],tu[0][k])
    print('PASS 6 paper prompts, 4 completed, 2 direction matches, TU 2/3 center passes')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run Python without -O')
    semantic()
    paired()
    papers()
