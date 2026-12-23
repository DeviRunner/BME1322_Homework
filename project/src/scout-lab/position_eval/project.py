"""Measure labeled points without feeding the reference back into a planner."""
import csv
from statistics import median
import numpy as np
import nibabel as nib
from geometry import points
from references import landmarks
from proposal_eval.acquire import OUT, DATA, grid, roster
from . import LOCK, MAN, ROOT, RES, HERE, GROUP, METHODS, VIEWS, load, sha, verify_files

NAMES = ('AC','PC','Infracollicular sulcus','PMJ','Superior IPF',
         'R superior LMS','L superior LMS','R inferior LMS','L inferior LMS',
         'Culmen','Intermammillary sulcus','R mammillary body','L mammillary body',
         'Pineal gland','R LV at AC','L LV at AC','R LV at PC','L LV at PC',
         'Genu of CC','Splenium of CC','R anterolateral temporal horn','L anterolateral temporal horn',
         'R superior AM temporal horn','L superior AM temporal horn','R inferior AM temporal horn',
         'L inferior AM temporal horn','R IG origin','L IG origin','R ventral occipital horn',
         'L ventral occipital horn','R olfactory fundus','L olfactory fundus')
REGIONS = {'L caudate':11,'R caudate':50,'L putamen':12,'R putamen':51,
           'L thalamus':10,'R thalamus':49,'L hippocampus':17,'R hippocampus':53}


def write(name, rows):
    RES.mkdir(parents=True,exist_ok=True)
    with (RES/name).open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:f'{v:.12g}' if isinstance(v,(float,np.floating)) else v for k,v in row.items()})


def afid():
    verify_files(load(LOCK)['files'])
    verify_files(load(DATA/'fov_lock.json')['files'])
    seal = load(OUT/'plans_seal.json')
    score = load(OUT/'score_seal.json')
    assert sha(OUT/'plans.json')==seal['plans'] and sha(DATA/'fov_lock.json')==seal['protocol']
    assert score['candidates']==sha(OUT/'plans_seal.json') and score['file']==sha(OUT/'fov.csv')
    plans = load(OUT/'plans.json')
    with (OUT/'fov.csv').open(encoding='utf-8-sig',newline='') as f:
        baseline = {(z['packet'],z['view'],z['method']):z for z in csv.DictReader(f)}
    labels = {r['id']:r for r in load(MAN/'manual_subjects.json')}
    rows = roster()
    dev = [r for r in rows if r['role'] in ('train','valid','lhsdev')]
    for role,name in GROUP.items():
        people = sorted((r for r in rows if r['role']==role),key=lambda r:r['id'])
        assert len(people)==20 and len({r['id'] for r in people})==20
        for i,r in enumerate(people,1):
            label = labels[r['id']]
            assert not any(x['sha']==r['sha'] or x['id']==r['id'] for x in dev)
            assert r['cohort']==label['cohort']==name
            assert r['source']==label['source'] and r['sha']==label['sha']==sha(ROOT/r['source'])
            raw = nib.load(ROOT/r['source'])
            f = ROOT/label['reference']
            assert sha(f)==label['label_sha']
            a = points(grid(raw)@np.linalg.inv(raw.affine),landmarks(f))
            assert a.shape==(32,3) and np.isfinite(a).all()
            np.testing.assert_allclose(points(raw.affine@np.linalg.inv(grid(raw)),a),landmarks(f),atol=1e-8)
            assert [t['pose'] for t in r['trials']]==[1,2,3]
            for t in r['trials']:
                k = t['packet']
                yield name,i,t,plans[k],a,None,baseline


def unc():
    verify_files(load(LOCK)['files'])
    verify_files(load(HERE/'unc_seal.json')['inputs'])
    plans = load(HERE/'unc_plans.json')
    labels = {r['scan']:r for r in load(MAN/'plan_subjects.json')['rows'] if r['study']=='UNC'}
    scans = load(HERE/'unc_scans.json')
    ids = sorted({r['id'] for r in scans})
    assert len(ids)==10 and len(scans)==20
    for field in (3,7):
        members = sorted((r for r in scans if r['field']==field),key=lambda r:r['id'])
        assert [r['id'] for r in members]==ids
        for i,r in enumerate(members,1):
            rec = labels[r['scan']]
            assert rec['kind']=='released_aseg' and rec['check_ncc']>.99
            assert r['sha']==rec['image']['sha']==sha(ROOT/r['source'])
            f = ROOT/rec['mask']['path']
            assert sha(f)==rec['mask']['sha']
            raw = nib.load(ROOT/r['source'])
            mask = nib.load(f)
            assert list(mask.shape)==rec['mask']['shape']
            np.testing.assert_allclose(mask.affine,rec['mask']['affine'],atol=1e-5)
            vol = np.asanyarray(mask.dataobj)
            A = grid(raw)@np.linalg.solve(raw.affine,np.asarray(rec['mask_to_native']))
            clouds = [points(A,np.argwhere(vol==code)) for code in REGIONS.values()]
            assert min(map(len,clouds))>0
            a = np.stack([arr.mean(axis=0) for arr in clouds])
            assert np.all(a[::2,0]<a[1::2,0])
            for t in r['trials']:
                yield 'UNC_'+str(field)+'T',i,t,plans[t['packet']],a,clouds,None


