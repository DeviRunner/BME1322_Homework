"""Independent post-primary cross-field challenge. It does not feed back to training or either main set."""
import argparse,time,hashlib
from datetime import datetime,timezone
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
from . import HERE,WORK,DATA,OUT,MAN,load,save,sha,verify_files,sign
from .leiden import INDEX,MD5,SIZE,Z
from .field_source import SOURCE,CATALOG,SETUPS,CONTRAST,ORIGINS,cohort,prep,config,load_image,path
from .protocol import verify,FROZEN,packet,GUARD as ORIGINAL
from .motion import movement,params,observe
from .engine import solve_arrays
from .register import full
from estimator import load_scout
from geometry import require_rigid
from simulate import Scanner
LOCK=MAN/'field_frozen.json'
GUARD=MAN/'field_ready.json'
BASE=WORK/'crossfield'
RUNS=BASE/'cases'
DST=OUT/'crossfield'
def key(r,origin):return r['source']+'_'+origin
def prediction(r,origin):return RUNS/(key(r,origin)+'.json')
def cases(r,origin):return [packet('field',key(r,origin),i) for i in range(4)]
def verify_design():
    verify()
    spec=load(LOCK)
    assert spec['original_protocol']==sha(FROZEN) and spec['original_predictions']==sha(ORIGINAL)
    verify_files(spec['files'])
def freeze():
    if LOCK.exists():verify_design();return
    verify()
    assert not RUNS.exists()
    save(CATALOG,cohort(),True)
    controls=[HERE/(f+'.py') for f in ('field_source','field_runner','field_scores')]
    save(LOCK,dict(utc=datetime.now(timezone.utc).isoformat(),original_protocol=sha(FROZEN),original_predictions=sha(ORIGINAL),
      files=sign([INDEX,CATALOG,MAN/'intended_plan_inputs.json',*controls]),
      primary_results_already_seen=True,
      role="Secondary only. Frozen A B C. No selection, no change of principal endpoints, weights or registrations. No pooling with the main or planning tests.",
      source="10.5281/zenodo.15862148, v3, archive MD5 "+MD5,
      sample="All 11 volunteers with 3T and 64 mT. For low field take first session, first run. 3T includes both original highres and lowres series labels. T1w, T2w, FLAIR all included. FLAIR and 64 mT are unseen domains.",
      motion="Same four poses across all field/sequence settings of one participant, using reg motion generator with a disjoint key. Identity for relative recovery only, three random moves for endpoints. Same seeded noise across scanners.",
      origins="Both defined before prediction. Header means original NIfTI world (0,0,0), same as primary. Grid means translate by minus the physical center of the released grid before applying the known motion. Changes origin only, uses neither pixels nor anatomy. Does not establish magnet isocenter.",
      agreement="Compare A and B against the independent C for each perturbed volume. Primary AC-PC thresholds and known movement errors unchanged. C reliability warning and reference sensitivity reported.",
      paired="Summarize each protocol and sequence separately. Compute within-person differences of lf vs lr, hr vs lr, grid vs header. Equal-weight subjects. Exploratory 95% bootstrap by subject, no test of pure field-strength causality.",
      limitations="These are simulated scouts from released reconstructed images. The real 64mT localizer series is not used. Protocol, manufacturer, voxel spacing, FOV, visit and available contrast can all vary."),True)
    print('Extra protocol frozen',sha(LOCK))
def predict(r):
    v=None;lock=sha(LOCK);errs=0
    for origin in ORIGINS:
        p=prediction(r,origin);infiles=cases(r,origin)
        if p.exists():
            o=load(p)
            assert o['protocol']==lock and o['inputs']==sign(infiles) and o['source_sha']==r['sha']
            errs+=o['failures'];continue
        if v is None:v=load_image(r)
        F,adj=config(r,origin)
        rec={m:[] for m in 'ABC'};fail=0
        spec=load(FROZEN)['selection']
        for t,f in enumerate(infiles):
            simulated=observe(v,F,'reg',r['id'],t)
            if not f.exists():
                f.parent.mkdir(parents=True,exist_ok=True)
                with f.with_suffix('.tmp').open('wb') as stream:np.savez(stream,**simulated)
                f.with_suffix('.tmp').replace(f)
            x,G=load_scout(f)
            np.testing.assert_array_equal(x,simulated['images'])
            np.testing.assert_array_equal(G,simulated['pixel_to_scanner'])
            for m in 'ABC':
                grid=Scanner(v,movement('reg',r['id'],t)@F).volume(1.5) if m=='C' else None
                st=time.perf_counter()
                try:
                    out=full(*grid) if m=='C' else solve_arrays(x,G,m,**spec[m])
                    require_rigid(out['scanner_from_atlas'])
                    out['status']='ok'
                except (ValueError,RuntimeError,FloatingPointError) as e:
                    out=dict(status='error',reason=str(e)[:600]);fail+=1
                out['seconds']=time.perf_counter()-st;out['trial']=t
                rec[m].append(out)
        save(p,dict(protocol=lock,inputs=sign(infiles),source_sha=r['sha'],origin_from_native=adj,results=rec,failures=fail),True)
        errs+=fail
    return errs
def seal():
    files=[SOURCE]
    rows=load(SOURCE)
    for r in rows:
        assert sha(path(r))==r['sha']
        for frame in ORIGINS:
            target=prediction(r,frame);inputs=cases(r,frame)
            o=load(target)
            assert o['protocol']==sha(LOCK) and o['inputs']==sign(inputs) and o['source_sha']==r['sha']
            assert all(len(o['results'][m])==4 for m in 'ABC')
            files.extend([target,*inputs])
    sig=sign(files)
    assert len(sig)==991
    if GUARD.exists():assert sig==load(GUARD)['files']
    else:save(GUARD,dict(utc=datetime.now(timezone.utc).isoformat(),protocol=sha(LOCK),files=sig),True)
    print('All 792 supplementary packets sealed',sha(GUARD))
def main():
    prs=argparse.ArgumentParser()
    prs.add_argument('--available',action='store_true');prs.add_argument('--freeze',action='store_true')
    prs.add_argument('--workers',type=int,default=3);args=prs.parse_args()
    freeze()
    if args.freeze:return
    start=time.time()
    rows=prep(not args.available)
    fails=0
    with ProcessPoolExecutor(args.workers) as pool:
        futures=[pool.submit(predict,r) for r in rows]
        for j,f in enumerate(as_completed(futures),1):
            fails+=f.result()
            if j==1 or j%5==0 or j==len(rows):print(j,'/',len(rows),'technical failures',fails,'seconds',round(time.time()-start),flush=True)
    if not args.available:seal()
if __name__=='__main__':main()
