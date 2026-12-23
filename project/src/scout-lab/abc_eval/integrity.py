"""Independent post-release sanity checks. No data mutation beyond a single summary."""
from . import MAN,ROOT,OUT,HERE,WORK,load,save,sha,verify_files
from .render import csvrows
from .protocol import packet,verify
from .plan_protocol import checked
from .manual_pack import check as manual_check
from .field_view import check as field_check
from .manual_run import key as manual_key
from collections import defaultdict,Counter
from itertools import combinations
from scipy.spatial.transform import Rotation
import numpy as np,hashlib

def digest(a):return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
def inspect_motion(X,bins):
    assert X.shape==(len(X),4,4) and np.isfinite(X).all()
    assert np.allclose(X[:,3],[0,0,0,1])
    R=X[:,:3,:3];sh=X[:,:3,3]
    np.testing.assert_allclose(R@np.transpose(R,(0,2,1)),np.broadcast_to(np.eye(3),R.shape),atol=1e-6)
    np.testing.assert_allclose(np.linalg.det(R),1.,atol=1.e-6)
    angles=np.degrees(Rotation.from_matrix(R).magnitude())
    assert np.min(angles)>0. and np.max(angles)<10. and np.max(abs(sh))<10.
    edges=np.histogram(angles,bins=bins,range=(0.,10.))[0]
    assert np.max(edges)==np.min(edges)
    return dict(moved=len(X),max_abs_by_axis_mm=np.max(abs(sh),axis=0),rotation_range_deg=[float(min(angles)),float(max(angles))],
       bins=bins,moved_per_bin=int(edges[0]),norm_gt_10=int(sum(np.linalg.norm(sh,axis=1)>10)))
def images(include_field=True):
    cases={}
    ref=None
    bank={}
    for group in ('train','valid'):
        tab=[r for r in csvrows(OUT/'development/volumes.csv') if r['split']==group]
        dev=np.load(WORK/'learning'/(group+'-X.npy'),allow_pickle=False,mmap_mode='r')
        n=len(dev)
        assert dev.shape==(n,3,161,161) and dev.dtype==np.uint8
        idx=[(r['id'],r['source_sha256']) for r in tab]
        with np.load(OUT/'development'/(group+'.npz'),allow_pickle=False) as z:
            G=z['pixel_to_scanner']
            if ref is None:ref=G
            np.testing.assert_allclose(ref,G)
            U=z['motion']
            assert len(U)==len(dev)
            perf=inspect_motion(U,36 if group=='train' else 3)
        bank[group]=dict(ids={r[0] for r in idx},raw={r[1] for r in idx},scouts={digest(x) for x in dev})
        assert len(bank[group]['scouts'])==n
        cases[group]=dict(people=len(bank[group]['ids']),sources=len(bank[group]['raw']),packets=n,**perf)
    groups=[('reg',load(MAN/'images.json')),('plan',load(MAN/'plan_subjects.json')['rows']),
                       ('manual',load(MAN/'manual_subjects.json'))]
    if include_field:groups.append(('field',load(MAN/'field_images.json')))
    for g,items in groups:
        if g=='reg':
            items=[(r['id'],r['id']+'_'+r['contrast'],r['sha']) for r in items if r['split']=='reg']
            motion=load(OUT/'registration/motion.json')
        if g=='plan':
            items=[(r['id'],r['scan'],r['image']['sha']) for r in items]
            motion=load(OUT/'planning/motion.json')
        if g=='manual':
            items=[(r['id'],manual_key(r),r['sha']) for r in items]
            motion={k:d['motion'] for k,d in load(OUT/'manual/reference.json')['cases'].items()}
        if g=='field':
            items=[(r['id'],r['source']+'_'+o,r['sha']) for r in items for o in ('header','grid')]
            motion=load(OUT/'crossfield/motion.json')
        bank[g]=dict(ids={r[0] for r in items},raw={r[2] for r in items},scouts=set())
        transforms=[];count=0
        for pid,scan,_ in items:
            for t in range(4):
                M=np.asarray(motion[scan if g=='plan' else pid][str(t)]['scanner_from_native'])
                if t==0:np.testing.assert_allclose(M,np.eye(4))
                else:transforms.append(M)
                with np.load(packet(g,scan,t),allow_pickle=False) as record:
                    assert set(record.files)=={'images','pixel_to_scanner'}
                    im=record['images']
                    assert np.isfinite(im).all() and im.shape==(3,161,161)
                    np.testing.assert_array_equal(record['pixel_to_scanner'],ref)
                    lo,hi=np.percentile(im,[12.,96.])
                    raw=np.rint(np.clip((im-lo)/np.maximum(hi-lo,1e-6),0.,1.2)*212.5).astype(np.uint8)
                    bank[g]['scouts'].add(digest(raw))
                    count+=1
        cases[g]=dict(people=len(bank[g]['ids']),sources=len(bank[g]['raw']),packets=count,
               repeated_within_group=count-len(bank[g]['scouts']),**inspect_motion(np.stack(transforms),3))
        print(g,cases[g]['people'],count,'packets',flush=True)
    pairs={}
    for k,z in combinations(bank,2):
        v={field:len(bank[k][field].intersection(bank[z][field])) for field in bank[k]}
        assert not any(v.values()),(k,z,v)
        pairs[k+'__'+z]=v
    np.testing.assert_allclose((ref@np.array([80.,80.,0.,1.]))[:,:3],0.,atol=1e-6)
    assert [d['packets'] for d in cases.values()]==[7344,186,608,284,240]+([792] if include_field else [])
    return dict(groups=cases,cross_group_intersections=pairs,scout_pixel_to_scanner=ref,
       limitation='Within the released data, subject keys, native source file SHA-256 and CNN-normalized packet SHA-256 were compared. Different public aliases of a single person across repositories cannot be ruled out. Historical cases were kept separate. No attempt at re-identification.')
def main():
    verify();checked();field_check();manual_check()
    for file in [MAN/'registration_ready.json',MAN/'planning_ready.json',MAN/'registration_results.json',
       MAN/'planning_results.json',MAN/'repeatability.json',OUT/'paper_planes/display_audit.json',
       OUT/'diagnostics/reg_evidence.json',OUT/'diagnostics/evidence.json',OUT/'diagnostics/paired_evidence.json']:
        verify_files(load(file)['files'])
    report=images()
    errors={}
    for group,n in [('verified_reg',1368),('verified_plan',1968),('crossfield',1782)]:
        item=load(OUT/'rescored'/group/'check.json')
        assert item['rows']==n and item['maximum_absolute_difference']<1e-6
        errors[item['kind']]=[n,item['maximum_absolute_difference']]
    item=load(OUT/'manual/rescore.json')
    assert item['trials']==540 and item['max_abs']<1e-6
    errors['manual']=[540,item['max_abs']]
    data=load(OUT/'archive-checks.json')
    assert len(data)==7 and data['inference']['three_previews_reproduced']
    assert load(OUT/'development/reproduction.json')['same_export']
    for path in (HERE/'release').glob('*.zip'):
        d=load(path.with_suffix('.json'))
        assert d['sha256']==sha(path) and any(row.get('sha256')==d['sha256'] for row in data.values())
    report.update(rescored_rows_max_error=errors,normalized_cross_group_packet_duplicates=0,protocols_verified=True,
             released_computations_verified=True,weights_reproduced=True)
    save(OUT/'integrity.json',report)
    print('Cross-checks passed',sum(n for n,x in errors.values()),'rows',len(report['cross_group_intersections']),'pairwise intersections zero.')
if __name__=='__main__':main()
