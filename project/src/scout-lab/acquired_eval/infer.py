"""Use the simulator's B registration and C whole-brain path. Seal before scoring."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import Counter
import argparse,hashlib,time
import numpy as np
import nibabel as nib
from scipy.spatial.transform import Rotation
from proposal_eval.acquire import DATA,roster
from geometry import homogeneous
from simulate import Scanner
from scan_agent.scanner import new_pose,checked_plan,solve_registration,solve_plan
from . import ROOT,HERE,MAN,LOCK,LOCAL,GROUPS,VIEWS,N,SEED,load,save,verify_files,sign,sha


def participants():
    # Retain only image source, identity and source hash. Never access a reference for planning.
    rows = [x for x in roster() if x['role'] in ('nfbs','lhstest','lhsdev','snsx')]
    dev = [x for x in load(MAN/'images.json') if x['split'] in ('train','valid')]
    assert len(rows)==len({x['id'] for x in rows})==len({x['sha'] for x in rows})==sum(N.values())
    assert Counter(x['cohort'] for x in rows)==N
    assert not {x['id'] for x in rows}&{x['id'] for x in dev}
    assert not {x['sha'] for x in rows}&{x['sha'] for x in dev}
    return sorted([dict(id=x['id'],cohort=x['cohort'],source=x['source'],sha=x['sha'],role=x['role']) for x in rows],
                  key=lambda x:(GROUPS.index(x['cohort']),x['id']))


def trial(r,t):
    seed=hashlib.sha256(f"{SEED}|{r['cohort']}|{r['id']}|{t}".encode()).hexdigest()
    g=np.random.default_rng(int(seed[:16],16))
    T=new_pose(g) if t else np.eye(4)
    assert np.max(abs(T[:3,3]))<10 and np.rad2deg(Rotation.from_matrix(T[:3,:3]).magnitude())<10
    return seed[-20:],T,int(g.integers(2**62))


def lock(rows):
    verify_files(load(DATA/'acquisition.json')['files'])
    verify_files(load(DATA/'fov_lock.json')['files'])
    files=[HERE/'__init__.py', HERE/'infer.py', ROOT/'geometry.py',ROOT/'simulate.py',ROOT/'scan_agent/scanner.py',
           ROOT/'scan_agent/indirect.py',DATA/'atlas.json',DATA/'acquisition.json',DATA/'split.json',
           MAN/'images.json',MAN/'manual_subjects.json',ROOT/'abc_eval/engine.py',ROOT/'abc_eval/portable.py',
           ROOT/'abc_eval/models/cnn/portable.npz',ROOT/'abc_eval/models/fit.json',ROOT/'abc_eval/models/pyramid/index.json']
    protocol=dict(
        study='Retrospective. Acquired NIfTI geometry is a proxy for operational practice, not verified manual placement.',
        cohorts=N,views=VIEWS,seed=SEED,participants=rows,
        eligibility='All NFBS, LHSCPD, SNSX historical test only. Distinct from B training and validation by public ID and image SHA. Keep warnings and all native grids.',
        acquisition='T1 source header grid. 000 scanner origin proxy at NIfTI world zero, not the volume centre. No random motion for primary. Three new independent GUI motions for robustness.',
        plan='Frozen B and production solve_plan C, whole brain, no regional search. Use original GUI plans with 3 mm and 220 mm square FOV. Never fit the previous experimental adaptive size/centre estimator.',
        reference='NFBS manual-corrected whole brain mask centroid. LHSCPD and SNSX all 32 manually placed consensus AFIDs. In-plane projection, no clipping or visibility selection. No atlas-derived target.',
        main='Pairwise RMS distance of corresponding positions between different participants in mm. At common native FOV this isolates position/orientation. Three separate cohort tests. Smaller is more consistent, not necessarily correct.',
        methods=['acquired','gui','matched_size'],
        comparisons='Actual GUI normalized position is descriptive because the FOV differs. Matched size changes width and height only. Report warning, central bias, coverage, and evidence limits separately.',
        statistics='Two-sided within-person swaps on difference in squared D. Exact to 20 subjects, otherwise 200000 random swaps plus observed. Holm over 3 cohorts. 20000 paired subject bootstrap percentile intervals on D difference. One participant is one independent unit.',
        controls='Hold-out half and all 40 LHSCPD separately. AC/PC and midline corpus callosum named. Repeated perturbations separately. Agent-native matching uses only the native output size in scoring. Preserve all participants.',
        files=sign(files))
    save(LOCK,protocol,True)


def run_one(r,poses):
    f=ROOT/r['source']
    assert sha(f)==r['sha']
    raw=nib.load(f)
    assert raw.header.get_xyzt_units()[0]=='mm'
    vol=np.asanyarray(raw.dataobj)
    assert vol.ndim==3 and np.isfinite(vol).all()
    p=load(DATA/'atlas.json')[VIEWS[r['cohort']]]['plan']
    checked_plan(p)
    assert p['scope']=='whole' and not p.get('target') and p['fov']==[220,220]
    saved={}
    for t in poses:
        key,T,ns=trial(r,t)
        out=LOCAL/(key+'.json')
        if out.exists():
            assert load(out)['image']==r['sha'] and load(out)['protocol']==sha(LOCK)
            saved[key]=sha(out)
            continue
        # Exactly as in Visit.localize. No reference geometry/target enters either inference function.
        packet=Scanner(vol,T@raw.affine).scout(noise_seed=ns)
        assert set(packet)=={'images','pixel_to_scanner'} and packet['images'].shape==(3,161,161)
        assert np.max(abs(packet['pixel_to_scanner']@[80,80,0,1]-[0,0,0,1]))<1.e-7
        dig=hashlib.sha256(packet['images'].tobytes()+packet['pixel_to_scanner'].tobytes()).hexdigest()
        flags=[]
        mat,review=solve_registration(packet,flags)
        s,route=solve_plan(mat,p,packet)
        assert route=='whole'
        P=homogeneous(np.column_stack((s.u,s.v,s.n)),s.center)
        rec=dict(protocol=sha(LOCK),image=r['sha'],input_hash=dig,pose=t,noise_seed=ns,
                 scanner_from_native=T,scanner_from_atlas=mat,scanner_from_plan=P,wh=s.fov,
                 depth=s.thickness*s.count+(s.count-1)*s.gap,route=route,review=review,flags=flags)
        save(out,rec,True)
        saved[key]=sha(out)
    return saved


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=5)
    parser.add_argument('--phase',choices=['primary','repeat','all'],default='all')
    args=parser.parse_args()
    rows=participants()
    LOCAL.mkdir(parents=True,exist_ok=True)
    lock(rows)
    print('Locked',N,sha(LOCK),flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for phase,poses in [('primary',[0]),('repeat',[1,2,3])]:
            if args.phase not in ('all',phase):
                continue
            st=time.time()
            jobs=[pool.submit(run_one,r,poses) for r in rows]
            signatures={}
            for j,task in enumerate(as_completed(jobs),1):
                signatures.update(task.result())
                if j%20==0 or j==len(rows):
                    print(phase,j,len(signatures),round(time.time()-st,1),'s',flush=True)
            assert len(signatures)==len(poses)*len(rows)
            save(HERE/(phase+'_seal.json'),dict(protocol=sha(LOCK),records=dict(sorted(signatures.items()))),True)
            print('sealed',phase,len(signatures),flush=True)

if __name__=='__main__':
    main()
