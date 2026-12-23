"""Build and cross-check plot data. Inputs are read only. Run this file from the full evaluation tree."""
from pathlib import Path
from collections import defaultdict
import csv, hashlib, json
import numpy as np

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'results'
DATA=HERE/'data'
SOURCES={}
PLOTS={}
CHECKS=[]
VALUES=[]
STATS=[]
def src(stem):
    path=SOURCE/stem
    SOURCES[stem]=hashlib.sha256(path.read_bytes()).hexdigest()
    return path
def records(stem):
    with src(stem+'.csv').open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def read(stem):
    return json.loads(src(stem+'.json').read_text(encoding='utf-8-sig'))
def writecsv(name,rows):
    with (DATA/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def save(name,x):
    (DATA/name).write_text(json.dumps(x,ensure_ascii=False,allow_nan=False,indent=1)+'\n',encoding='utf-8')
def match(x,y,at):
    diff=float(np.max(np.abs(np.asarray(x)-np.asarray(y))))
    if not diff<1.e-7:raise RuntimeError(f'{at}: {x} versus {y}')
    CHECKS.append(diff)
def describe(x,do_ci):
    result=dict(mean=float(np.mean(x)),min=float(min(x)),max=float(max(x)))
    a,b,c=np.percentile(x,[25,50,75])
    result.update(q1=float(a),median=float(b),q3=float(c),low=float(x[x>=a-1.5*(c-a)].min()),high=float(x[x<=c+1.5*(c-a)].max()))
    if do_ci:
        idx=np.random.default_rng(1332).integers(0,len(x),(5000,len(x)))
        result['ci']=np.percentile(x[idx].mean(axis=1),[2.5,97.5]).tolist()
    else:result['ci']=None
    return result
def add(domain,group,rows,summary,metrics,kind='person'):
    """A slot has exactly the same row keys in all methods. Collapse panels before people."""
    sample_units=sorted({r['scan' if kind=='session' else 'id'] for r in rows})
    n_people=len({r['id'] for r in rows})
    by_m={m:[r for r in rows if r['method']==m] for m in 'ABC'}
    def identifiers(rr):
        return sorted(tuple(r.get(k,'') for k in ('id','scan','task','trial','pose_pair','paper_panel')) for r in rr)
    kk=identifiers(by_m['A'])
    assert len(kk)==len(set(kk)) and kk==identifiers(by_m['B'])==identifiers(by_m['C'])
    n=len(sample_units)
    for col,methods in metrics.items():
        key=f'{domain}/{group}/{col}'
        assert key not in PLOTS
        multi=100 if col in ('pass','cc_pass','c_pass') else 1
        unit='%' if multi==100 or col.endswith('_pct') else ('°' if col.endswith('_deg') else 'mm')
        info=dict(domain=domain,group=group,metric=col,unit=unit,people=n_people,unit_count=n,unit_kind=kind,records_per_method=len(kk))
        out=PLOTS[key]=dict(**info,methods={},paired={})
        if 'ref_flag' in rows[0]:out['reference_flags']=sum(int(r['ref_flag']) for r in by_m['A'])
        for m in methods:
            clusters=defaultdict(lambda:defaultdict(list))
            for r in by_m[m]:
                if not r[col]:raise ValueError(f'Unexpected empty field {key} {m}')
                clusters[r['scan' if kind=='session' else 'id']][r['paper_panel'] if kind=='paper' else 'all'].append(float(r[col]))
            assert set(sample_units)==set(clusters)
            x=multi*np.asarray([np.mean([np.mean(v) for v in clusters[i].values()]) for i in sample_units])
            assert np.isfinite(x).all() and x.min()>=-1e-7 and (unit!='%' or x.max()<100.00001)
            if kind=='paper':assert sum(len(v) for v in clusters.values())==summary['panels']==8
            report=summary['methods'][m][col]
            t=out['methods'][m]=describe(x,kind=='person' and n_people>=5)
            match(n,report.get('n',report.get('people')),key+' n')
            match(t['mean'],multi*report['mean'],key+' mean')
            if 'median' in report:match(t['median'],multi*report['median'],key+' median')
            if t['ci']:match(t['ci'],np.array(report['ci'])*multi,key+' ci')
            t['v']=x.tolist()
            for i,v in zip(sample_units,x):
                VALUES.append(dict(**info,method=m,sample=i,value=float(v)))
        for a,b in [('A','B'),('A','C'),('B','C')]:
            if b not in methods:continue
            pair=b+'-'+a
            x=np.array(out['methods'][b]['v'])-out['methods'][a]['v']
            stats=describe(x,kind=='person' and n_people>=5)
            report=summary.get(pair,summary.get('differences',{}).get(pair,summary['methods'].get(pair)))[col]
            match(stats['mean'],multi*report['mean'],key+' '+pair)
            if stats['ci']:match(stats['ci'],np.array(report['ci'])*multi,key+' '+pair+' ci')
            out['paired'][pair]=dict(**stats,v=x.tolist())
        for series,t in {**out['methods'],**out['paired']}.items():
            isdelta='-' in series
            ci=t['ci'] or (None,None)
            STATS.append(dict(**info,series=series,display_unit='pp' if isdelta and unit=='%' else unit,
                mean=t['mean'],median=t['median'],q1=t['q1'],q3=t['q3'],whisker_low=t['low'],whisker_high=t['high'],
                min=t['min'],max=t['max'],ci95_low=ci[0],ci95_high=ci[1]))
def select(rows,**filters):
    return [r for r in rows if all(r[k]==v for k,v in filters.items())]
def registration():
    for main in (True,False):
        stem='registration/'+('trials' if main else 'repeatability')
        data=records(stem)
        summ=read('registration/summary' if main else stem)
        base=[r for r in data if r['contrast']!='T1map']
        assert len(base)==1170 and len({r['id'] for r in base})==58
        groups={'all':base}
        for field in ['1.5','3','7']:
            groups[field+'T']=select(base,field_T=field)
        for contrast in ['T1','T2','PD','T1map']:
            groups[contrast]=select(data,contrast=contrast)
        if main:
            for field in ['1.5','3','7']:
                for c in ['T1','T2','PD']:
                    rr=select(base,field_T=field,contrast=c)
                    # The complete 7 T main group is T1w only. Keep one name for that set.
                    if rr and rr!=groups[field+'T']:groups[field+'T_'+c]=rr
            for i in '123':groups['angle'+i]=select(base,trial=i)
        for name,rr in groups.items():
            g=('weighted' if main else 'repeat') if name=='all' else name
            if main:
                add('reg',name,rr,summ[g],{'pass':'AB','cc_pass':'AB','angle_deg':'AB','normal_offset_mm':'AB',
                     'cc_angle_deg':'AB','cc_normal_offset_mm':'AB','movement_deg':'ABC','movement_origin_mm':'ABC'})
            else:add('reg_repeat',name,rr,summ[g],{'corner_rms_mm':'ABC'})
def plan():
    summ=read('planning/summary')
    data=records('planning/trials')
    moved=[r for r in data if r['trial']!='0']
    paper=[r for r in moved if r['paper_panel']]
    assert len(paper)==108 and len({r['id'] for r in paper})==3
    add('plan','paper',paper,summ['paper'],{'paper_rms_mm':'ABC','paper_angle_deg':'ABC'},'paper')
    he=select(data,study='HE',trial='0')
    assert len({r['scan'] for r in he})==40 and len({r['id'] for r in he})==1
    add('plan','HE',he,summ['HE'],{'actual_mid_offset_mm':'ABC'},'session')
    for study in ('UNC','THA','ED'):
        rr=select(moved,study=study)
        sub={'':rr}
        if study=='UNC':
            assert len(rr)==900 and sum(float(r['search_apply_pct'])>0 for r in select(rr,method='C'))==114
            for f in ['3','7']:sub['/'+f+'T']=select(rr,field_T=f)
            for task in sorted({r['task'] for r in rr}):sub['/'+task]=select(rr,task=task)
        for tag,part in sub.items():
            add('plan',study+tag,part,summ[study+tag],dict(band_rel_pct='ABC',coverage_pct='ABC',target_to_selected_mm='ABC'))
    rr=select(records('repeat_plan/pairs'),study='UNC')
    assert len(rr)==900
    other=[r for r in records('diagnostics/paired_plans') if r['trial']!='0']
    assert len(other)==450
    add('stability','poses',rr,read('repeat_plan/summary')['UNC'],
        dict(corner_rms_mm='ABC',symmetric_offset_mm='ABC',same_index_pct='ABC'))
    add('stability','fields',other,read('diagnostics/paired_plans')['moved'],
        dict(corner_rms_mm='ABC',symmetric_offset_mm='ABC',matched_index_pct='ABC'))
def extra():
    data=records('manual/trials')
    s=read('manual/summary')
    for c in ('SNSX','LHSCPD'):
        add('manual',c,select(data,cohort=c),s[c],{'pass':'ABC','c_pass':'AB'})
    data=records('crossfield/trials')
    s=read('crossfield/summary')
    for origin in ('grid','header'):
        for protocol in ('lf','lr','hr'):
            for c in ('T1','T2','FLAIR'):
                g='/'.join([origin,protocol,c])
                add('leiden',g,select(data,origin=origin,protocol=protocol,contrast=c),s[g],{'pass':'AB','cc_pass':'AB'})
def main():
    registration()
    plan()
    extra()
    DATA.mkdir(exist_ok=True,parents=True)
    save('series.json',PLOTS)
    writecsv('observations.csv',VALUES)
    writecsv('statistics.csv',STATS)
    save('verification.json',dict(sources_sha256=SOURCES,number_of_series_groups=len(PLOTS),rows=len(VALUES),
        summary_rows=len(STATS),matched_checks=len(CHECKS),max_absolute_difference=max(CHECKS),
        confidence='5000 subject bootstrap samples, seed 1332, percentile interval, suppressed for n < 5 or session series'))
    print(len(PLOTS),'groups,',len(VALUES),'values,',len(STATS),'summaries,',len(CHECKS),'checks, max error',max(CHECKS))
if __name__=='__main__':main()
