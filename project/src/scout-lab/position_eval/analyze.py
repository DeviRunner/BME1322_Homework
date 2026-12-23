"""Run paired analyses on exported coordinates. No volume or ML framework is required."""
import csv
import numpy as np
from . import METHODS, MIDLINE, GROUP, VIEWS, RES, RNG
from .stats import (comparison, dispersion, holm, scale_matched, within, visible,
                    bootstrap_samples)


def read(name):
    with (RES/name).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


class Positions:
    def __init__(self,rows,method,sections=False):
        records = sorted((r for r in rows if r['method']==method),
                         key=lambda r:(r['person'],int(r['pose']),int(r['target'])))
        self.people = sorted({r['person'] for r in records})
        n = len(self.people)
        k = len({r['target'] for r in records})
        self.names = [r['name'] for r in records[:k]]
        assert [(r['person'],int(r['pose']),int(r['target']),r['name']) for r in records]==[
                (p,t,j+1,name) for p in self.people for t in (1,2,3) for j,name in enumerate(self.names)]
        def col(field):
            return np.array([float(r[field]) if r[field] else np.nan for r in records]).reshape(n,3,k)
        self.uv = np.stack([col('u_pct'),col('v_pct')],axis=-1)
        if sections:
            self.count = col('voxels')
            self.clipped = col('clipped')
            assert np.array_equal(self.count>0,np.isfinite(self.uv).all(axis=-1))
            return
        self.mm = np.stack([col('x_mm'),col('y_mm')],axis=-1)
        self.z = col('z_mm')
        self.wh = np.stack([col('width_mm')[:,:,0],col('height_mm')[:,:,0]],axis=-1)
        self.warning = col('B_warning')[:,:,0].astype(bool)
        self.failed = col('size_failed')[:,:,0].astype(bool)
        self.inside = col('in_frame').astype(bool)
        self.central = col('central_5mm').astype(bool)
        np.testing.assert_allclose(50+self.mm*[100,-100]/self.wh[:,:,None,:],self.uv,atol=1.e-7)
        np.testing.assert_equal(self.central,np.abs(self.z)<=2.5)


def selection(rows,group,view):
    return [r for r in rows if r['cohort']==group and r['view']==view]


def measure(records,seed,afid):
    group,view = records[0]['cohort'],records[0]['view']
    data = {m:Positions(records,m) for m in METHODS}
    s,f,a = [data[m] for m in METHODS]
    n,_,k,_ = f.uv.shape
    assert (n,k)==((20,32) if afid else (10,8))
    assert f.names==a.names==s.names and f.people==a.people==s.people
    np.testing.assert_array_equal(a.mm,f.mm)
    np.testing.assert_array_equal(a.z,f.z)
    np.testing.assert_allclose(f.z,s.z,atol=1.e-6)
    np.testing.assert_array_equal(s.wh,f.wh)
    np.testing.assert_allclose(np.ptp(f.wh,axis=(0,1)),0.,atol=1.e-7)
    base = dict(cohort=group,view=view,n_people=n,targets=k)
    counts = bootstrap_samples(n,seed)
    focus = np.array((1,2) if view=='axial' else MIDLINE)-1
    f1,a1,s1 = f.uv[:,0],a.uv[:,0],s.uv[:,0]
    matched = scale_matched(a1,a.wh[:,0],f.wh[:,0])
    primary = dict(**base,**comparison(a1,f1,counts,afid))
    primary.update(standard_D=dispersion(s1), center_change_pp=dispersion(f1)-dispersion(s1),
                    matched_D=dispersion(matched), matched_change_pp=dispersion(matched)-dispersion(f1),
                    fixed_D_mm=dispersion(f.mm[:,0]),adaptive_D_mm=dispersion(a.mm[:,0]),
                    B_warn_n=int(f.warning[:,0].sum()),size_failure_n=int(f.failed[:,0].sum()))
    secondary = []
    for title,x,y in [('center_only',f1,s1),('mean_size_matched',matched,f1),
                      ('pose_2',a.uv[:,1],f.uv[:,1]),('pose_3',a.uv[:,2],f.uv[:,2])]:
        secondary.append({**base,'comparison':title,**comparison(x,y,counts,False)})
    if afid:
        secondary.append({**base,'targets':len(focus),'comparison':'near_plane_prior',
                          **comparison(a1[:,focus],f1[:,focus],counts,False)})
    method_rows,by_target = [],[]
    for m,d in data.items():
        def metrics(ix):
            xy = d.uv[:,0,ix,:]
            hit = d.central[:,0,ix] & d.inside[:,0,ix]
            vd,npairs = visible(xy,hit)
            uv_mean = xy.mean(axis=(0,1))
            sd = np.sqrt(xy.var(axis=0,ddof=1).mean(axis=0))
            return dict(D_pp=dispersion(xy),D_mm=dispersion(d.mm[:,0,ix,:]),
                        sd_u_pp=sd[0],sd_v_pp=sd[1],
                        repeat_D_pp=within(d.uv[:,:,ix,:]),repeat_D_mm=within(d.mm[:,:,ix,:]),
                        normal_abs_median_mm=np.median(np.abs(d.z[:,0,ix])),
                        frame_n=int(d.inside[:,0,ix].sum()),slab_frame_n=int(hit.sum()),
                        total_points=xy.shape[0]*xy.shape[1],joint_slab_pairs=npairs,slab_D_pp=vd,
                        mean_u_pct=uv_mean[0] if len(ix)==1 else '',mean_v_pct=uv_mean[1] if len(ix)==1 else '')
        w,h = d.wh[:,0].T
        method_rows.append(dict(**base,method=m,**metrics(np.arange(k)),width_mean_mm=w.mean(),
                     height_mean_mm=h.mean(),width_min_mm=w.min(),width_max_mm=w.max(),
                     height_min_mm=h.min(),height_max_mm=h.max(),B_warn_n=int(d.warning[:,0].sum()),
                     size_failure_n=int(d.failed[:,0].sum())))
        for j,name in enumerate(d.names):
            by_target.append(dict(**base,method=m,target=j+1,name=name,**metrics([j])))
    return primary,secondary,method_rows,by_target


