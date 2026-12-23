"""Extra T1 experiment. Reuse frozen scout-only estimation without modifying proposal_eval."""
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import nibabel as nib
from scipy.spatial.transform import Rotation
from geometry import homogeneous
from simulate import Scanner
from proposal_eval.acquire import DATA, grid, hashkey, roster
from . import ROOT, LOCAL, LOCK, MAN, HERE, METHODS, VIEWS, load, save, sha, sign, verify_files


def inputs():
    # Strip all label paths and geometry from the material for inference.
    dev = [r for r in load(MAN/'images.json') if r['split'] in ('train','valid')] + roster()
    scans = []
    for r in load(MAN/'plan_subjects.json')['rows']:
        if r['study'] != 'UNC':
            continue
        assert r['id'] not in {x['id'] for x in dev}
        assert r['image']['sha'] not in {x['sha'] for x in dev}
        assert r['contrast'] == 'T1'
        item = dict(id=r['id'], scan=r['scan'], field=r['field_T'], source=r['image']['path'],
                    sha=r['image']['sha'], trials=[])
        for t in range(3):
            key = hashkey('UNC|' + r['scan'] + '|' + str(t))
            gen = np.random.default_rng(int(key[:16], 16))
            u = gen.uniform(-10, 10, 3)
            a = gen.normal(size=3)
            angle = gen.uniform(0., 10.)
            M = homogeneous(Rotation.from_rotvec(np.deg2rad(angle)*a/np.linalg.norm(a)).as_matrix(), u)
            item['trials'].append(dict(packet=key[-20:], pose=t+1, angle=angle, M=M.tolist(),
                                       seed=int(key[16:30],16)))
        scans.append(item)
    assert len(scans)==20 and len({x['id'] for x in scans})==10
    assert len({t['packet'] for r in scans for t in r['trials']})==60
    return scans


def acquire(row):
    from abc_eval.engine import solve_arrays
    raw = ROOT/row['source']
    assert sha(raw)==row['sha']
    im = nib.load(raw)
    v = np.asanyarray(im.dataobj, dtype=np.float32)
    assert np.isfinite(v).all() and v.ndim==3 and v.max()>0
    for t in row['trials']:
        k = t['packet']
        obs = Scanner(v, np.array(t['M'])@grid(im)).scout(t['seed'])
        assert set(obs)=={'images','pixel_to_scanner'} and obs['images'].shape==(3,161,161)
        assert np.max(abs(obs['pixel_to_scanner']@[80,80,0,1]-[0,0,0,1]))<1.e-7
        packet = LOCAL/(k+'.npz')
        if not packet.exists():
            np.savez(packet, **obs)
        else:
            with np.load(packet,allow_pickle=False) as z:
                assert all(np.array_equal(v,z[key]) for key,v in obs.items())
        record = LOCAL/(k+'.json')
        if record.exists():
            assert load(record)['input']==sha(packet)
            continue
        b = solve_arrays(obs['images'],obs['pixel_to_scanner'],'B',prior_weight=1.0)
        d = b['diagnostics']
        save(record,dict(input=sha(packet),M=b['scanner_from_atlas'],route=d['contrast_route'],
                         flags=d['flags']),True)
    return row['scan']


def seal(scans):
    from proposal_eval.fit_scout import estimate
    from proposal_eval.prescribe import make
    cal = load(DATA/'calibration.json')
    entries = {}
    seg = load(LOCAL/'segments.json')
    assert seg['weights']==sha(DATA/'scout_support.npz') and seg['script']==sha(HERE/'unc_support.py')
    for row in scans:
        for t in row['trials']:
            k = t['packet']
            b = load(LOCAL/(k+'.json'))
            packet = LOCAL/(k+'.npz')
            f = LOCAL/(k+'.npy')
            assert b['input']==sha(packet)==seg['records'][k]['input']
            assert seg['records'][k]['pred']==sha(f)
            with np.load(packet,allow_pickle=False) as z:
                fit = estimate(np.load(f,allow_pickle=False), z['pixel_to_scanner'], b)
            d = make(b,fit,cal,cal)
            entries[k] = dict(plans={v:{m:d[v][m] for m in METHODS} for v in VIEWS},
                              bflags=b['flags'], route=b['route'], contour_review=fit['review'])
    assert len(entries)==60
    output = HERE/'unc_plans.json'
    save(output, entries, True)
    save(HERE/'unc_seal.json', dict(inputs=sign([LOCK,HERE/'unc.py',HERE/'unc_support.py',
          HERE/'unc_scans.json',output]), segmentation=sha(LOCAL/'segments.json'), n_packets=len(entries)),True)
    print('Frozen UNC scout plans',len(entries), flush=True)


if __name__=='__main__':
    verify_files(load(LOCK)['files'])
    verify_files(load(DATA/'fov_lock.json')['files'])
    verify_files(load(DATA/'acquisition.json')['files'])
    LOCAL.mkdir(exist_ok=True)
    records = inputs()
    save(HERE/'unc_scans.json',records,True)
    if '--seal' in sys.argv:
        seal(records)
    else:
        with ProcessPoolExecutor(3) as pool:
            for i,scan in enumerate(pool.map(acquire,records),1):
                print('Processed scan',i, 'of', len(records),flush=True)
