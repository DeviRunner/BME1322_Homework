"""Recreate each visit once and run the 3 automatically selected plans. No labels enter the simulator."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'): os.environ[k]='1'
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import hashlib, json
import numpy as np
from scan_agent.scanner import Visit,new_pose
from .capture import LAB,OUT,PROJECT,read,sha,fixed
from .run import PRED,ARMS

TARGET=LAB/'targeting'
SUBJECTS=[i for i in range(1,21) if i not in (10,12)]
WORK=LAB/'protocol_eval/work/visits'

def run(i):
    subjects=read(TARGET/'extension_predict_sources.json')
    name,=[f for f in subjects if f.startswith('sub-%02d_'%i)]
    source=TARGET/'data/chu'/name,subjects[name]
    q=next(r for r in read(PRED)if r['id']=='CH-EN')
    prev=WORK/f'{i:02}.json'
    if prev.exists():
        saved=read(prev)
        assert saved['seal']==sha(PRED) and len(saved['scans'])==9
        return saved['scans']
    records=[]
    for pose in (1,2,3):
        seed=2026122100+i*10+pose
        visit=Visit(source,np.random.default_rng(seed))
        visit.localize()
        packet=visit.scouts
        assert packet['images'].shape==(3,161,161)
        prevreg=None
        for arm in ARMS:
            plan=q[arm]['plan']
            prescribed=visit.prescribe(plan)
            stack=prescribed['stack']
            image=visit.scan(prescribed['ticket'])
            assert len(image)==np.prod(stack['matrixColumnsRowsSlices'])
            assert packet is visit.scouts and stack['registration']=='B' and stack['strategy']=='C'
            assert stack['basis']==plan['basis'] and stack['target']['key']=='hippocampus'
            if prevreg is not None:np.testing.assert_array_equal(prevreg,stack['atlasToScannerRAS'])
            prevreg=stack['atlasToScannerRAS']
            fields=('atlasToScannerRAS','centerRAS','screenRight','screenUp','sliceDirection','count','preview',
                    'thickness','fov','review','reviewFlags','search','matrixColumnsRowsSlices','plane','basis')
            records.append(dict(person=i,trial=pose,arm=arm,seed=seed,basis=stack['basis'],
                motion=new_pose(np.random.default_rng(seed)).tolist(),scan_hash=hashlib.sha256(image).hexdigest(),
                center=stack['slices'][stack['preview']-1]['centerRAS'],plan={k:stack[k] for k in fields}))
        del visit,packet
    # Strict JSON, no image pixels, raw requests, visit tickets or API credentials.
    saved=json.loads(json.dumps(records,allow_nan=False,default=lambda v:v.tolist()))
    fixed(prev,dict(seal=sha(PRED),scans=saved))
    return saved

def main():
    assert read(OUT/'seal.json')['plans.json']==sha(PRED)
    WORK.mkdir(exist_ok=True,parents=True)
    results={}
    with ProcessPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(run,i):i for i in SUBJECTS}
        for fut in as_completed(futures):
            i=futures[fut];results[i]=fut.result()
            print('Participant %02d'%i,'complete',len(results),'/',len(SUBJECTS),flush=True)
    allrows=[r for i in SUBJECTS for r in results[i]]
    assert len(allrows)==162
    fixed(OUT/'visits.json',allrows)
    fixed(OUT/'visits.lock.json',{'visits.json':sha(OUT/'visits.json'),'plans.json':sha(PRED)})
if __name__=='__main__':main()
