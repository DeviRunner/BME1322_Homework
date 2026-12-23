"""Standalone NumPy recheck of the retrospective AFID reference audit. Never used by the estimator.
Run: python recheck_manual.py 06-retrospective-afids.zip --out check06.json
"""
from pathlib import Path
import csv,io,json,zipfile,argparse,hashlib
import numpy as np

def arr(x):return np.asarray(x,dtype=np.float64)
def unit(x):return x/np.linalg.norm(x)
def norm(x):return float(np.linalg.norm(x))
def deg(a,b,signless=False):
    c=unit(a)@unit(b)
    return float(np.rad2deg(np.arccos(np.clip(abs(c) if signless else c,-1.,1.))))
def pos(m,p):return p@m[:3,:3].T+m[:3,3]
def ref_plane(af,atlas):
    # Independently solve the midline eigenproblem and project the right axis perpendicular to AC-PC.
    mid=af[[0,1,2,3,4,9,10,13,18,19]]
    r=[5,7,11,14,16,20,22,24,26,28,30]
    R,L=af[r],af[[i+1 for i in r]]
    j=np.concatenate([mid,.5*(R+L)],axis=0)
    normal=np.linalg.eigh(np.cov(j.T))[1][:,0]
    if (R-L).sum(axis=0)@normal<0:normal=-normal
    def basis(n,s):
        y=unit(s[0]-s[1]);x=unit(n-y*(n@y))
        return np.stack((x,y,np.cross(x,y)),axis=1)
    template=atlas[:2].copy();template[:,0]=0.
    u=basis(normal,af)@basis(arr([1.,0.,0.]),template).T
    ref=np.eye(4)
    ref[:3,:3]=u
    ref[:3,3]=.5*(af[0]+af[1])-u@template.mean(axis=0)
    return ref
def plane(P,Q):
    n=arr([0.,.10822197330093905,.9941267547424981])
    c=arr([0.,-16.1336,2.772755])
    w=Q[:3,:3]@n
    angle=deg(P[:3,:3]@n,w,True)
    off=abs((pos(P,c)-pos(Q,c))@w)
    return {'pass':int(angle<=5 and off<=3),'angle_deg':angle,'normal_offset_mm':float(off)}
def read(z,k):
    return list(csv.DictReader(io.StringIO(z.read(k).decode('utf-8-sig'))))
def verify(archive):
    with zipfile.ZipFile(archive) as z:
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            dig,p=line.split('  ',1)
            if hashlib.sha256(z.read(p)).hexdigest()!=dig:raise ValueError('Bad member '+p)
        data=json.loads(z.read('reference/afids.json'))
        trials=read(z,'results/trials.csv')
        estimates=read(z,'results/estimates.csv')
        failures=json.loads(z.read('results/failures.json'))
        groups=json.loads(z.read('results/summary.json'))
    atlas=arr(data['atlas_afids'])
    P={(x['id'],x['trial'],x['method']):arr([[x['m%d%d'%(i,j)] for j in range(4)] for i in range(4)]) for x in estimates}
    fail={(r['id'],str(r['trial']),r['method']):r['reason'] for r in failures}
    expected={(s,str(i),m) for s in data['cases'] for i in range(4) for m in 'ABC'}
    if len(trials)!=540 or set(P).intersection(fail) or set(P).union(fail)!=expected or len(estimates)!=len(P):raise ValueError('Incomplete audit')
    err=0.;counts={};numbers=0
    keys=set()
    for r in trials:
        s,t,m=r['id'],r['trial'],r['method']
        keys.add((s,t,m))
        details=data['cases'][s]
        move=arr(details['motion'][t]['scanner_from_native'])
        manual=pos(move,arr(details['afids_ras']))
        q=ref_plane(manual,atlas)
        err=max(err,float(np.max(abs(q-move@arr(details['native_frame'])))))
        a=P.get((s,t,m))
        if a is None:
            if not r['reason'] or r['reason']!=fail[s,t,m] or r['angle_deg'] or r['ac_tre']:raise ValueError('Bad failure log')
            vals={'pass':0,'failed':1}
        else:
            pred=pos(a,atlas)
            vals=plane(a,q)
            vals['failed']=0
            vals['ac_tre']=norm(pred[0]-manual[0])
            vals['pc_tre']=norm(pred[1]-manual[1])
            vals['tre32_mean']=np.linalg.norm(pred-manual,axis=1).mean()
            vals['genu_splenium_deg']=deg(pred[18]-pred[19],manual[18]-manual[19])
            vals['genu_splenium_mid_mm']=norm((pred[18]+pred[19]-manual[18]-manual[19])*.5)
        if m!='C':
            c=plane(a,P[s,t,'C']) if a is not None else {'pass':0}
            vals.update({'c_'+k:v for k,v in c.items()})
            vals['c_pass_manual_miss']=int(c['pass']>vals['pass'])
            vals['c_miss_manual_pass']=int(c['pass']<vals['pass'])
            vals['discrepancy']=int(c['pass']!=vals['pass'])
        for k,v in vals.items():
            diff=abs(float(r[k])-v)
            if not diff<=1.e-6:raise ValueError((s,t,m,k,diff))
            err=max(err,float(diff));numbers+=1
        g=counts.setdefault(r['cohort'],{}).setdefault(m,{})
        for k in ('failed','pass','c_pass','c_pass_manual_miss','c_miss_manual_pass','discrepancy'):
            if k in vals:g[k]=g.get(k,0)+int(vals[k])
    if len(keys)!=540 or err>1e-6:raise ValueError('Trial set or reference mismatch')
    for cohort,h in counts.items():
        for m,d in h.items():
            for k,v in d.items():
                if v!=groups[cohort]['counts'][m][k]:raise ValueError('Summary count mismatch')
                if abs(v/groups[cohort]['n']-groups[cohort]['methods'][m][k]['mean'])>1e-8:raise ValueError('Rate mismatch')
    return dict(archive=Path(archive).name,people=len(data['cases']),matrices=len(P),failures=len(fail),trials=len(keys),values=numbers,max_abs=err,counts=counts)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('archive',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    check=verify(args.archive)
    print('Retrospective human reference audit:',check['trials'],'rows, max difference',check['max_abs'])
    if args.out:
        with args.out.open('x',encoding='utf-8') as file:json.dump(check,file,indent=2,allow_nan=False)
