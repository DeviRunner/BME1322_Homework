"""Cohort-specific paired consistency. The unit of inference is one individual."""
from collections import Counter
import numpy as np
from position_eval.stats import dispersion,bootstrap_samples,comparison,swap_test,holm
from . import GROUPS,N,VIEWS
from .project import read,write

SEED=735021


def subset(rows,**conds):
    return [r for r in rows if all(r[k]==str(v) for k,v in conds.items())]


class View:
    def __init__(self,points,cases,method,pose=0):
        rows=sorted(subset(points,method=method,pose=pose),key=lambda x:(x['person'],int(x['point'])))
        self.cases=sorted(subset(cases,method=method,pose=pose),key=lambda x:x['person'])
        self.people=[r['person'] for r in self.cases]
        n=len(self.people)
        k=len(rows)//n
        assert len(set(self.people))==n
        self.names=[r['name'] for r in rows[:k]]
        assert [(r['person'],r['name']) for r in rows]==[(p,name) for p in self.people for name in self.names]
        def col(key):
            return np.array([float(r[key]) for r in rows]).reshape(n,k)
        self.mm=np.stack([col('x_mm'),col('y_mm')],axis=-1)
        self.uv=np.stack([col('u_pct'),col('v_pct')],axis=-1)
        self.z=col('z_mm')
        self.inside=col('in_stack').astype(bool)
        self.wh=np.array([[float(r['width_mm']),float(r['height_mm'])] for r in self.cases])
        self.brain=np.array([[float(r['brain_x']),float(r['brain_y'])] for r in self.cases])
        np.testing.assert_allclose(50+self.mm*[100,-100]/self.wh[:,None,:],self.uv,atol=1.e-7)
        self.flags=np.array([bool(int(r['review'] or 0)) for r in self.cases])


def pvalue(x,y,seed):
    n,k,_=x.shape
    if n<=20:
        return swap_test(x,y),2**n,'exact'
    m=(x+y)*.5
    w=(4./((n-1)*k))*np.sum((m-m.mean(axis=0))*(x-y),axis=(1,2))
    obs=dispersion(x)**2-dispersion(y)**2
    np.testing.assert_allclose(w.sum(),obs,atol=1.e-8)
    rng=np.random.default_rng(seed)
    hits=0
    for _ in range(100):
        signs=rng.integers(0,2,size=(2000,n),dtype=np.int8)*2-1
        hits+=int(np.count_nonzero(np.abs(signs@w)>=abs(obs)-max(1e-11,1e-10*abs(obs))))
    return (hits+1)/200001,200000,'Monte Carlo + 1'


def coverage(d,header,m,t):
    row=dict(**header,method=m,pose=t)
    raw=d.cases
    case_n=len(d.people)
    def col(key):
        return np.array([float(r[key]) for r in raw])
    xy=d.brain
    row.update(width_mean_mm=d.wh[:,0].mean(),height_mean_mm=d.wh[:,1].mean(),
               depth_mean_mm=col('depth_mm').mean(),D_mm=dispersion(d.mm),D_pp=dispersion(d.uv),
               mean_brain_x_mm=xy[:,0].mean(), mean_brain_y_mm=xy[:,1].mean(),
               sd_brain_x_mm=xy[:,0].std(ddof=1), sd_brain_y_mm=xy[:,1].std(ddof=1),
               median_brain_offset_mm=np.median(np.linalg.norm(xy,axis=1)),
               D_brain_xy_mm=dispersion(xy[:,None,:]),D_z_mm=dispersion(d.z[:,:,None]),
               warning_n=int(d.flags.sum()) if m!='acquired' else '',
               xy_clipped_n=int(col('clipped_xy').sum()),depth_clipped_n=int(col('clipped_depth').sum()),
               xyz_clipped_n=int(col('clipped_xyz').sum()),
               retained_xy_mean_pct=100-col('lost_centres_xy_pct').mean() if t==0 else '',
               retained_xyz_mean_pct=100-col('lost_centres_xyz_pct').mean() if t==0 else '',
               retained_xyz_min_pct=100-col('lost_centres_xyz_pct').max() if t==0 else '',
               lost_over_1pct_xyz_n=int(np.sum(col('lost_centres_xyz_pct')>1)) if t==0 else '',
               targets_inside_n=int(d.inside.sum()),targets_total=d.inside.size,
               all_targets_inside_people=int(d.inside.all(axis=1).sum()))
    assert row['xyz_clipped_n']<=case_n
    return row


