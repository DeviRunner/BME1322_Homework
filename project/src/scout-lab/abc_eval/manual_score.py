"""Read AFIDs only after all historical packets and all three predictions have been sealed.
This is a retrospective check of the full-volume comparator, not a new main test.
"""
from . import ROOT,MAN,load,save,sign,sha,verify_files
from .manual_run import verify_design,LOCK,GUARD,ROSTER,DST,key,predictions,inputs
from .motion import params,movement
from .reg_scores import M,equiv,agreement
from .stats import report,paired,csvfile
from references import acpc_transform,landmarks,metrics
from geometry import ATLAS,points,angle
import numpy as np
from collections import Counter

LKEYS=('ac_tre','pc_tre','acpc_mid_mm','ac_deg','tre32_mean','anchor_plane_mae_mm','genu_splenium_deg','genu_splenium_mid_mm')
COMMON=('failed','ref_flag','pass','angle_deg','normal_offset_mm','corner_rms_mm','movement_deg','movement_origin_mm')+LKEYS
AGAINST=('c_pass','c_angle_deg','c_normal_offset_mm','c_pass_manual_miss','c_miss_manual_pass','discrepancy','c_vs_manual_delta')
def measured(rows):
    events=[];caseinfo=[];matrices=[];refinfo={}
    atlas=landmarks(ATLAS/'afids.fcsv')
    for r in rows:
        f=ROOT/r['reference']
        assert sha(f)==r['label_sha']
        manual=landmarks(f)
        assert manual.shape==(32,3) and np.all(np.isfinite(manual))
        vox=points(np.linalg.inv(r['affine']),manual)
        assert np.all(vox>=-.5) and np.all(vox<np.array(r['shape'])-.5)
        frame=acpc_transform(manual)
        refinfo[r['id']]=dict(native_frame=frame,afids_ras=manual,motion={})
        pred=load(predictions(r))['results']
        for t,path in enumerate(inputs(r)):
            T=movement('reg',key(r),t)
            par=params(T)
            assert par['rotation_deg']<10 and np.max(abs(T[:3,3]))<10
            actual=points(T,manual)
            ref=acpc_transform(actual)
            np.testing.assert_allclose(ref,T@frame,atol=1e-6)
            refinfo[r['id']]['motion'][str(t)]=par
            info=dict(id=r['id'],cohort=r['cohort'],field_T=r['field_T'],scan=key(r),trial=t,move_deg=par['rotation_deg'],
               tx_mm=T[0,3],ty_mm=T[1,3],tz_mm=T[2,3])
            caseinfo.append(dict(**info,sha=sha(path)))
            C=M(pred['C'][t])
            ce=equiv(pred['C'][t],pred['C'][0],T)
            flag=bool(C is None or ce.get('movement_deg',100.)>5 or ce.get('movement_anchor_mm',100.)>5 or
                      pred['C'][t].get('diagnostics',{}).get('flags'))
            for m in 'ABC':
                o=pred[m][t]
                a=M(o)
                if a is not None:
                    matrices.append(dict(**info,method=m,**{f'm{i}{j}':a[i,j] for i in range(4) for j in range(4)}))
                if t==0:continue
                z=dict(**info,method=m,failed=int(a is None),ref_flag=int(flag),reason=o.get('reason',''))
                z.update(equiv(o,pred[m][0],T))
                z.update({k:v for k,v in agreement(a,ref).items() if not k.startswith('cc_')})
                if a is not None:
                    lab=metrics(a,actual,ref)
                    z.update({k:lab[k] for k in LKEYS if k in lab})
                    x=points(a,atlas[18:20]);y=actual[18:20]
                    z['genu_splenium_deg']=angle(x[0]-x[1],y[0]-y[1])
                    z['genu_splenium_mid_mm']=float(np.linalg.norm(x.mean(0)-y.mean(0)))
                if m!='C':
                    g=agreement(a,C)
                    z.update({'c_'+s:v for s,v in g.items() if s in ('pass','angle_deg','normal_offset_mm')})
                    z.update(c_pass_manual_miss=int(g['pass'] and not z['pass']),c_miss_manual_pass=int(not g['pass'] and z['pass']),
                       discrepancy=int(g['pass']!=z['pass']),c_vs_manual_delta=g['pass']-z['pass'])
                events.append(z)
    assert len(events)==540 and len(caseinfo)==240
    return events,caseinfo,matrices,dict(atlas_afids=atlas,cases=refinfo)
def group(rr):
    g=dict(people=len({x['id'] for x in rr}),n=len(rr)//3,methods={},counts={})
    for m in 'ABC':
        seq=[r for r in rr if r['method']==m]
        g['methods'][m]=report(seq,COMMON+(() if m=='C' else AGAINST))
        g['counts'][m]={k:sum(r[k] for r in seq) for k in ('pass','ref_flag','failed')+
                (() if m=='C' else ('c_pass','c_pass_manual_miss','c_miss_manual_pass','discrepancy'))}
    for a,b in ('AB','AC','BC'):
        g[b+'-'+a]=paired(rr,COMMON+ (AGAINST if b=='B' else ()),(a,b))
    return g
def main():
    verify_design()
    guard=load(GUARD)
    assert guard['protocol']==sha(LOCK)
    verify_files(guard['files'])
    events,caseinfo,matrices,refs=measured(load(ROSTER))
    result={};flat=[]
    for cohort in ('SNSX','LHSCPD'):
        rr=[r for r in events if r['cohort']==cohort]
        for suffix,flag in [('',None),('/stable',0),('/flagged',1)]:
            sel=[a for a in rr if flag is None or a['ref_flag']==flag]
            if not sel:continue
            name=cohort+suffix
            result[name]=g=group(sel)
            for m,vals in {**g['methods'],**{k:g[k] for k in ('B-A','C-A','C-B')}}.items():
                for key0,val in vals.items():
                    lo,hi=val['ci'] or (None,None)
                    flat.append(dict(group=name,method=m,metric=key0,people=val['n'],draws=g['n'],mean=val['mean'],
                          median=val['median'],p90=val['p90'],lo=lo,hi=hi))
            print(name,'n',g['n'],'flags',g['counts']['C']['ref_flag'],'manual pass',*[g['counts'][m]['pass'] for m in 'ABC'],
                  'vs C',*[g['counts'][m]['c_pass'] for m in 'AB'],'discordant',*[g['counts'][m]['discrepancy'] for m in 'AB'])
    for stem,rows in [('trials',events),('estimates',matrices),('metrics',flat),('inputs',caseinfo)]:
        csvfile(DST/(stem+'.csv'),rows)
    save(DST/'summary.json',result)
    save(DST/'reference.json',refs)
    files=[DST/k for k in ('trials.csv','estimates.csv','metrics.csv','inputs.csv','summary.json','reference.json')]
    save(MAN/'manual_results.json',dict(guard=sha(GUARD),protocol=sha(LOCK),files=sign(files)),True)
if __name__=='__main__':main()
