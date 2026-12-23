"""Select only on the 26 development people. Score each person once irrespective of contrast count."""
import time,argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
import numpy as np
from . import MAN,MODELS,HERE,WORK,ROOT,load,save,sha,sign
from .engine import solve_arrays,compare_seed
from .cohorts import records,label
from .prepare import dest
from geometry import Stack,compare
OPTIONS={"A-NMI":('A',1.,'NMI'),"A-NCC":('A',1.,'NCC'),
         "B-0":('B',0.,'NMI'),"B-1":('B',1.,'NMI'),"B-3":('B',3.,'NMI')}
def run(item):
    row,t,v=item
    path=WORK/'tune'/v/(label(row)+'_'+str(t)+'.json')
    source=sign([HERE/x for x in ('engine.py','portable.py','pyramid.py','develop.py')]+
                [MODELS/'cnn/cnn.json',MODELS/'pyramid/index.json'])
    if path.exists() and load(path)['source']==source:return load(path)
    method,w,q=OPTIONS[v]
    stack=Stack.from_plan(load(ROOT/'plans/whole-acpc.json'))
    with np.load(dest(row)/'three.npz',allow_pickle=False) as p:
        ref=p['scanner_from_atlas'][t];x=p['images'][t];m=p['pixel_to_scanner']
    start=time.perf_counter()
    res=solve_arrays(x,m,method,w,q)
    result=dict(variant=v,id=row['id'],contrast=row['contrast'],trial=t+1,seconds=time.perf_counter()-start,source=source)
    pred=res['scanner_from_atlas'];diagnostics=res['diagnostics']
    def metrics(A):
        err=compare(stack.transform(A),stack.transform(ref))
        angle,anchor=compare_seed(A,ref)
        return dict(**err,rot_deg=angle,anchor_mm=anchor,criterion=angle+anchor)
    result.update(**metrics(pred),flags=diagnostics['flags'])
    if method=='B':result.update(cnn=metrics(diagnostics['initial_cnn']),route=diagnostics['contrast_route'])
    save(path,result)
    return result
def mean(rows,key):
    a=defaultdict(list)
    for r in rows:a[r['id']].append(r[key])
    return float(np.mean([np.mean(v) for v in a.values()]))
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--variants',nargs='+',choices=list(OPTIONS),default=list(OPTIONS))
    p.add_argument('--workers',type=int,default=3);p.add_argument('--smoke',action='store_true')
    args=p.parse_args()
    if (MAN/'reg_frozen.json').exists():raise ValueError("Evaluation already locked")
    dev=records('valid')
    if args.smoke:dev=[next(r for r in dev if r['contrast']==c) for c in ('T1','T2','PD')]
    jobs=[(r,t,v) for r in dev for t in ([2] if args.smoke else [2,0,1]) for v in args.variants]
    ts=time.time();done=[]
    with ProcessPoolExecutor(args.workers) as pool:
        futures=[pool.submit(run,z) for z in jobs]
        for f in as_completed(futures):
            r=f.result();done.append(r)
            if args.smoke:print(r['variant'],r['contrast'],'%.1f sec, %.2f deg, %.2f mm'%(r['seconds'],r['rot_deg'],r['anchor_mm']),flush=True)
            if not len(done)%60:print(len(done),'/',len(jobs),'%.1f s'%(time.time()-ts),flush=True)
    answer={}
    for v in args.variants:
        items=[r for r in done if r['variant']==v];stats={}
        for c in ('all','T1','T2','PD'):
            subset=[r for r in items if c=='all' or c==r['contrast']]
            stats[c]={k:mean(subset,k) for k in ('criterion','angle_deg','normal_offset_mm','rot_deg','anchor_mm','corner_rms_mm')}
        answer[v]=stats
        print(v,*(f"{c} {s['criterion']:.3f}" for c,s in stats.items()))
    selected={m:min([v for v in answer if v.startswith(m)],key=lambda v:answer[v]['all']['criterion']) for m in "AB"}
    if not args.smoke and len(args.variants)==len(OPTIONS):
        save(MODELS/"selection.json",dict(score=answer,winner=selected,n=len(done),options=OPTIONS,source=done[0]['source'],
                       rule="Minimum person-averaged 3D orientation (deg) + central anchor displacement (mm) on validation only"))
if __name__=="__main__":main()
