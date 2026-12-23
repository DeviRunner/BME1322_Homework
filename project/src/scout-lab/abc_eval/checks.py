"""Geometry, information-flow, subject-disjointness and reporting checks. No fitting."""
import tempfile
from itertools import chain
import numpy as np
from scipy.spatial.transform import Rotation
from geometry import points,Stack,homogeneous
from estimator import load_scout,validate
from . import MAN,ROOT,HERE,OUT,MODELS,WORK,load,save,sha,verify_files
from .motion import movement,count,params
from .plan_agent import register,prescribe
from .plan_scores import bestband,refbands,labels,paper,center,panels
from .protocol import verify,GUARD,FROZEN,pred,packet
from .cohorts import records,label
from .planning_data import audit,real_plane,ROSTER
from .render import csvrows
def preflight():
    verify()
    gen=np.random.default_rng(62026)
    a=Stack.from_plan(load(ROOT/'plans/whole-acpc.json'))
    t=movement('reg','GEOM-QA',2)
    b=a.transform(t).transform(np.linalg.inv(t))
    np.testing.assert_allclose(a.corners(),b.corners(),atol=2.e-6)
    for n in [2,5,37,203]:
        arr=np.sort(gen.normal(size=n)*8.)
        expected=max(sum((arr>=x)&(arr<=x+5)) for x in arr)
        assert bestband(arr,5.)[0]==expected
    xyz=gen.normal(size=(5015,3))*5+a.center
    res=labels(a,xyz,refbands(a,xyz))
    assert res['coverage_pct']==100 and 0<res['band_rel_pct']<=100
    moved=points(t,xyz)
    after=labels(a.transform(t),moved,refbands(a.transform(t),moved))
    np.testing.assert_allclose(list(res.values()),list(after.values()),atol=1.e-5)
    def reference(z):
        return dict(plane=dict(position_native=center(a)+a.n*z,normal_native=a.n,index_0=1),key='qa',doi='qa',best=dict(score=.99))
    for z in (-3.,0.,7.):
        r=paper(a,xyz,reference(z))
        assert abs(r['paper_rms_mm']-abs(z))<1.e-5 and r['paper_angle_deg']<.001
    path=packet('reg',label(records('reg')[0]),1)
    im,mats=load_scout(path)
    # Assert both packet reader and planning interface reject hidden truth metadata.
    with tempfile.TemporaryDirectory(dir=WORK) as d:
        p=d+'/illegal.npz'
        np.savez(p,images=im,pixel_to_scanner=mats,scanner_from_native=t)
        try:load_scout(p)
        except ValueError:pass
        else:raise ValueError('Input isolation failed')
        try:register(dict(images=im,pixel_to_scanner=mats,case='abc'),{})
        except ValueError:pass
        else:raise ValueError('Input isolation failed')
    print('Passed rigid transform, exact optimal bands, matched FOV, paper distance and packet isolation checks.')
def summarize():
    from .plan_protocol import checked,GUARD as PG,LOCK as PL
    checked()
    verify_files(load(MAN/'registration_results.json')['files'])
    verify_files(load(MAN/'planning_results.json')['files'])
    verify_files(load(MAN/'repeatability.json')['files'])
    verify_files(load(GUARD)['files']);verify_files(load(PG)['files'])
    roster=load(ROSTER)['rows'];checks=audit(roster)
    assert checks==load(ROSTER)['audit']
    from .plan_runner import key,casepath
    rows=csvrows(OUT/'planning/trials.csv')
    reg=csvrows(OUT/'registration/trials.csv')
    assert len(reg)==1368
    assert all(float(z['failed'])==0 for z in reg)
    assert not any(z['rot_deg'] or z['pass'] for z in reg if z['method']=='C')
    for m,rs in (("reg",records('reg')),("plan",roster)):
        for r in rs:
            for n in range(4):
                name=label(r) if m=='reg' else r['scan']
                im,mats=load_scout(packet(m,name,n))
                assert im.shape==(3,161,161)
                motion=movement(m,r['id'] if m=='reg' else key(r),n)
                par=params(motion)
                assert max(abs(motion[:3,3]))<10. and 0<=par['rotation_deg']<10
                if n:
                    assert (n-1)*10/3<=par['rotation_deg']<n*10/3
                if m=='plan':
                    saved=load(casepath(r['scan'],n))
                    if 'error' in saved:continue
                    for a in saved['plans'].values():
                        assert a['views']==3 and a['search']['method']=='three-visible'
    assert len(rows)==sum(len(r['tasks'])*12 for r in roster)
    assert len({(q['scan'],q['task'],q['method'],q['trial']) for q in rows})==len(rows)
    groups={}
    for line in rows:
        groups.setdefault((line['scan'],line['task'],line['trial']),{})[line['method']]=line
    for g in groups.values():
        assert set(g)==set("ABC")
        if any(float(r.get('failure_pct') or 0) for r in g.values()):continue
        a,b,c=[g[m] for m in 'ABC']
        for k in ('fov_u_mm','fov_v_mm','thickness_mm','count','coverage_pct','actual_stack_offset_mm'):assert a[k]==b[k]
        if c['search_apply_pct']=='0.0':
            for k in ('preview','coverage_pct','band_rel_pct','paper_rms_mm','actual_mid_offset_mm'):
                assert a[k]==c[k] or abs(float(a[k])-float(c[k]))<1.e-5
        for v in g.values():
            for key1 in ('coverage_pct','band_rel_pct','slice_rel_pct','paper_5mm_pct','paper_fov_pct','layers_in_actual_pct'):
                if v.get(key1):assert 0.<=float(v[key1])<=100.00001
    summary=load(OUT/'planning/summary.json')
    assert summary['HE']['people']==1 and summary['HE']['scans']==40
    assert summary['paper']['people']<summary['paper']['panels']
    checks.update(reg_people=58,reg_packets=608,reg_moved_log=len(reg),plan_packets=4*len(roster),
        plan_output_rows=len(rows),plan_paired_comparisons=len(groups),reference_panels=summary['paper']['panels'],
        technical_failures=sum(float(a['failure_pct'])>0 for a in rows)//3,registration_lock=sha(FROZEN),planning_lock=sha(PL),
        no_hidden_fields=True,unchanged_fov_AB=True,consistent_fallback=True,rigid_invariance=True)
    save(OUT/'checks.json',checks)
    print(checks)
if __name__=='__main__':
    import sys
    preflight()
    if '--all' in sys.argv:summarize()
