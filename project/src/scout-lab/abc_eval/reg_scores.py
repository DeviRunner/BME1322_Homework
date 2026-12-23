"""Reference agreement and ground-truth relative motion are different estimands. Never report C-vs-C error as accuracy."""
from .protocol import METHODS,FROZEN,GUARD,verify,pred,VERSIONS,packet
from . import ROOT,OUT,MAN,load,save,sha,verify_files,sign
from .motion import movement,count,params
from .cohorts import records,label
from .stats import csvfile,report,paired
from geometry import Stack,compare,require_rigid,relative_rotation,points
from estimator import MID
from .engine import compare_seed
import numpy as np

DST=OUT/'registration'
BASES={b:Stack.from_plan(load(ROOT/f'plans/whole-{b}.json')) for b in VERSIONS}
GEO=('rot_deg','anchor_mm','angle_deg','normal_offset_mm','center_mm','inplane_deg','corner_rms_mm','layer_rms_mm','pass',
     'cc_angle_deg','cc_normal_offset_mm','cc_center_mm','cc_corner_rms_mm','cc_pass')
EQUIV=('movement_deg','movement_origin_mm','movement_anchor_mm','movement_center_mm','movement_corner_rms_mm','movement_angle_deg','movement_normal_offset_mm')
COMMON=('failed','review','seconds')
def M(o):return require_rigid(o['scanner_from_atlas']) if o['status']=='ok' else None
def equiv(t,zero,actual):
    d={}
    a,b=M(t),M(zero)
    if a is not None and b is not None:
        effect=a@np.linalg.inv(b)
        d['movement_deg']=relative_rotation(effect,actual)
        d['movement_origin_mm']=float(np.linalg.norm(effect[:3,3]-actual[:3,3]))
        d['movement_anchor_mm']=float(np.linalg.norm(points(a,MID)-points(actual@b,MID)))
        err=compare(BASES['acpc'].transform(a),BASES['acpc'].transform(actual@b))
        for k in ('angle_deg','center_mm','normal_offset_mm','corner_rms_mm'):d['movement_'+k]=err[k]
    return d
def agreement(a,b):
    if a is None or b is None:return {'pass':0,'cc_pass':0}
    rot,shift=compare_seed(a,b)
    r=dict(rot_deg=rot,anchor_mm=shift)
    for basis,prefix in zip(VERSIONS,('',"cc_")):
        s=BASES[basis]
        err=compare(s.transform(a),s.transform(b))
        r.update({prefix+k:v for k,v in err.items()})
        r[prefix+'pass']=int(err['angle_deg']<=5. and err['normal_offset_mm']<=3.)
    return r
def common(r,t):
    p=params(movement('reg',r['id'],t))
    return dict(id=r['id'],scan=label(r),site=r['site'],field_T=r['field_T'],contrast=r['contrast'],trial=t,
                tx_mm=p['translation_ras_mm'][0],ty_mm=p['translation_ras_mm'][1],tz_mm=p['translation_ras_mm'][2],
                move_norm_mm=p['translation_norm_mm'],move_deg=p['rotation_deg'])
def results():
    rows=[];scouts=[];motion={};poses=[]
    for r in records('reg'):
        key=label(r);seq={m:load(pred(key,m))['results'] for m in METHODS}
        for t in range(count('reg')+1):
            actual=movement('reg',r['id'],t);p=common(r,t)
            motion.setdefault(r['id'],{})[str(t)]=params(actual)
            scouts.append(dict(**p,packet=packet('reg',key,t).relative_to(ROOT).as_posix(),sha=sha(packet('reg',key,t))))
            assert abs(p['move_deg'])<10. and max(abs(actual[:3,3]))<10.
            ref=seq['C'][t];C=M(ref)
            e=equiv(ref,seq['C'][0],actual)
            unstable=bool(C is None or e.get('movement_deg',100.)>5 or e.get('movement_anchor_mm',100.)>5 or
                          ref.get('diagnostics',{}).get('flags'))
            for m in METHODS:
                a=seq[m][t];P=M(a)
                meta=a.get('diagnostics',{})
                z=dict(**p,method=m,failed=int(P is None),ref_flag=int(unstable),review=int(meta.get('review',True)),
                       seconds=a['seconds'],flags='|'.join(meta.get('flags',[])),route=meta.get('contrast_route',''),
                       reason=a.get('reason',''))
                if P is not None:
                    poses.append(dict(**p,method=m,**{f'm{i}{j}':P[i,j] for i in range(4) for j in range(4)}))
                if t==0:continue
                z.update(equiv(a,seq[m][0],actual))
                if m!='C':z.update(agreement(P,C))
                if m=='B' and P is not None:
                    seed=require_rigid(meta['initial_cnn'])
                    z.update({'init_'+k:v for k,v in agreement(seed,C).items()})
                rows.append(z)
    return rows,scouts,motion,poses
