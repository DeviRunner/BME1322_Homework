"""Reconstruct AC-PC and callosal center slices from each moved native volume and all locked transforms."""
from .render import *
from . import MAN,HERE,verify_files
from .protocol import pred,packet,FROZEN,GUARD,verify
from .cohorts import records,label,input_array
from .motion import movement
from .reg_scores import BASES
from geometry import require_rigid
from estimator import load_scout
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor,as_completed
import time
DIR=media_root('registration')
METRICS='rot_deg anchor_mm angle_deg normal_offset_mm center_mm corner_rms_mm pass cc_angle_deg cc_normal_offset_mm cc_center_mm cc_corner_rms_mm cc_pass movement_deg movement_origin_mm movement_anchor_mm movement_corner_rms_mm review flags seconds route'.split()
def version():return sha(__file__)+sha(HERE/'render.py')+sha(GUARD)
def render(task):
    rec,vals=task
    scan=label(rec);dest=DIR/(scan+'.json')
    if dest.exists() and load(dest)['version']==version():return
    v,F=input_array(rec)
    lim=window(v)
    results={k:load(pred(scan,k))['results'] for k in 'ABC'}
    records_out=[]
    for t in range(1,4):
        im,mats=load_scout(packet('reg',scan,t))
        sub=[r for r in vals if int(r['trial'])==t]
        row=sub[0]
        out=dict(scan=scan,id=rec['id'],site=rec['site'],contrast=rec['contrast'],field=rec['field_T'],
         trial=t,scout=scout_images(im),flag=int(row['ref_flag']),methods={},
         **fields(row,'move_deg move_norm_mm tx_mm ty_mm tz_mm'.split()))
        mv=movement('reg',rec['id'],t)@F
        for m,o in results.items():
            q=o[t];mr=next(y for y in sub if y['method']==m)
            method=fields(mr,METRICS);out['methods'][m]=method
            if q['status']!='ok':
                method['error']=q['reason'];continue
            pose=require_rigid(q['scanner_from_atlas'])
            method['pose']=np.round(pose,7)
            for b,s in BASES.items():
                a=s.transform(pose)
                img,_=recon(v,mv,a,lim,pixels=198)
                method[b]=dict(xyz=np.round(a.center,5),normal=np.round(a.n,7),
                              u=np.round(a.u,7),v=np.round(a.v,7),img=image_uri(img,quality=85))
        records_out.append(out)
    save(dest,dict(rows=records_out,frames=mats,window=lim,version=version()))
def main():
    verify();verify_files(load(GUARD)['files'])
    verify_files(load(MAN/'registration_results.json')['files'])
    tbl=defaultdict(list)
    for r in csvrows(OUT/'registration/trials.csv'):tbl[r['scan']].append(r)
    jobs=[(r,tbl[label(r)]) for r in records('reg')]
    start=time.time()
    with ProcessPoolExecutor(2) as pool:
        for i,job in enumerate(as_completed([pool.submit(render,a) for a in jobs])):
            job.result()
            if not (i+1)%20:print(i+1,len(jobs),round(time.time()-start),flush=True)
    print("Reg visuals",len(jobs),sum(p.stat().st_size for p in DIR.glob('*.json')))
if __name__=='__main__':main()
