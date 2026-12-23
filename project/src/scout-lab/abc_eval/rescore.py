"""Independent A/B/C scorer. Requires only Python 3.11+ and NumPy. Reads 01, 02 or 05 ZIP directly.

python rescore.py 01-registration-test.zip --out checked1
python rescore.py 02-planning-test.zip --out checked2
python rescore.py 05-cross-field-test.zip --out checked5
Optional alternatives: --poses new.csv OR --plans my_plans_directory.
Paths and schemas follow the bundled results/estimates.csv and results/plans/<scan>/<trial>.json.
Scoring is offline. This file is never imported by the prediction code.
"""
import io,csv,json,zipfile,argparse,math,itertools,os,re
from pathlib import Path
from collections import defaultdict
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
BASIS={'':([0.,-16.1336,2.772755],[0.,0.10822197330093905,0.9941267547424981]),
       'cc_':([0.,-16.207624,2.422056],[0.,0.13045502993023572,0.9914542274688738])}
M3=(0.,-17.,7.)
def rows(data):return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
def jread(z,name):return json.loads(z.read(name))
def arr(value):return np.asarray(value,dtype=np.float64)
def vec(x):return np.linalg.norm(x)
def euclid(x,y):return float(vec(arr(x)-arr(y)))
def pts(F,x):return arr(x)@F[:3,:3].T+F[:3,3]
def normal(a,b):return float(np.degrees(np.arccos(np.clip(abs(a@b)/(vec(a)*vec(b)),0,1))))
def rot(a,b):return float(np.degrees(np.arccos(np.clip((np.trace(a[:3,:3].T@b[:3,:3])-1)/2,-1,1))))
def matrix(r):
    F=arr([[r[f'm{i}{j}'] for j in range(4)] for i in range(4)])
    if not np.isfinite(F).all() or not np.allclose(F[3],[0,0,0,1],atol=.00001) or not np.allclose(F[:3,:3].T@F[:3,:3],np.eye(3),atol=.0001) or np.linalg.det(F[:3,:3])<0:
        raise ValueError('Each pose must be a proper rigid transform')
    return F
def method(m):
    if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,35}',m):raise ValueError('Invalid method name')
    return m
def describe(values):
    a=arr(values)
    val=dict(people=len(a),mean=float(a.mean()))
    if len(a)>1:
        samples=np.random.default_rng(1332).integers(0,len(a),(5000,len(a)))
        val['ci']=np.percentile(a[samples].mean(axis=1),[2.5,97.5]).tolist()
    return val
def subject_avg(records,metric,paper=False):
    by=defaultdict(lambda:defaultdict(list))
    for r in records:
        if metric in r:by[r['id']][r['panel'] if paper else 'all'].append(r[metric])
    return {k:float(np.mean([np.mean(v) for v in by[k].values()])) for k in sorted(by)}
def averages(group,metrics,paper=False,matched=False):
    names=sorted({r['method'] for r in group})
    by={m:[r for r in group if r['method']==m] for m in names}
    out={m:{} for m in names}
    for k in metrics:
        values={}
        for m in names:
            values[m]=subject_avg(by[m],k,paper)
            if values[m]:out[m][k]=describe(list(values[m].values()))
        for a,b in itertools.combinations(names,2):
            if matched:
                # An unavailable estimate has no continuous error. Compare identical trials first,
                # then average the differences within each person before bootstrapping.
                def subset(m):
                    return {(r['id'],r['scan'],r['trial']):r[k] for r in by[m] if k in r}
                aa,bb=subset(a),subset(b)
                delta=defaultdict(list)
                for i in sorted(aa.keys()&bb.keys()):delta[i[0]].append(bb[i]-aa[i])
                if delta:out.setdefault(b+'-'+a,{})[k]=describe([np.mean(delta[p]) for p in sorted(delta)])
                continue
            both=sorted(set(values[a])&set(values[b]))
            if both:out.setdefault(b+'-'+a,{})[k]=describe([values[b][p]-values[a][p] for p in both])
    if paper:
        for q in out.values():
            for v in q.values():v.pop('ci',None)
    return out
