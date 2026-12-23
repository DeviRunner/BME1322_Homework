"""Read the already frozen estimates twice: before and after B's intensity-based refinement.
No invasive rerouting, no optimisation against the published contrast and no change to any test result.
"""
from .field_view import check
from .field_runner import DST,GUARD,prediction,key
from .field_source import SOURCE,CONTRAST,ORIGINS,SETUPS
from .reg_scores import agreement,M
from .stats import csvfile,report
from .render import csvrows
from . import OUT,sha,save,sign,load
from collections import Counter
from geometry import require_rigid
import numpy as np

def main():
    check()
    table={(r['scan'],int(r['trial'])):r for r in csvrows(DST/'trials.csv') if r['method']=='B'}
    trials=[]
    for q in load(SOURCE):
        for o in ORIGINS:
            s=key(q,o)
            out=load(prediction(q,o))['results']
            for t in (1,2,3):
                res=out['B'][t]
                d=res['diagnostics']
                initial=require_rigid(d['initial_cnn'])
                c=M(out['C'][t]);final=M(res)
                assert c is not None and final is not None
                a,b=agreement(initial,c),agreement(final,c)
                z=table[s,t]
                for k in ('pass','normal_offset_mm','angle_deg','anchor_mm','rot_deg'):
                    assert abs(b[k]-float(z[k]))<1e-6
                p=np.array(d['probability'])
                assert ('T1','T2','PD')[int(np.argmax(p))]==z['route']==d['contrast_route']
                row=dict(id=q['id'],scan=s,contrast=q['contrast'],protocol=q['protocol'],origin=o,trial=t,route=z['route'],
                      maximum_probability=float(np.max(p)),review=int(z['review']),C_flag=int(z['ref_flag']),
                      t1=p[0],t2=p[1],pd=p[2])
                for k in ('pass','normal_offset_mm','angle_deg','anchor_mm','rot_deg'):
                    row.update({'init_'+k:a[k],'final_'+k:b[k],'change_'+k:b[k]-a[k]})
                for i in range(4):
                    for j in range(4):row['init_m%d%d'%(i,j)]=initial[i,j]
                trials.append(row)
    assert len(trials)==594
    report0={}
    for o in ORIGINS:
        for p in SETUPS:
            for c in CONTRAST:
                rr=[a for a in trials if a['origin']==o and a['protocol']==p and a['contrast']==c]
                assert len(rr)==33
                metrics=[k for k in rr[0] if k.startswith(('init_','final_','change_')) and not k.startswith('init_m')]
                v=report(rr,metrics+['maximum_probability','review','C_flag'])
                counts=dict(Counter(r['route'] for r in rr))
                k=o+'/'+p+'/'+c
                report0[k]=dict(n=len(rr),people=len({r['id'] for r in rr}),routes=counts,
                     means={k:x['mean'] for k,x in v.items()},ci={k:x['ci'] for k,x in v.items() if k.startswith('change_')},
                     gained=sum(r['change_pass']>0 for r in rr),lost=sum(r['change_pass']<0 for r in rr))
                if c=='T1':
                    print(k,counts,'initial/final pass',*(sum(r[t+'_pass'] for r in rr) for t in ['init','final']),
                         'angle,shift',*(round(v[t+'_'+m]['mean'],2) for t in ['init','final'] for m in ['angle_deg','normal_offset_mm']))
    root=OUT/'diagnostics'
    csvfile(root/'field_B_stages.csv',trials)
    save(root/'field_B_stages.json',report0)
    save(root/'field_B_audit.json',dict(guard=sha(GUARD),files=sign([__file__,root/'field_B_stages.csv',root/'field_B_stages.json']),
         note='Supplementary post-hoc inspection of fixed B on the paired cohort. Compares the stored initialization and final estimate to C. Route labels are model appearance categories; FLAIR is absent from the three classes. No refit or rerouting.'))
if __name__=='__main__':main()