def partitions(rows):
    allw=[r for r in rows if r['contrast']!='T1map']
    yield "weighted",allw
    yield "reference_stable",[r for r in allw if r['ref_flag']==0]
    for c in ('T1','T2','PD','T1map'):
        yield c,[r for r in rows if r['contrast']==c]
    for f in (1.5,3,7):
        subs=[r for r in allw if r['field_T']==f]
        yield f"{f}T",subs
        for c in ('T1','T2','PD'):
            sub=[r for r in subs if r['contrast']==c]
            if sub:yield f"{f}T_{c}",sub
    for s in ('Guys','IOP','HH','LEI'):yield s,[r for r in allw if r['site']==s]
    for t in (1,2,3):
        yield 'angle'+str(t),[r for r in allw if r['trial']==t]
        yield 'shift'+str(t),[r for r in allw if 10.*(t-1)/3<=max(abs(r[k]) for k in ('tx_mm','ty_mm','tz_mm'))<10.*t/3]
def summarize(rows):
    out={};lines=[]
    for g,subset in partitions(rows):
        if not subset:continue
        part=dict(people=len({r['id'] for r in subset}),volumes=len({r['scan'] for r in subset}),n=len(subset)//3,
                  ref_flag=sum(r['ref_flag'] for r in subset if r['method']=='C'),methods={})
        for m in METHODS:
            data=[r for r in subset if r['method']==m]
            s=report(data,COMMON+EQUIV+(() if m=='C' else GEO))
            if m=='B':s.update(report(data,('init_rot_deg','init_anchor_mm','init_angle_deg','init_normal_offset_mm')))
            part['methods'][m]=s
        part['B-A']=paired(subset,GEO+EQUIV,('A','B'))
        for w in ('A','B'):part['C-'+w]=paired(subset,EQUIV,(w,'C'))
        for m,stats in {**part['methods'],**{k:part[k] for k in ('B-A','C-A','C-B')}}.items():
            for k,v in stats.items():
                ci=v["ci"] or [None,None]
                lines.append(dict(group=g,method=m,metric=k,people=v['n'],draws=part['n'],mean=v['mean'],
                              median=v['median'],p90=v['p90'],lo=ci[0],hi=ci[1]))
        out[g]=part
    return out,lines
def main():
    verify();guard=load(GUARD);assert guard['protocol']==sha(FROZEN)
    verify_files(guard['files'])
    rows,scouts,motions,poses=results()
    assert len(rows)==152*3*3 and len(scouts)==608 and len(motions)==58
    stats,lines=summarize(rows)
    assert stats['weighted']['n']==390 and stats['T1map']['n']==66
    save(DST/'motion.json',motions);save(DST/'summary.json',stats)
    for f,x in [('trials',rows),('packets',scouts),('estimates',poses),('metrics',lines)]:csvfile(DST/(f+'.csv'),x)
    save(MAN/'registration_results.json',dict(protocol=sha(FROZEN),predictions=sha(GUARD),
         files=sign([DST/n for n in ('trials.csv','packets.csv','estimates.csv','metrics.csv','motion.json','summary.json')])),True)
    for g in ('weighted','reference_stable','T1','T2','PD','T1map'):
        print(g,stats[g]['n'],'flags',stats[g]['ref_flag'])
        for m,s in stats[g]['methods'].items():
            print(m,*(str(k)+'='+'%.3f'%s[k]['mean'] for k in ('rot_deg','anchor_mm','angle_deg','normal_offset_mm','pass','movement_deg','movement_origin_mm') if k in s and s[k]['n']))
if __name__=='__main__':main()
