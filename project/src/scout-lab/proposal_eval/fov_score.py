"""Read-only evaluation of sealed candidates. No reference is passed to inference."""
from pathlib import Path
import csv,time
import numpy as np
from geometry import angle
from abc_eval import verify_files
from .prescribe import ATLAS,ROLES,METHODS,VIEWS,roster,DATA,OUT,load,save,sha
from .box_geometry import reference,support_file,corners,projected,margins,view_matrix

EDGES=('left','right','top','bottom')
def write_csv(f,rows):
    with f.open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
def metrics(m):
    return dict(zip(EDGES,m))|dict(mae=float(np.mean(abs(m-5.))),cut=int(min(m)<0),
        wide=int(max(m)>10),all4=int(min(m)>=0 and max(m)<=10))
def score(r,ref,t,k,plans,view,name):
    d=plans['plans'][view][name]
    T=np.asarray(t['M']);P=np.asarray(d['P']);W=np.asarray(d['wh'])
    # Q is native_from_plan. Its orthogonal axes can be left handed for the display.
    Q=np.linalg.solve(T,P);N=Q[:3,2];abc=ref['frame']
    direct=projected(ref['hull'],np.linalg.solve(Q,ref['V']),np.eye(3)[:,:2])
    bound=projected(corners(ref['box']),np.linalg.solve(Q,abc),np.eye(3)[:,:2],False)
    mm=margins(direct,W);mb=margins(bound,W)
    assert min(mm-mb)>-1.e-4
    theta=angle(N,abc[:3,:3]@view_matrix(view)[:,2],True)
    h=float(abs(np.dot(abc[:3,3]-Q[:3,3],N)))
    correct=int(ATLAS[view]['decision']==view)
    good=int(theta<=5 and h<=3 and correct)
    release=int(not d['review'] and not d['failure'])
    row=dict(role=r['role'],cohort=r['cohort'],id=r['id'],pose=t['pose'],packet=k,
        view=view,method=name,reference=ref['kind'],ref_review=int(ref['flag']),edge_source=int(ref['edge']),
        route=plans['route'],review=int(d['review']),flags='|'.join(d['flags']),failure=int(d['failure']),
        retry=int(d['retry']),used_retry=int(d['used_retry']),release=release,view_correct=correct,
        width=W[0],height=W[1],angle=theta,plane=h,geom=good,
        **dict(zip(('cx','cy','cz','nx','ny','nz'),np.r_[Q[:3,3],N])))
    for prefix,m in (('',mm),('box_',mb)):
        stats=metrics(m)
        joint=good*stats['all4']
        stats.update(joint=joint,success=joint*release,incorrect=(1-joint)*release)
        row.update({prefix+key:val for key,val in stats.items()})
    return row
def main():
    seal=load(OUT/'plans_seal.json')
    assert sha(OUT/'plans.json')==seal['plans'] and sha(DATA/'fov_lock.json')==seal['protocol']
    verify_files(load(DATA/'fov_lock.json')['files'])
    cases=load(OUT/'plans.json');rows=[];refs={};tic=time.time()
    for r in sorted((p for p in roster() if p['role'] in ROLES),key=lambda x:(ROLES.index(x['role']),x['id'])):
        ref=reference(r)
        refs[r['id']]=dict(role=r['role'],sha=sha(support_file(r)),**ref)
        for t in r['trials']:
            k=t['packet'];plans=cases[k]
            for view in VIEWS:
                for a,b in (('adaptive','fixed'),('checked','fixed_after')):
                    assert plans['plans'][view][a]['P']==plans['plans'][view][b]['P']
                for name in METHODS:
                    rows.append(score(r,ref,t,k,plans,view,name))
        if len(refs)%25==0:print('people',len(refs),'elapsed',round(time.time()-tic,2),flush=True)
    assert len(rows)==seal['n_candidates'] and len(refs)==165
    save(OUT/'reference.json',refs,True)
    write_csv(OUT/'fov.csv',rows)
    save(OUT/'score_seal.json',dict(candidates=sha(OUT/'plans_seal.json'),source=sha(__file__),
          file=sha(OUT/'fov.csv'),references=sha(OUT/'reference.json'),count=len(rows)),True)
    print('all scored',len(rows),round(time.time()-tic,2),flush=True)
if __name__=='__main__':main()