def align(P,C):
    res={'rot_deg':rot(P,C),'anchor_mm':euclid(pts(P,M3),pts(C,M3))}
    for prefix,(c,n) in BASIS.items():
        nn=P[:3,:3]@n;ref=C[:3,:3]@n;delta=pts(P,c)-pts(C,c)
        a=normal(nn,ref);d=abs(float(delta@ref))
        u=arr([1,0,0]);v=np.cross(n,u)
        corners=arr([arr(c)+i*110*u+j*110*v+k*82.5*arr(n) for i,j,k in itertools.product((-1,1),repeat=3)])
        q=pts(P,corners)-pts(C,corners)
        res.update({prefix+'angle_deg':a,prefix+'normal_offset_mm':d,prefix+'pass':int(a<=5 and d<=3),
            prefix+'center_mm':float(vec(delta)),prefix+'corner_rms_mm':float(np.sqrt(np.mean(np.sum(q*q,axis=1))))})
    return res
def reg(z,predictions,field):
    index=rows(z.read('reference/index.csv'))
    motion=jread(z,'reference/motion.json')
    ref={(r['scan'],int(r['trial'])):matrix(r) for r in rows(z.read('reference/C.csv'))}
    pose={};names=set()
    for r in rows(predictions if predictions is not None else z.read('results/estimates.csv')):
        m=method(r['method'])
        if m=='C':continue
        k=(r['scan'],int(r['trial']),m)
        if k in pose:raise ValueError('Duplicate prediction '+str(k))
        pose[k]=matrix(r);names.add(m)
    failed={}
    if field and 'results/failures.json' in z.namelist():
        for rec in jread(z,'results/failures.json'):
            if predictions is None or rec['method']=='C':
                key=(rec['scan'],int(rec['trial']),method(rec['method']))
                if key in failed or not rec['reason']:raise ValueError('Invalid failure record')
                failed[key]=rec['reason']
                if rec['method']!='C':names.add(rec['method'])
    expected={(x['scan'],int(x['trial']),m) for x in index for m in names|{'C'}}
    actual=set(pose)|{(s,t,'C') for s,t in ref}
    if not names or actual.intersection(failed) or actual.union(failed)!=expected:
        raise ValueError('Expect every trial, including trial 0, or a documented benchmark failure')
    results=[]
    for item in index:
        scan=item['scan'];t=int(item['trial']);pid=item['id']
        if not t:continue
        M=arr(motion[pid][str(t)]['scanner_from_native'])
        for m in sorted(names|{'C'}):
            P=pose.get((scan,t,m)) if m!='C' else ref.get((scan,t))
            P0=pose.get((scan,0,m)) if m!='C' else ref.get((scan,0))
            out=dict(id=pid,scan=scan,trial=t,method=m,contrast=item['contrast'],
                   field_T=item['field_T'],failed=int(P is None))
            if P is not None and P0 is not None:
                shift=P@np.linalg.inv(P0)
                out.update(movement_deg=rot(shift,M),movement_origin_mm=euclid(shift[:3,3],M[:3,3]))
            if field:out.update(origin=item['origin'],protocol=item['protocol'])
            if m!='C':
                if P is None or (scan,t) not in ref:out.update({'pass':0,'cc_pass':0})
                else:out.update(align(P,ref[scan,t]))
            results.append(out)
    if field:
        parts={'/'.join(tag):[r for r in results if (r['origin'],r['protocol'],r['contrast'])==tag]
               for tag in sorted(set((r['origin'],r['protocol'],r['contrast']) for r in results))}
    else:
        weighted=[r for r in results if r['contrast']!='T1map']
        parts={'weighted':weighted}
        for v in ('T1','T2','PD','T1map'):parts[v]=[r for r in results if r['contrast']==v]
        for v in (1.5,3,7):parts[str(v)+'T']=[r for r in weighted if float(r['field_T'])==v]
    metrics=list(align(np.eye(4),np.eye(4)))+['movement_deg','movement_origin_mm']
    return results,{k:averages(rows0,metrics,matched=True) for k,rows0 in parts.items()}

