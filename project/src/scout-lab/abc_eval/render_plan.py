"""Locked planning result views. No measurement in this file influences inference or analysis."""
from .render import *
from . import MAN,HERE,verify_files
from .plan_scores import panels,center
from .plan_protocol import GUARD,LOCK,ROSTER,checked
from .plan_runner import casepath,key
from .protocol import packet
from .motion import movement
from .planning_data import real_plane,LABELS,label_volume
from .panels import rawcrop
from targeting.agent import stack_from_export
from geometry import Stack,unit
from estimator import load_scout
from collections import defaultdict
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor,as_completed
import time,nibabel as nib

DIR=media_root("planning")
METRIC='preview count thickness_mm fov_u_mm fov_v_mm band_rel_pct coverage_pct slice_rel_pct band_fraction_pct target_to_selected_mm target_to_stack_mm shift_preview_mm shift_stack_mm search_apply_pct search_any_visible_pct search_hits search_flags accepted_parts failure_pct reg_flags paper_angle_deg paper_rms_mm paper_center_mm paper_5mm_pct paper_fov_pct paper_points paper_uses_projection actual_angle_deg actual_mid_offset_mm actual_stack_offset_mm actual_center_mm layers_in_actual_pct acquired_count native_selected_R native_selected_A native_selected_S native_normal_R native_normal_A native_normal_S'.split()
def version():return sha(__file__)+sha(HERE/'render.py')+sha(GUARD)+sha(OUT/'diagnostics/evidence.json')
def target_mask(r,labels,k):
    if labels is None:return None
    if r['study']=='UNC':
        codes=LABELS[k]
        v=labels==codes[0]
        for j in codes[1:]:v|=labels==j
    elif r['study']=='THA':v=labels>.5
    elif r['study']=='ED':
        from .ed_roi import roi_mask
        v=roi_mask(r,labels,k)
    else:raise KeyError(k)
    return v,np.asarray(r['mask_to_native'])
def reference_view(st,plane):
    n=np.array(plane['normal_native'])
    if n@st.n<0:n=-n
    center=np.asarray(plane['position_native'])
    projected=st.center+n*((center-st.center)@n)
    up=unit(st.v-(st.v@n)*n) if abs(st.v@n)<.99 else unit(np.cross(n,st.u))
    right=unit(np.cross(up,n))
    if right@st.u<0:right=-right
    return Stack(projected,right,up,n,st.fov,1,st.thickness,1,'reference')
def view(v,F,st,lim,mask):
    img,over=recon(v,F,st,lim,pixels=182,labels=mask)
    return dict(img=image_uri(img,quality=87),mask=b64mask(over))
def acquired(row):
    p=ROOT/row['acquired']['path'];assert sha(p)==row['acquired']['sha']
    ob=nib.load(p);i=(ob.shape[2]-1)//2
    data=np.asanyarray(ob.dataobj,dtype=np.float32)
    image=data[:,:,i].T[::-1,::-1]
    return dict(img=image_uri(Image.fromarray(gray(image,window(data))).resize((278,278),Image.Resampling.LANCZOS),92),
                index_1=i+1,count=ob.shape[2])
def render(job):
    row,rr,refs,post=job
    scan=row['scan'];dest=DIR/(scan+'.json')
    if dest.exists() and load(dest)['version']==version():return
    path=ROOT/row['image']['path'];assert sha(path)==row['image']['sha']
    ob=nib.load(path);v=np.asanyarray(ob.dataobj,dtype=np.float32);lim=window(v)
    labels=label_volume(row) if 'mask' in row else None
    real=acquired(row) if row['study']=='HE' else None
    out=[]
    for k in row['tasks']:
        mask=target_mask(row,labels,k)
        for t in range(4):
            records=[r for r in rr if r['task']==k and int(r['trial'])==t]
            obj=load(casepath(scan,t));head=records[0]
            c=dict(id=row['id'],scan=scan,task=k,trial=t,study=row['study'],field=row['field_T'],
                   contrast=row['contrast'],methods={},**fields(head,'move_deg move_R_mm move_A_mm move_S_mm paper_panel'.split()))
            if 'error' in obj:
                out.append(dict(**c,error=obj['error']));continue
            pose=np.linalg.inv(movement('plan',key(row),t));performed=obj['plans'][k]
            c['route']=obj['registration']['diagnostics']['contrast_route']
            stacks={m:stack_from_export(st).transform(pose) for m,st in performed['plans'].items()}
            display=[]
            for m,s in stacks.items():
                metrics=fields(next(a for a in records if a['method']==m),METRIC)
                if t and mask is not None:
                    rec=post[k,t,m]
                    metrics.update(fields(rec,'reachable_rms_mm best_available_paper_layer reachable_band_pct best_available_band_layer'.split()))
                # Reuse identical pixels for the same plane. Keep all three metric records.
                twin=next((i for i,j in enumerate(display) if np.allclose(center(j['stack']),center(s),atol=1.e-6)),None)
                if twin is None:
                    twin=len(display)
                    display.append(dict(stack=s,view=view(v,ob.affine,s,lim,mask)))
                c['methods'][m]=dict(**metrics,frame=twin)
            c['frames']=[d['view'] for d in display]
            if c.get('paper_panel'):
                ref=refs[c['paper_panel']]['plane']
                c['ref']=view(v,ob.affine,reference_view(stacks['A'],ref),lim,mask)
                if t:
                    best=int(c['methods']['A']['best_available_paper_layer'])
                    c['nearest']=view(v,ob.affine,replace(stacks['A'],preview=best),lim,mask)
            if real:
                c['ref']=view(v,ob.affine,reference_view(stacks['A'],real_plane(row)),lim,None)
            out.append(c)
    scouts=[]
    for t in range(4):
        x,_=load_scout(packet('plan',scan,t));scouts.append(scout_images(x))
    save(dest,dict(rows=out,version=version(),scouts=scouts,acquired=real,window=lim))
def main():
    checked()
    verify_files(load(MAN/'planning_results.json')['files'])
    verify_files(load(GUARD)['files'])
    tbl=defaultdict(list)
    for row in csvrows(OUT/'planning/trials.csv'):tbl[row['scan']].append(row)
    refs=load(OUT/'planning/references.json')
    verify_files(load(OUT/'diagnostics/evidence.json')['files'])
    post=defaultdict(dict)
    for r in csvrows(OUT/'diagnostics/locked_stacks.csv'):
        post[r['scan']][r['task'],int(r['trial']),r['method']]=r
    jobs=[(r,tbl[r['scan']],refs,post[r['scan']]) for r in load(ROSTER)['rows']]
    start=time.time()
    with ProcessPoolExecutor(2) as pool:
        for i,f in enumerate(as_completed([pool.submit(render,a) for a in jobs])):
            f.result()
            if not (i+1)%10:print(i+1,len(jobs),round(time.time()-start),flush=True)
    print("Plan visuals",len(jobs),sum(p.stat().st_size for p in DIR.glob('*.json')))
if __name__=='__main__':main()