def project(a,T,P,wh):
    """Source -> scanner -> screen, plus an independent native-frame check."""
    Q = np.linalg.solve(T,P)
    local = points(np.linalg.inv(Q),a)
    check = (points(T,a)-P[:3,3])@P[:3,:3]
    np.testing.assert_allclose(check,local,atol=1.e-5,rtol=1.e-8)
    np.testing.assert_allclose(points(Q,local),a,atol=1.e-7)
    uv = 50 + local[:,:2]*[100.,-100.]/wh
    return local,uv,Q


def collect(source):
    rows,sections = [],[]
    for cohort,i,t,entry,a,clouds,baseline in source:
        subject = ('UNC' if clouds is not None else cohort)+f'-{i:02d}'
        names = tuple(REGIONS) if clouds is not None else NAMES
        T = np.array(t['M'])
        assert 0<=t['angle']<10 and max(abs(T[:3,3]))<10
        for view in VIEWS:
            candidates = entry['plans'][view]
            assert candidates['fixed']['P']==candidates['adaptive']['P']
            assert candidates['standard']['wh']==candidates['fixed']['wh']
            p0 = np.array(candidates['fixed']['P'])
            for method in METHODS:
                d = candidates[method]
                P,wh = np.array(d['P']),np.array(d['wh'])
                np.testing.assert_allclose(P[:3,:3],p0[:3,:3],atol=1e-7)
                assert abs((P[:3,3]-p0[:3,3])@P[:3,2])<1e-5
                local,uv,Q = project(a,T,P,wh)
                if baseline is not None:
                    z = baseline[t['packet'],view,method]
                    assert int(z['pose'])==t['pose'] and z['cohort']==cohort
                    expected = np.array([float(z[k]) for k in ('width','height','cx','cy','cz','nx','ny','nz','plane')])
                    np.testing.assert_allclose(np.r_[wh,Q[:3,3],Q[:3,2],abs(local[0,2])],expected,atol=1.e-5)
                for j,name in enumerate(names):
                    x,y,z = local[j]
                    u,v = uv[j]
                    key = dict(cohort=cohort,person=subject,pose=t['pose'],view=view,method=method,
                               target=j+1,name=name)
                    rows.append(dict(**key,width_mm=wh[0],height_mm=wh[1],
                                     x_mm=x,y_mm=y,z_mm=z,u_pct=u,v_pct=v,
                                     in_frame=int(0<=u<=100 and 0<=v<=100),central_5mm=int(abs(z)<=2.5),
                                     B_warning=int(bool(entry['bflags'])),B_route=entry['route'],
                                     size_failed=int(bool(d['failure']))))
                    if clouds is None:
                        continue
                    coords = points(np.linalg.inv(Q),clouds[j])
                    np.testing.assert_allclose(coords.mean(axis=0),local[j],atol=1.e-7)
                    section = coords[np.abs(coords[:,2])<=2.5,:2]
                    count = len(section)
                    iu,iv,cut = '','',''
                    if count:
                        iu,iv = 50+section.mean(axis=0)*[100.,-100.]/wh
                        cut = int(np.any(np.abs(section)>wh/2))
                    sections.append(dict(**key,voxels=count,clipped=cut,u_pct=iu,v_pct=iv))
    return rows,sections


def context():
    """Pair the new dispersion endpoint with existing boundary/geometry endpoints."""
    assert sha(OUT/'fov.csv')==load(OUT/'score_seal.json')['file']
    with (OUT/'fov.csv').open(encoding='utf-8-sig',newline='') as f:
        old = list(csv.DictReader(f))
    out = []
    for role,g in GROUP.items():
        for v in VIEWS:
            for m in ('fixed','adaptive'):
                z = [x for x in old if x['role']==role and x['pose']=='1' and x['view']==v and x['method']==m]
                assert len(z)==20 and len({x['id'] for x in z})==20 and all(x['cohort']==g for x in z)
                out.append(dict(cohort=g,view=v,method=m,n_people=len(z),
                    mask_cut_n=sum(int(x['cut']) for x in z),
                    box_cut_n=sum(int(x['box_cut']) for x in z),
                    geometry_pass_n=sum(int(x['geom']) for x in z),
                    mask_margin_MAE_median_mm=median(float(x['mae']) for x in z)))
    write('coverage.csv',out)


def main(include_unc=True):
    rows,_ = collect(afid())
    assert len(rows)==40*3*32*2*3
    write('positions.csv',rows)
    context()
    print('AFID records verified',len(rows),flush=True)
    if include_unc:
        rows,sections = collect(unc())
        assert len(rows)==len(sections)==20*3*8*2*3
        write('unc_positions.csv',rows)
        write('unc_sections.csv',sections)
        print('UNC records verified',len(rows),flush=True)


if __name__=='__main__':
    import sys
    main('--afid-only' not in sys.argv)