def parse(plan,inverse):
    axes=arr([plan['screenRight'],plan['screenUp'],plan['sliceDirection']])
    if not np.allclose(axes@axes.T,np.eye(3),atol=1e-5):raise ValueError('Axes must be orthonormal')
    u,v,n=axes@inverse[:3,:3].T
    c=pts(inverse,plan['centerRAS']);fov=arr(plan['fov'])
    t=float(plan['thickness']);size=int(plan['count']);j=int(plan['preview'])
    if t<=0 or not 1<=j<=size or np.min(fov)<=0 or plan['gap']!=0:
        raise ValueError('This benchmark requires contiguous slices')
    d=t*(j-(size+1)/2)
    return u,v,n,c,c+n*d,arr([fov[0]/2,fov[1]/2,size*t/2])
def label_metrics(g,xyz,p):
    u,v,n,c,q,limits=g
    pos=(xyz-c)@np.stack([u,v,n]).T
    inside=np.all(abs(pos)<=limits+1e-7,axis=1)
    target=inside&(abs((xyz-q)@n)<=2.5+1e-8)
    depth=np.sort(pos[:,2]);largest=int(np.max(np.searchsorted(depth,depth+5.+1e-7,side='right')-np.arange(len(depth))))
    out={'coverage_pct':100.*float(inside.mean()),'band_rel_pct':100.*target.sum()/largest}
    if p is not None:
        plane=p['plane'];origin=arr(plane['position_native']);normal0=arr(plane['normal_native'])
        z=(xyz-origin)@normal0;pick=abs(z)<=1.+1e-6
        if not pick.any():pick[:]=True
        coords=xyz[pick]-z[pick,None]*normal0
        dist=(coords-q)@n
        on=np.all(abs((coords-c)@np.stack([u,v,n]).T)<=limits+1e-7,axis=1)
        out.update(panel=p['key'],paper_rms_mm=float(np.sqrt(np.mean(dist**2))),paper_angle_deg=normal(n,normal0),
                   paper_5mm_pct=100.*float((on&(abs(dist)<=2.5)).mean()))
    return out

def planning(z,root):
    meta=jread(z,'reference/roster.json')['rows']
    motion=jread(z,'reference/motion.json')
    refs={(p['volume'],k):p for p in jread(z,'reference/planes.json').values() if p['used'] for k in p['tasks']}
    results=[];names=None
    for s in meta:
        scan=s['scan'];records=[]
        if not re.fullmatch(r'[a-zA-Z0-9_-]+',scan):raise ValueError('Invalid scan key')
        for t in range(4):
            fn=scan+'/'+str(t)+'.json'
            if root:
                p=(root/fn).resolve()
                if not p.is_relative_to(root.resolve()):raise ValueError('Bad path')
                pred=json.loads(p.read_text(encoding='utf-8-sig'))
            else:pred=jread(z,'results/plans/'+fn)
            records.append(pred['plans'])
        for task in s['tasks']:
            if s['study']=='HE':
                a=s['acquired'];F=arr(a['affine']);origin=pts(F,(arr(a['shape'])-1)*.5)
                nr=F[:3,2]/vec(F[:3,2])
            else:
                with np.load(io.BytesIO(z.read('reference/labels/'+scan+'/'+task+'.npz')),allow_pickle=False) as lab:
                    xyz=pts(lab['index_to_native'],lab['ijk'])
            for t,trials in enumerate(records):
                inv=np.linalg.inv(arr(motion[scan][str(t)]['scanner_from_native']))
                plans=trials[task]['plans']
                if names is None:names=set(plans)
                if not names or names!=set(plans):raise ValueError('Methods not paired')
                for m,plan in plans.items():
                    g=parse(plan,inv)
                    r=dict(id=s['id'],scan=scan,trial=t,task=task,method=method(m),study=s['study'])
                    if s['study']=='HE':
                        r.update(actual_angle_deg=normal(g[2],nr),actual_mid_offset_mm=abs(float((g[4]-origin)@nr)))
                    else:r.update(label_metrics(g,xyz,refs.get((scan,task))))
                    results.append(r)
    summary={}
    for k in ['UNC','THA','ED']:
        sel=[r for r in results if r['study']==k and r['trial']>0]
        if sel:summary[k]=averages(sel,['band_rel_pct','coverage_pct'])
    summary['paper']=averages([r for r in results if 'panel' in r and r['trial']>0],['paper_rms_mm','paper_angle_deg','paper_5mm_pct'],True)
    summary['HE']=averages([r for r in results if r['study']=='HE' and r['trial']==0],['actual_mid_offset_mm','actual_angle_deg'])
    return results,summary

