"""Post-seal endpoints. A shown illustration, an annotated structure, and an acquired stack answer distinct questions."""
from collections import Counter,defaultdict
import numpy as np,math
from . import OUT,MAN,load,save,sha,verify_files,sign
from .plan_protocol import DIR,LOCK,GUARD,ROSTER,PROMPTS,checked
from .plan_runner import casepath,key
from .plan_agent import PLAN_METHODS
from .motion import movement,params
from .planning_data import label_volume,roi,real_plane
from .panels import INDEX
from .stats import csvfile,describe,paired,report
from geometry import Stack,angle,points
from targeting.agent import stack_from_export
from targeting.score_roi import inclusion

DST=OUT/'planning'
LABEL=('band_rel_pct','slice_rel_pct','coverage_pct','selected_fraction_pct','band_fraction_pct',
       'target_to_selected_mm','target_to_stack_mm','target_depth_mm','opt_band_shift_mm','hit_pct')
PAPER=('paper_rms_mm','paper_center_mm','paper_angle_deg','paper_5mm_pct','paper_fov_pct','paper_points')
REAL=('actual_angle_deg','actual_mid_offset_mm','actual_stack_offset_mm','actual_center_mm','actual_center_inside_pct',
      'layers_in_actual_pct','actual_plane_at_mid_mm')
BEHAVIOR=('moved_pct','search_apply_pct','search_any_visible_pct','change_layer_pct','shift_preview_mm','shift_stack_mm','review_pct','failure_pct')
CP=('id','scan','task','trial')

def panels(ed=False):
    allrows=dict(load(INDEX)['panels'])
    if ed:
        from .ed_roi import reference
        allrows['ed_sa']=reference()
    return allrows
def center(st):return st.centers()[st.preview-1]
def bestband(z,width):
    # Each candidate band starts on a reference point. This finds the exact maximum.
    i=np.arange(len(z))
    right=np.searchsorted(z,z+width+1.e-7,side='right')
    count=right-i
    maximum=int(count.max())
    win=i[count==maximum]
    # Whole interval of valid window centers. Handles a broad or flat maximum.
    return maximum,z[right[win]-1]-width/2.,z[win]+width/2.
def refbands(st,xyz):
    origin=xyz.mean(axis=0);raw=(xyz-origin)@st.n;z=np.sort(raw)
    return dict(origin=origin,normal=st.n,band=bestband(z,5.),single=bestband(z,st.thickness))
def support(st,xyz):
    a=(xyz-st.center)@np.column_stack((st.u,st.v,st.n))
    transverse=(abs(a[:,0])<=st.fov[0]/2+1.e-7)&(abs(a[:,1])<=st.fov[1]/2+1.e-7)
    full=transverse&(np.abs(a[:,2])<=st.count*st.thickness*.5+1.e-7)
    return transverse,full
def labels(st,xyz,bands):
    assert st.gap==0 and np.allclose(st.n,bands['normal'])
    area,_=inclusion(st,xyz);spot=int(area[st.preview-1]);total=len(xyz)
    p=center(st);mean=bands['origin'];rel=float((p-mean)@st.n)
    _,fov=support(st,xyz);band=fov&(np.abs((xyz-p)@st.n)<=2.5+1.e-8)
    best,lo,hi=bands['band']
    dist=float(np.min(np.maximum(0.,np.maximum(lo-rel,rel-hi))))
    focus=int(band.sum());single=bands['single'][0]
    assert focus<=best and spot<=single and abs(int(area.sum())-int(fov.sum()))<=max(1,total*.001)
    return dict(band_rel_pct=100.*focus/best,slice_rel_pct=100.*spot/single,coverage_pct=100.*int(area.sum())/total,
         selected_fraction_pct=100.*spot/total,band_fraction_pct=100.*focus/total,
         target_to_selected_mm=abs(rel),target_to_stack_mm=float(np.linalg.norm(st.center-mean)),
         target_depth_mm=abs(float((st.center-mean)@st.n)),opt_band_shift_mm=dist,
         hit_pct=100.*(spot>0),label_voxels=total,selected_voxels=spot,ideal_5mm_voxels=best)
def paper(st,xyz,reference):
    plane=reference['plane']
    origin=np.asarray(plane['position_native']);n=np.asarray(plane['normal_native'])
    depth=(xyz-origin)@n
    subset=abs(depth)<=1.+1.e-6
    count=int(np.sum(subset))
    if not count:subset=np.ones(len(depth),bool)
    x=xyz[subset]-depth[subset,None]*n
    d=(x-center(st))@st.n
    _,inside=support(st,x)
    return dict(paper_panel=reference['key'],paper_doi=reference['doi'],paper_layer0=plane['index_0'],
          paper_rms_mm=float(np.sqrt(np.mean(d*d))),paper_center_mm=float(abs(d.mean())),
          paper_angle_deg=angle(st.n,n,True),paper_5mm_pct=100.*float((inside&(abs(d)<=2.5)).mean()),
          paper_fov_pct=100.*float(inside.mean()),paper_points=count,
          paper_uses_projection=int(not count),image_correlation=reference['best']['score'])
