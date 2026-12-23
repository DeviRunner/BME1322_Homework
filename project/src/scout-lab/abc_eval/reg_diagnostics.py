"""Exploratory robust summaries of existing predictions. No change to thresholds or weights used for the main analysis."""
from collections import Counter
import numpy as np
from . import MAN,HERE,OUT,load,save,sha,sign,verify_files
from .render import csvrows
from .stats import csvfile,report,one_vote,paired,describe
from .protocol import verify,GUARD

DST=OUT/'diagnostics'
METRICS=('pass','angle_deg','normal_offset_mm','rot_deg','anchor_mm','corner_rms_mm','movement_deg','movement_origin_mm','cc_pass','review')
def summary(data):
    pair=paired(data,METRICS,('A','B'))
    return dict(people=len(set(r['id'] for r in data)),n=len(data)//2,
     methods={m:report([r for r in data if r['method']==m],METRICS) for m in 'AB'},delta=pair)
def stages(data):
    by=[r for r in data if r['method']=='B']
    keys=('pass','rot_deg','anchor_mm','angle_deg','normal_offset_mm')
    diffs=[]
    for r in by:
        diffs.extend([dict(id=r['id'],scan=r['scan'],trial=r['trial'],method=what,
                      **{k:r[prefix+k] for k in keys}) for what,prefix in (('init','init_'),('final',''))])
    return dict(initial=report(diffs[::2],keys),refined=report(diffs[1::2],keys),delta=paired(diffs,keys,('init','final')),
         routing=dict(Counter(r['contrast']+'-'+r['route'] for r in by)))
def main():
    verify()
    verify_files(load(MAN/'registration_results.json')['files'])
    verify_files(load(GUARD)['files'])
    data=csvrows(OUT/'registration/trials.csv')
    for r in data:
        for k,v in list(r.items()):
            if k not in ('scan','id','method','route','site','contrast','flags','reason'):
                r[k]=None if v=='' else float(v)
    contrast=[r for r in data if r['method'] in 'AB']
    weighted=[r for r in contrast if r['contrast']!='T1map']
    assert len(weighted)==780
    groups={'weighted':weighted,'T1map':[r for r in contrast if r['contrast']=='T1map']}
    for c in ('T1','T2','PD'):groups[c]=[r for r in weighted if r['contrast']==c]
    for f in (1.5,3,7):groups[str(f)+'T']=[r for r in weighted if r['field_T']==f]
    grouped={g:stages(v) for g,v in groups.items()}
    settings={'primary':weighted,'euclidean_below_10':[r for r in weighted if r['move_norm_mm']<10],
              'euclidean_at_least_10':[r for r in weighted if r['move_norm_mm']>=10],
              'stable_C':[r for r in weighted if not r['ref_flag']],
              'flagged_C':[r for r in weighted if r['ref_flag']]}
    for a,t in ((3,2),(7,5)):
        settings[f'bound_{a}deg_{t}mm']=[dict(r,**{'pass':float(not r['failed'] and r['angle_deg']<=a and r['normal_offset_mm']<=t)}) for r in weighted]
    sensitivity={g:summary(v) for g,v in settings.items()}
    main=load(OUT/'registration/summary.json')['weighted']
    assert sensitivity['primary']['delta']['pass']==main['B-A']['pass']
    persons=[]
    for i in sorted(set(r['id'] for r in weighted)):
        s=[r for r in weighted if r['id']==i]
        row=dict(id=i,site=s[0]['site'],field_T=s[0]['field_T'],n=len(s)//2)
        for k in METRICS:
            for m in 'AB':
                row[m+'_'+k]=one_vote([r for r in s if r['method']==m],k)[i]
            row['B_minus_A_'+k]=row['B_'+k]-row['A_'+k]
        persons.append(row)
    assert len(persons)==58
    freq={}
    for m in 'AB':
        sub=[r for r in weighted if r['method']==m]
        freq[m]=dict(n=len(sub),flags=dict(Counter(k for r in sub for k in r['flags'].split('|') if k)),
                  review=int(sum(r['review'] for r in sub)),pass_review=int(sum(r['review']*r['pass'] for r in sub)),
                  miss_no_review=int(sum(not r['review'] and not r['pass'] for r in sub)))
    csvfile(DST/'individuals.csv',persons)
    save(DST/'registration.json',dict(sensitivity=sensitivity,cnn=grouped,quality=freq,
          note='Exploration only. n is a count of paired poses. Estimates first average within a participant. No flags removed in the primary result.'))
    save(DST/'reg_evidence.json',dict(protocol="Post hoc, no fitting or model choice.",results=sha(MAN/'registration_results.json'),
             files=sign([__file__,DST/'individuals.csv',DST/'registration.json'])))
    for k,v in sensitivity.items():
        print(k,v['people'],v['n'],[round(v['methods'][m]['pass']['mean']*100,1) for m in 'AB'],[round(100*q,1) for q in v['delta']['pass']['ci']])
    print('initial',grouped['weighted']['initial']['pass']['mean'],'quality',freq)
if __name__=='__main__':main()
