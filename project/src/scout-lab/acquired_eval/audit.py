"""Descriptive diagnostics after the primary analysis. Do not replace locked outcomes."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import nibabel as nib
from geometry import homogeneous,points
from simulate import Scanner
from scan_agent.scanner import solve_registration,solve_plan
from proposal_eval.acquire import DATA
from position_eval.relations import split_variation
from . import LOCK,LOCAL,HERE,ROOT,MAN,GROUPS,load,save,sha
from .infer import trial
from .project import read,write,frame,refs,landmarks
from .analyze import View,subset,dispersion


def diagnostics():
    raw=read('positions')
    records=read('placements')
    grids=read('acquisition_grids')
    stats=[]
    cases=[]
    pairs=[]
    for g in GROUPS:
        assets=[subset(f,cohort=g) for f in (raw,records)]
        x,y=[View(*assets,m) for m in ('acquired','gui')]
        i,j=np.triu_indices(len(x.people),1)
        for a,b in [('acquired',x),('gui',y)]:
            dist=np.sqrt(np.square(b.mm[i]-b.mm[j]).sum(axis=2).mean(axis=1))
            metric=np.sqrt((np.square(b.mm-np.median(b.mm,axis=0))).sum(axis=2).mean(axis=1))
            q1,q2,q3,q95=np.percentile(dist,[25,50,75,95])
            xyz=np.concatenate((b.mm,b.z[:,:,None]),axis=2)
            info=dict(cohort=g,method=a,n=len(b.people),n_pairs=len(i),q1_mm=q1,median_mm=q2,q3_mm=q3,p95_mm=q95,
                      max_mm=dist.max(),D_xyz_mm=dispersion(xyz),D_xy_mm=dispersion(b.mm),
                      D_target_mean_mm=dispersion(b.mm.mean(axis=1,keepdims=True)),
                      D_centred_mm='',D_vectors_mm='',D_acpc_vector_mm='',D_cc_vector_mm='',
                      D_robust_centred_median_mm=np.median(metric))
            if b.mm.shape[1]>1:
                _,_,info['D_centred_mm'],info['D_vectors_mm']=split_variation(b.mm)
                info['D_acpc_vector_mm']=dispersion(b.mm[:,0:1]-b.mm[:,1:2])
                info['D_cc_vector_mm']=dispersion(b.mm[:,18:19]-b.mm[:,19:20])
            stats.append(info)
            if a=='acquired':
                original=dist
                baseline=metric
            else:
                for t,pid in enumerate(b.people):
                    grid,=subset(grids,person=pid)
                    cases.append(dict(cohort=g,person=pid,
                        acquired_departure_mm=baseline[t],gui_departure_mm=metric[t],
                        native_origin_distance_mm=np.linalg.norm([float(grid[k]) for k in ('cx','cy','cz')]),
                        origin_inside=grid['origin_in_grid'],gui_review=int(b.flags[t]),
                        lost_xyz_pct=b.cases[t]['lost_centres_xyz_pct']))
                for a1,a2,f,m in zip(i,j,original,dist,strict=True):
                    pairs.append(dict(cohort=g,person1=b.people[a1],person2=b.people[a2],
                                      acquired_mm=f,gui_mm=m,change_mm=m-f))
    write('diagnostics',stats)
    write('person_diagnostics',cases)
    write('pair_distances',pairs)


def recentered(r):
    # Deliberately uses the observed image centre to test origin sensitivity.
    # This is NOT an independently achievable pre-acquisition baseline.
    cache=LOCAL/'origin'/((r['sha'][:20])+'.json')
    if cache.exists():
        rec=load(cache)
        assert rec['sha']==r['sha'] and rec['design']==sha(LOCK)
        return rec
    im=nib.load(ROOT/r['source'])
    assert sha(ROOT/r['source'])==r['sha']
    P,_,_,_=frame(im,r['cohort'])
    T=homogeneous(np.eye(3),-P[:3,3])
    _,_,seed=trial(r,0)
    packet=Scanner(np.asanyarray(im.dataobj),T@im.affine).scout(noise_seed=seed)
    flags=[]
    b,warn=solve_registration(packet,flags)
    s,route=solve_plan(b,load(DATA/'atlas.json')['axial']['plan'],packet)
    assert route=='whole'
    p=np.linalg.solve(T,homogeneous(np.column_stack((s.u,s.v,s.n)),s.center))
    rec=dict(design=sha(LOCK),sha=r['sha'],native_from_plan=p,review=warn,flags=flags)
    save(cache,rec,True)
    return rec


def origin_test():
    rows=[x for x in load(LOCK)['participants'] if x['cohort']=='LHSCPD']
    assert len(rows)==40
    (LOCAL/'origin').mkdir(exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        plans=list(pool.map(recentered,rows))
    save(HERE/'origin_predictions.json',plans,True)
    out=[]
    for i,(r,b) in enumerate(zip(rows,plans,strict=True),1):
        rec=refs()[r['id']]
        f=ROOT/rec['reference']
        assert sha(f)==rec['label_sha']
        xy=points(np.linalg.inv(np.asarray(b['native_from_plan'])),landmarks(f))
        out.append(xy[:,:2])
    x=np.array(out)
    median=np.median(x,axis=0)
    diffs=np.sqrt(np.square(x-median).sum(axis=-1).mean(axis=-1))
    base=subset(read('person_diagnostics'),cohort='LHSCPD')
    export=[dict(**r,origin_control_departure_mm=d,origin_control_review=int(z['review']))
            for r,d,z in zip(base,diffs,plans,strict=True)]
    write('origin_control_cases',export)
    write('origin_control_points',[dict(person=base[i]['person'],point=j+1,x_mm=xy[0],y_mm=xy[1])
          for i,row in enumerate(x) for j,xy in enumerate(row)])
    print('LHSCPD origin sensitivity, uses original grid centre as extra information',
          round(dispersion(x),4),'mm',sum(int(r['review']) for r in plans),'warnings')

if __name__=='__main__':
    diagnostics()
    origin_test()