def actual(st,r):
    f=real_plane(r);n=f['normal_native'];p=f['position_native']
    corners=np.linalg.inv(f['grid_to_native'])
    vox=points(corners,st.centers());inside=((vox>=-.5)&(vox<=np.asarray(f['shape'])-.5)).all(axis=1)
    delta=center(st)-p
    return dict(actual_angle_deg=angle(st.n,n,True),actual_mid_offset_mm=abs(float(delta@n)),
          actual_stack_offset_mm=abs(float((st.center-p)@n)),actual_center_mm=float(np.linalg.norm(st.center-p)),
          actual_plane_at_mid_mm=abs(float(delta@st.n)),actual_center_inside_pct=100.*float(inside[st.preview-1]),
          layers_in_actual_pct=100.*float(inside.mean()),acquired_count=int(f['shape'][2]),acquired_pitch_mm=f['pitch_mm'])
def behavior(m,st,a,ev,firstflags):
    moved=float(np.linalg.norm(center(st)-center(a)))
    shift=float(np.linalg.norm(st.center-a.center))
    search=m=='C'
    return dict(moved_pct=100.*(moved>1.e-5),search_apply_pct=100.*float(search and ev['applied']),
       search_any_visible_pct=100.*float(search and any(p['observed_planes']>=2 for p in ev['parts'])),
       change_layer_pct=100.*float(st.preview!=a.preview),shift_preview_mm=moved,shift_stack_mm=shift,
       review_pct=100.*bool(firstflags or (search and ev['flags'])),failure_pct=0.,
       reg_flags='|'.join(firstflags),search_flags='|'.join(ev['flags']) if search else '',
       search_hits='|'.join(str(p['observed_planes']) for p in ev['parts']) if search else '',
       accepted_parts=sum(not p['flags'] for p in ev['parts']) if search else 0)
def shape(st):
    xyz=center(st)
    return dict(preview=st.preview,count=st.count,thickness_mm=st.thickness,fov_u_mm=st.fov[0],fov_v_mm=st.fov[1],
        **{f'{field}_{axis}':a[i] for field,a in [('native_selected',xyz),('native_stack',st.center),('native_normal',st.n)] for i,axis in enumerate('RAS')})
def rows_for(r,refs):
    rows=[]
    entries=[load(casepath(r['scan'],t)) for t in range(4)]
    masks=label_volume(r) if 'mask' in r else None
    for task in r['tasks']:
        ref=refs.get((r['scan'],task))
        xyz=roi(r,masks,task) if masks is not None else None
        for t,obj in enumerate(entries):
            M=movement('plan',key(r),t);cond=params(M)
            common=dict(id=r['id'],scan=r['scan'],study=r['study'],kind=r['kind'],field_T=r['field_T'],
               contrast=r['contrast'],trial=t,task=task,move_deg=cond['rotation_deg'],
               **{f'move_{q}_mm':cond['translation_ras_mm'][j] for j,q in enumerate('RAS')})
            if 'error' in obj:
                for m in PLAN_METHODS:rows.append(dict(**common,method=m,failure_pct=100.,reason=obj['error']))
                continue
            pred=obj['plans'][task]
            assert pred['views']==3
            plans={m:stack_from_export(v).transform(np.linalg.inv(M)) for m,v in pred['plans'].items()}
            base=plans['A']
            bands=refbands(base,xyz) if xyz is not None else None
            for m in PLAN_METHODS:
                s=plans[m]
                out=dict(**common,method=m,**shape(s),**behavior(m,s,base,pred['search'],pred['flags']))
                if xyz is not None:
                    out.update(labels(s,xyz,bands))
                    if ref is not None:out.update(paper(s,xyz,ref))
                else:out.update(actual(s,r))
                rows.append(out)
            if xyz is not None:
                assert rows[-3]['coverage_pct']==rows[-2]['coverage_pct']
                assert rows[-3]['ideal_5mm_voxels']==rows[-1]['ideal_5mm_voxels']
                if not pred['search']['applied']:
                    assert abs(rows[-3]['band_rel_pct']-rows[-1]['band_rel_pct'])<1.e-7
            if ref is not None:
                assert np.ptp([k['paper_angle_deg'] for k in rows[-3:]])<.0001
            if xyz is None:
                assert np.ptp([k['actual_angle_deg'] for k in rows[-3:]])<.0001
    return rows
def collapse(rows,keys):
    # Paper tasks on the same panel share the same subject and view.
    subs=defaultdict(list)
    for r in rows:subs[r['id'],r['paper_panel'],r['method']].append(r)
    values=[]
    for (i,k,m),group in subs.items():
        values.append(dict(id=i,method=m,panel=k,**{l:float(np.mean([r[l] for r in group])) for l in keys}))
    return values
