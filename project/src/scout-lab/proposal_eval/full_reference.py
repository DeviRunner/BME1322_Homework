"""An optional full-volume automatic reference for the NFBS box sensitivity only.

The primary NFBS score uses the published manual masks directly. This module
estimates a reference orientation from the unmoved raw image for a secondary
eight-corner analysis. It has no access to scout predictions or manual masks.
"""
from concurrent.futures import ProcessPoolExecutor
import time,sys
import numpy as np
import nibabel as nib
from .acquire import roster,grid,ROOT,LOC,OUT,sha,load,save
from abc_eval.register import full
from simulate import Scanner
def run(r):
    assert r['role']=='nfbs'
    file=ROOT/r['source'];p=LOC/'full_ref'/(r['id']+'.json')
    if p.exists():
        assert load(p)['source']==r['sha']
        return load(p)
    assert sha(file)==r['sha']
    image=nib.load(file)
    values=np.asanyarray(image.dataobj,dtype=np.float32)
    sampled=Scanner(values,grid(image)).volume(1.5)
    del values
    try:
        x=full(*sampled)
        out=dict(source=r['sha'],matrix=x['scanner_from_atlas'],review=bool(x['diagnostics']['review']))
    except (ValueError,RuntimeError,FloatingPointError) as exc:
        out=dict(source=r['sha'],matrix=None,failure=str(exc)[:500],review=True)
    save(p,out,True)
    return out
if __name__=='__main__':
    (LOC/'full_ref').mkdir(exist_ok=True,parents=True)
    people=[r for r in roster() if r['role']=='nfbs']
    assert len(people)==125
    start=time.time()
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv)>1 else 2) as pool:
        all_rows={}
        for i,(r,d) in enumerate(zip(people,pool.map(run,people)),1):
            all_rows[r['id']]=d
            if i%10==0 or i in (1,len(people)):print('C',i,len(people),'sec',round(time.time()-start,1),flush=True)
    save(OUT/'full_reference.json',dict(method='MNI full-volume Mattes MI. NOT manual reference.',cases=all_rows),True)
