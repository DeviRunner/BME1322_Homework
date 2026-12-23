"""Independent data generation and inference. Write all plans before scoring any published slice or mask."""
import time
from datetime import datetime,timezone
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np,nibabel as nib
from . import WORK,MAN,ROOT,save,load,sha,sign
from .protocol import packet,FROZEN
from .plan_protocol import GUARD,LOCK,ROSTER,PROMPTS,DIR,INPUTS,checked
from .plan_agent import register,prescribe
from .motion import observe
from estimator import load_scout
import argparse
def casepath(scan,t):return DIR/scan/f'{t}.json'
def key(r):return r['scan'] if r['study']=='HE' else r['id']
def predict(r):
    t0=time.time();scan=r['scan']
    obs=ROOT/r['image']['path']
    if r['study']=='ED':
        member=load(obs.with_name(obs.name+'.verified.json'))
        assert r['image']['member']==member['member'] and r['image']['release_md5']==member['archive']
        assert sha(obs)==member['sha']
    else:assert sha(obs)==r['image']['sha']
    slot=sha(LOCK)
    cmds=load(PROMPTS);spec=load(FROZEN)['selection']['B']
    v=None;failures=0
    for t in range(4):
        bank=packet('plan',scan,t);dst=casepath(scan,t)
        if dst.exists():
            check=load(dst)
            assert check['packet']==sha(bank) and check['protocol']==slot
            failures+=int('error' in check);continue
        if not bank.exists():
            if v is None:
                source=nib.load(obs);v=np.asanyarray(source.dataobj,dtype=np.float32)
                assert np.isfinite(v).all() and v.max()>0
                F=source.affine
            # The simulator is the only component here that reads a participant's 3D image.
            measured=observe(v,F,'plan',key(r),t)
            bank.parent.mkdir(exist_ok=True,parents=True)
            with bank.with_suffix('.temp').open('wb') as f:np.savez(f,**measured)
            bank.with_suffix('.temp').replace(bank)
        first=dict(zip(('images','pixel_to_scanner'),load_scout(bank)))
        blob=dict(protocol=slot,packet=sha(bank),trial=t,plans={})
        try:
            result=register(first,spec)
        except (ValueError,RuntimeError,FloatingPointError) as err:
            blob['error']=str(err)[:600]
            save(dst,blob,True);failures+=1
            continue
        blob['registration']=result
        for task in r['tasks']:
            blob['plans'][task]=prescribe(result,cmds[task]['plan'],first)
        save(dst,blob,True)
    return failures,time.time()-t0
def seal(roster):
    paths=[ROSTER,MAN/'ed_alignment.json']
    from .planning_data import audit
    book=load(ROSTER)
    assert audit(roster)==book['audit']
    raw=load(INPUTS)
    matched={r['scan'] for r in roster}
    expected={r['scan'] for r in raw}
    assert matched<=expected
    for r in roster:
        u=next(u for u in raw if u['scan']==r['scan'])
        assert u['tasks']==r['tasks'] and u['id']==r['id'] and u['image']['path']==r['image']['path']
        assert sha(ROOT/r['image']['path'])==r['image']['sha']
    for r in roster:
        for t in range(4):
            bank=packet('plan',r['scan'],t);dst=casepath(r['scan'],t)
            obj=load(dst)
            assert obj['packet']==sha(bank) and obj['protocol']==sha(LOCK)
            if 'error' not in obj:assert set(obj['plans'])==set(r['tasks'])
            paths.extend([bank,dst])
    if GUARD.exists():
        assert sign(paths)==load(GUARD)['files'];return
    save(GUARD,dict(protocol=sha(LOCK),files=sign(paths),utc=datetime.now(timezone.utc).isoformat(),
                   unavailable=sorted(expected-matched)),True)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--available',action='store_true')
    args=parser.parse_args();checked()
    inputs=load(INPUTS)
    if args.available:
        inputs=[r for r in inputs if (ROOT/r['image']['path']).is_file()]
    else:
        roster=load(ROSTER)['rows']
        inputs=[r for r in inputs if r['scan'] in {x['scan'] for x in roster}]
    start=time.time();fail=0
    with ProcessPoolExecutor(args.workers) as pool:
        todo=[pool.submit(predict,r) for r in inputs]
        for i,f in enumerate(as_completed(todo)):
            n,seconds=f.result();fail+=n
            if i==0 or (i+1)%4==0:print(i+1,'/',len(inputs),'failures',fail,'%.1fs'%(time.time()-start),flush=True)
    if args.available:
        print("Available inference jobs stored. Scoring remains disabled until the cohort is sealed.");return
    seal(roster)
    print("All planning outputs sealed",sha(GUARD),"failures",fail)
if __name__=='__main__':main()