def table(group,keys,kind='mask'):
    summary=dict(people=len({r['id'] for r in group}),scans=len({r['scan'] for r in group}),
          scenarios=len(group)//3,failed=sum(r['failure_pct']>0 for r in group)//3,methods={})
    if kind=='paper':
        data=collapse(group,keys);pk=('id','panel')
        summary['panels']=len(data)//3
    else:data=group;pk=CP
    for m in PLAN_METHODS:
        ss=[r for r in data if r['method']==m]
        if kind=='paper':
            stats={}
            for k,t in report(ss,keys).items():t['ci']=None;stats[k]=t
        elif kind=='acquired':
            # Forty sessions from just one volunteer. Describe sessions, no population CI.
            stats={}
            for k in keys:
                tmp=defaultdict(list)
                for r in ss:
                    if k in r:tmp[r['scan']].append(r[k])
                vals=[float(np.mean(v)) for v in tmp.values()]
                stats[k]=dict(n=len(tmp),mean=float(np.mean(vals)),median=float(np.median(vals)),p90=float(np.percentile(vals,90)),
                              sd=float(np.std(vals,ddof=1)),ci=None)
        else:stats=report(ss,keys)
        summary['methods'][m]=stats
    for a,b in [('A','B'),('A','C'),('B','C')]:
        z=paired(data,keys,(a,b),pair_keys=pk)
        if kind in ('paper','acquired'):
            for v in z.values():v['ci']=None
        summary[b+'-'+a]=z
    return summary
def summarize(rows):
    out={}
    for s in sorted({r['study'] for r in rows}):
        group=[r for r in rows if r['study']==s]
        for u in (True,False):
            part=[r for r in group if bool(r['trial'])==u]
            if s=='HE':
                out["HE_stress" if u else "HE"]=table(part,REAL+BEHAVIOR,"acquired")
            else:
                out[s if u else s+'_identity']=table(part,LABEL+BEHAVIOR)
                if u:
                    for k in sorted({r["task"] for r in part}):
                        out[s+'/'+k]=table([r for r in part if r["task"]==k],LABEL+BEHAVIOR)
                    if s=='UNC':
                        for f in (3,7):out[s+'/'+str(f)+'T']=table([r for r in part if r['field_T']==f],LABEL+BEHAVIOR)
    for stress in (True,False):
        group=[r for r in rows if 'paper_panel' in r and bool(r['trial'])==stress]
        tag="paper" if stress else "paper_identity"
        out[tag]=table(group,PAPER+BEHAVIOR,"paper")
        for k in sorted({r['paper_panel'] for r in group}):
            out[tag+'/'+k]=table([r for r in group if r['paper_panel']==k],PAPER+BEHAVIOR,'paper')
    return out
def main():
    checked()
    guard=load(GUARD)
    assert guard['protocol']==sha(LOCK)
    verify_files(guard['files']);roster=load(ROSTER)['rows']
    specs=panels(any(r['study']=='ED' for r in roster))
    by_task={(s['volume'],k):s for s in specs.values() if s['used'] for k in s['tasks']}
    rows=[]
    for j,r in enumerate(roster):
        rows.extend(rows_for(r,by_task))
        if (j+1)%10==0:print('Scored',j+1,flush=True)
    assert len(rows)==sum(len(r['tasks'])*4*3 for r in roster)
    matches=[r for r in rows if 'paper_panel' in r]
    assert len(matches)==len(by_task)*12
    out=summarize(rows)
    save(DST/'summary.json',out)
    save(DST/'references.json',specs)
    csvfile(DST/'trials.csv',rows);csvfile(DST/'paper.csv',matches)
    csvfile(DST/'acquired.csv',[r for r in rows if r['study']=='HE'])
    csvfile(DST/'target.csv',[r for r in rows if r['study']!='HE'])
    flat=[]
    for g,v in out.items():
        methods=dict(**v['methods'],**{k:v[k] for k in ('B-A','C-A','C-B')})
        for m,a in methods.items():
            for k,e in a.items():
                ci=e.get('ci') or [None,None]
                flat.append(dict(group=g,method=m,endpoint=k,people=v['people'],scans=v['scans'],scenarios=v['scenarios'],
                   mean=e['mean'],median=e['median'],p90=e['p90'],lo=ci[0],hi=ci[1]))
    csvfile(DST/'metrics.csv',flat)
    save(MAN/'planning_results.json',dict(protocol=sha(LOCK),outputs=sha(GUARD),
            files=sign([DST/z for z in ('trials.csv','metrics.csv','cohort.csv','paper.csv','acquired.csv','target.csv',
                                      'references.json','summary.json')])),True)
    print(len(rows),'predictions',len(matches),'paper matches')
    for g in ('paper','UNC','THA','ED','HE'):
        if g not in out:continue
        print(g,out[g]['people'],out[g]['scenarios'])
        for m in PLAN_METHODS:
            s=out[g]['methods'][m]
            print(m,*(str(k)+'='+'%.2f'%s[k]['mean'] for k in ('paper_rms_mm','paper_center_mm','paper_angle_deg','paper_5mm_pct',
                'band_rel_pct','coverage_pct','search_apply_pct','actual_angle_deg','actual_mid_offset_mm') if k in s and s[k]['n']))
if __name__=='__main__':main()