def original_check(z,new,groups,kind):
    def lookup(x):return x['scan'],int(x['trial']),x.get('task'),x['method']
    expected={lookup(x):x for x in rows(z.read('results/trials.csv'))}
    if len(expected)!=len(new):raise ValueError('Missing or duplicate cases')
    errors=defaultdict(float)
    for r in new:
        record=expected[lookup(r)]
        for k,v in r.items():
            if k in ('trial','field_T') or isinstance(v,str):continue
            diff=abs(float(v)-float(record[k]))
            errors[k]=max(errors[k],diff)
    tab=jread(z,'results/summary.json')
    for grp,stats in groups.items():
        for method0,values in stats.items():
            previous=tab[grp]['methods'].get(method0) or tab[grp][method0]
            for k,obj in values.items():
                if k not in previous:raise ValueError('Metric absent from benchmark')
                errors['summary_'+k]=max(errors['summary_'+k],abs(obj['mean']-previous[k]['mean']))
                if 'ci' in obj and previous[k].get('ci') is not None:
                    errors['ci_'+k]=max(errors['ci_'+k],float(np.max(abs(arr(obj['ci'])-previous[k]['ci']))))
    if not errors or not all(v<1.e-4 for v in errors.values()):
        raise ValueError('Discrepancies: '+repr({k:v for k,v in errors.items() if v>=1e-4}))
    return dict(kind=kind,rows=len(new),maximum_absolute_difference=max(errors.values()),metric_counts=len(errors),errors=dict(errors))
def main():
    arg=argparse.ArgumentParser(description='Recompute marked A/B/C endpoints using only the released packet archive.')
    arg.add_argument('zip',type=Path);arg.add_argument('--out',type=Path,required=True)
    group=arg.add_mutually_exclusive_group()
    group.add_argument('--poses',type=Path);group.add_argument('--plans',type=Path)
    a=arg.parse_args()
    if a.out.exists() and any(a.out.iterdir()):raise FileExistsError('Choose an empty output directory')
    check=None
    with zipfile.ZipFile(a.zip) as z:
        kind='planning' if 'reference/planes.json' in z.namelist() else 'crossfield' if 'reference/volumes.json' in z.namelist() else 'registration'
        if kind=='planning':
            if a.poses:arg.error('Use --plans with 02')
            new,table=planning(z,a.plans)
        else:
            if a.plans:arg.error('Use --poses with 01 or 05')
            new,table=reg(z,a.poses.read_bytes() if a.poses else None,kind=='crossfield')
        if not a.plans and not a.poses:check=original_check(z,new,table,kind)
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/'trials.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,list(dict.fromkeys(k for r in new for k in r)))
        writer.writeheader();writer.writerows(new)
    save=lambda name,o:(a.out/name).write_text(json.dumps(o,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    save('summary.json',table)
    if check:
        save('check.json',check)
        print(kind,'verified',len(new),'rows. Maximum absolute difference',check['maximum_absolute_difference'])
    for g,t in table.items():
        k={'HE':'actual_mid_offset_mm','paper':'paper_rms_mm','UNC':'band_rel_pct','THA':'band_rel_pct','ED':'band_rel_pct'}.get(g,'pass')
        print(g,k,' '.join(f"{m}={v[k]['mean']:.5f}" for m,v in t.items() if k in v))
if __name__=='__main__':main()