def differences(current,original,ix=None):
    if ix is None:
        ix=np.arange(len(original.people))
    assert len(ix)>1
    orig=dispersion(original.mm[ix])
    new=dispersion(current.mm[ix])
    return dict(n=len(ix),acquired_mm=orig,gui_mm=new,change_mm=new-orig,
                relative_pct=100*(new/orig-1),acquired_pp=dispersion(original.uv[ix]),
                gui_pp=dispersion(current.uv[ix]))


def collect(full=True):
    coords=read('positions')
    cases=read('placements')
    primary,detail,named,sensitivity=[],[],[],[]
    for j,g in enumerate(GROUPS):
        points=subset(coords,cohort=g)
        records=subset(cases,cohort=g)
        orig,gui,equal=[View(points,records,m) for m in ('acquired','gui','matched_size')]
        assert orig.people==gui.people==equal.people and orig.names==gui.names==equal.names
        assert len(gui.people)==N[g]
        np.testing.assert_array_equal(gui.mm,equal.mm)
        np.testing.assert_array_equal(gui.z,equal.z)
        np.testing.assert_array_equal(orig.wh,equal.wh)
        h=dict(cohort=g,view=VIEWS[g],n_people=len(gui.people),n_targets=len(gui.names))
        for m,d in [('acquired',orig),('gui',gui),('matched_size',equal)]:
            detail.append(coverage(d,h,m,0))
        bs=bootstrap_samples(N[g],SEED+j)
        delta=comparison(gui.mm,orig.mm,bs,False)
        uv=comparison(gui.uv,orig.uv,bs,False)
        p,n,how=pvalue(gui.mm,orig.mm,SEED+100+j)
        main=dict(**h,acquired_D_mm=delta['reference_D'],gui_D_mm=delta['candidate_D'],
                  change_mm=delta['change_pp'],relative_pct=delta['relative_change_pct'],
                  low_mm=delta['low_pp'],high_mm=delta['high_pp'],
                  min_loo_mm=delta['loo_min_pp'],max_loo_mm=delta['loo_max_pp'],
                  p_raw=p,p_holm='',swaps=n,procedure=how,acquired_D_pp=dispersion(orig.uv),
                  matched_D_pp=dispersion(equal.uv),gui_D_pp=dispersion(gui.uv),
                  gui_change_pp=uv['change_pp'],gui_relative_pct=uv['relative_change_pct'],
                  gui_low_pp=uv['low_pp'],gui_high_pp=uv['high_pp'],warning_n=int(gui.flags.sum()))
        primary.append(main)
        for idx,name in enumerate(orig.names):
            def point(data):
                return data[:,idx:idx+1]
            a,b=dispersion(point(orig.mm)),dispersion(point(gui.mm))
            named.append(dict(cohort=g,view=VIEWS[g],n=len(gui.people),point=idx+1,name=name,acquired_mm=a,
                gui_mm=b,change_mm=b-a,relative_pct=100*(b/a-1),
                acquired_pp=dispersion(point(orig.uv)),matched_pp=dispersion(point(equal.uv)),
                gui_pp=dispersion(point(gui.uv)),in_stack_n=int(gui.inside[:,idx].sum())))
        def extra(tag,mask):
            idx=np.flatnonzero(mask)
            if len(idx)>1:
                sensitivity.append(dict(cohort=g,analysis=tag,**differences(gui,orig,idx)))
        if g=='LHSCPD':
            for part in ['lhstest','lhsdev']:
                extra(part,[r['partition']==part for r in gui.cases])
        extra('no_B_warning',~gui.flags)
        extra('any_B_warning',gui.flags)
        if full:
            for t in range(1,4):
                moved=View(points,records,'gui',t)
                assert moved.people==gui.people
                sensitivity.append(dict(cohort=g,analysis=f'perturb_{t}',**differences(moved,orig)))
                detail.append(coverage(moved,h,'gui',t))
    for z,p in zip(primary,holm([e['p_raw'] for e in primary]),strict=True):
        z['p_holm']=p
    for f,table in [('summary',primary),('by_method',detail),('by_point',named),('sensitivity',sensitivity)]:
        write(f,table)
    for r in primary:
        print(r['cohort'],'mm native / GUI, delta, %, 95% CI, p Holm, pp native, matched and GUI, warnings',
              *(round(r[k],5) for k in ('acquired_D_mm','gui_D_mm','change_mm','relative_pct','low_mm','high_mm',
                                        'p_holm','acquired_D_pp','matched_D_pp','gui_D_pp','warning_n')))

if __name__=='__main__':
    import sys
    collect('--primary' not in sys.argv)