def analyze_sections(records):
    group,view = records[0]['cohort'],records[0]['view']
    out = []
    f,a = [Positions(records,m,True) for m in ('fixed','adaptive')]
    np.testing.assert_array_equal(f.count,a.count)
    for j,name in enumerate(f.names):
        possible = f.count[:,0,j]>0
        intact = possible & (f.clipped[:,0,j]==0) & (a.clipped[:,0,j]==0)
        def pair(mask):
            if mask.sum()<2:
                return '','',''
            da,df = [dispersion(x.uv[mask,0,j:j+1]) for x in (a,f)]
            return df,da,da-df
        df,da,delta = pair(possible)
        fi,ai,di = pair(intact)
        out.append(dict(cohort=group,view=view,target=j+1,name=name,n_people=len(possible),
            intersect_n=int(possible.sum()),fixed_cut_n=int(np.nansum(f.clipped[:,0,j])),
            adaptive_cut_n=int(np.nansum(a.clipped[:,0,j])),fixed_D_pp=df,adaptive_D_pp=da,
            change_pp=delta,intact_n=int(intact.sum()),intact_fixed_D_pp=fi,
            intact_adaptive_D_pp=ai,intact_change_pp=di))
    return out


def main():
    from .project import write
    primary,unc,secondary,methods,targets,section_results = [],[],[],[],[],[]
    for prefix,groups,main_results in [('',tuple(GROUP.values()),primary),('unc_',('UNC_3T','UNC_7T'),unc)]:
        rows = read(prefix+'positions.csv')
        if prefix:
            sections = read('unc_sections.csv')
        for j,g in enumerate(groups):
            for view in VIEWS:
                r,extra,per_method,per_point = measure(selection(rows,g,view),RNG+j,not prefix)
                main_results.append(r)
                secondary.extend(extra)
                methods.extend(per_method)
                targets.extend(per_point)
                if prefix:
                    section_results.extend(analyze_sections(selection(sections,g,view)))
    for r,p in zip(primary,holm([x['raw_p'] for x in primary]),strict=True):
        r['holm_p'] = p
    for name,rows in [('summary',primary),('unc_summary',unc),('sensitivity',secondary),
                      ('by_method',methods),('by_target',targets),('slab_regions',section_results)]:
        write(name+'.csv',rows)
    for r in primary+unc:
        print(r['cohort'],r['view'], 'standard / fixed / adaptive | delta, CI, Holm | matched delta | B flags',
              *[round(r[k],4) if r[k]!='' else '-' for k in
                ('standard_D','reference_D','candidate_D','change_pp','low_pp','high_pp','holm_p',
                 'matched_change_pp','B_warn_n')])


if __name__=='__main__':
    main()
