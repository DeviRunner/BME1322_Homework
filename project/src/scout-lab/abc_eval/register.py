"""Make anonymous scout packets, perform each registration independently and seal all predictions before scoring."""
import time,argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
from geometry import require_rigid
from .protocol import FROZEN,GUARD,METHODS,verify,packet,pred
from . import MAN,save,load,sha,sign
from .motion import observe,movement,params,count
from .cohorts import records,label,input_array,rowpath
from .engine import solve_arrays,out
from simulate import Scanner
from estimator import load_scout
from full_model import estimate_3d
from datetime import datetime,timezone

def full(volume,grid):
    # Only the newly rasterized image is visible to the full-volume estimator.
    M,d=estimate_3d(volume,grid,model='mni')
    flags=[]
    if d["multistart_deg"]>6. or d["multistart_shift_mm"]>6.:flags.append("initialization_disagreement")
    d.update(flags=flags,review=bool(flags),model='C')
    return out(M,d)
def run(r):
    name=label(r);fingerprint=sha(FROZEN)
    info=next(x for x in load(MAN/'images.json') if label(x)==name)
    assert sha(rowpath(r))==info['sha']
    n=count('reg')
    keys=[packet('reg',name,t) for t in range(n+1)]
    if not all(p.is_file() for p in keys) or not pred(name,'C').exists():v,F=input_array(r)
    if not all(p.is_file() for p in keys):
        if any(pred(name,m).exists() for m in METHODS):raise ValueError("Partial scout bank with sealed predictions")
        for t,p in enumerate(keys):
            obs=observe(v,F,'reg',r['id'],t)
            p.parent.mkdir(exist_ok=True,parents=True)
            with p.with_suffix('.temp').open('wb') as z:np.savez(z,**obs)
            p.with_suffix('.temp').replace(p)
    inputs=sign(keys)
    for m in METHODS:
        dst=pred(name,m)
        if dst.exists():
            rec=load(dst)
            assert rec['locked']==fingerprint and rec['inputs']==inputs and len(rec['results'])==n+1
            continue
        results=[]
        for t in range(n+1):
            start=time.perf_counter()
            if m=='C':
                grid=Scanner(v,movement('reg',r['id'],t)@F).volume(1.5)
            else:
                im,mats=load_scout(keys[t])
            runstart=time.perf_counter()
            try:
                if m=='C':result=full(*grid)
                else:result=solve_arrays(im,mats,m,**load(FROZEN)['selection'][m])
                require_rigid(result['scanner_from_atlas'])
                result['status']='ok'
            except (ValueError,RuntimeError,FloatingPointError) as e:
                result=dict(status='error',reason=str(e)[:600])
            result['trial']=t;result['seconds']=time.perf_counter()-runstart
            result['with_input_seconds']=time.perf_counter()-start
            results.append(result)
        save(dst,dict(method=m,locked=fingerprint,inputs=inputs,source=info['sha'],results=results),True)
    return sum(x['status']!="ok" for m in METHODS for x in load(pred(name,m))['results'])
def seal():
    files=[]
    for r in records('reg'):
        k=label(r)
        files.extend([packet('reg',k,t) for t in range(4)])
        files.extend([pred(k,m) for m in METHODS])
    assert len(files)==152*7
    if GUARD.exists():
        assert sign(files)==load(GUARD)['files']
        return
    save(GUARD,dict(files=sign(files),protocol=sha(FROZEN),utc=datetime.now(timezone.utc).isoformat()),True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=3)
    args=p.parse_args()
    verify();start=time.time();bad=0;done=0
    allrows=records('reg')
    with ProcessPoolExecutor(args.workers) as pool:
        pending=[pool.submit(run,r) for r in allrows]
        for fut in as_completed(pending):
            bad+=fut.result();done+=1
            if not done%4 or done==1:print(done,'of',len(pending),'technical errors',bad,'%.1fs'%(time.time()-start),flush=True)
    seal()
    print("All registration predictions sealed",sha(GUARD))
if __name__=='__main__':main()
