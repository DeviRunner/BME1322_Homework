"""Construct labeled development packets. Refuses benchmark subjects before any file access."""
import argparse,json,time
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import nibabel as nib
from . import HERE,ROOT,DATA,WORK,MAN,MODELS,load,save,sha,sign
from .cohorts import records,rowpath,input_array,label,TRAIN,OLD
from .motion import movement,count,observe
from geometry import require_rigid,relative_rotation,points,ATLAS
from simulate import resample
from functools import lru_cache
DEV=WORK/"development"
def dest(r):return DEV/r["split"]/label(r)
def authorize(r):
    if r["split"] not in {"train","valid"}:raise ValueError("Development split required")
    if r["id"] not in {t['id'] for t in load(TRAIN) if t['split']==r["split"]}:raise ValueError("Unknown ID for split")
@lru_cache(2)
def version():
    return sign([HERE/k for k in ["motion.py","prepare.py","cohorts.py"]]+[ROOT/"simulate.py",ROOT/"targeting/coalign.py",TRAIN])
def fit_label(r,v,F):
    authorize(r)
    key=r["id"]
    t1=load(OLD/"alignment"/r["split"]/(key+".json"))
    assert t1["id"]==key and t1["split"]==r["split"]
    if r["split"]=="train":assert not t1["flags"]
    ref=require_rigid(t1["native_from_atlas"])
    if r["contrast"]=="T1":
        assert t1["source_sha"]==sha(rowpath(r))
        return ref,dict(source=t1["diagnostics"]["kind"],flags=t1["flags"],reference_hash=sha(OLD/"alignment"/r["split"]/(key+".json")))
    from targeting.coalign import solve,small
    t1path=rowpath(dict(r,contrast="T1",origin="prior"))
    assert sha(t1path)==t1["source_sha"]
    step=lambda f:tuple(int(k) for k in np.maximum(1,np.floor(2.1/np.linalg.norm(nib.load(f).affine[:3,:3],axis=0))))
    x=small(t1path,step(t1path));y=small(rowpath(r),step(rowpath(r)))
    A,score=solve(x,y)
    B,rev=solve(y,x)
    M=require_rigid(A@ref)
    g=points(ref,np.stack(np.meshgrid([-35,0,35],[-50,-15,20],[-30,0,30]),-1).reshape(-1,3))
    closure=np.linalg.norm(points(B@A,g)-g,axis=1)
    flags=list(t1["flags"])
    if relative_rotation(B@A,np.eye(4))>3 or np.median(closure)>3 or max(closure)>6:flags.append("pair_disagreement")
    return M,dict(source="T1 frame plus bidirectional multimodal MI",cross= A,reverse=B,mi=score,reverse_mi=rev,
        median_closure_mm=np.median(closure),max_closure_mm=max(closure),flags=flags,reference_hash=sha(OLD/"alignment"/r["split"]/(key+".json")))
def store(r):
    authorize(r)
    t=dest(r)
    f=t/"meta.json"
    if f.exists():
        rec=load(f)
        if rec["source"]!=sha(rowpath(r)) or rec["version"]!=version() or not all(sha(t/k)==sig for k,sig in rec["files"].items()):
            raise RuntimeError("Stale cache "+str(f))
        return rec
    t.mkdir(exist_ok=True,parents=True)
    v,F=input_array(r)
    ref,info=fit_label(r,v,F)
    use=r["split"]=="valid" or not info["flags"]
    rec=dict(**r,source=sha(rowpath(r)),version=version(),native_from_atlas=ref,Qc=info,include=use,files={})
    if use:
        seq=range(1,count(r["split"])+1)
        images=[];mat=[];motion=[]
        for j in seq:
            obs=observe(v,F,r["split"],r["id"],j)
            images.append(obs["images"])
            q=movement(r["split"],r["id"],j)
            mat.append(q@ref);motion.append(q)
        samples=t/"three.npz"
        np.savez(samples,images=np.stack(images),pixel_to_scanner=obs["pixel_to_scanner"],
            scanner_from_atlas=np.stack(mat),motion=np.stack(motion))
        rec["files"][samples.name]=sha(samples)
        if r["split"]=="train" and r["contrast"]!="T1":
            template=nib.load(ATLAS/"T1w.nii.gz")
            mask=np.asanyarray(nib.load(ATLAS/"brain.nii.gz").dataobj)>0
            aligned=resample(v,F,template.shape,ref@template.affine)
            high=np.percentile(aligned[mask],93)
            assert high>0
            packed=np.rint(np.clip(aligned*(.9/high),0,1.25)*4096.).astype(np.uint16)
            np.save(t/"aligned.npy",packed,allow_pickle=False)
            rec["files"]["aligned.npy"]=sha(t/"aligned.npy")
    save(f,rec)
    return rec
def main(contrasts,modes,workers):
    if (MAN/"reg_frozen.json").exists():raise RuntimeError("Training complete and frozen")
    group=[r for m in modes for r in records(m,contrasts==["T1"]) if r["contrast"] in contrasts]
    print("Building development set",len(group),flush=True)
    now=time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs={pool.submit(store,r):label(r) for r in group}
        for i,f in enumerate(as_completed(jobs),1):
            result=f.result()
            if not result["include"]:print("Pair QC exclusion",jobs[f],result["Qc"]["flags"],flush=True)
            if i%8==0 or i==len(jobs):print(i,"/",len(jobs),round(time.perf_counter()-now,1),"s",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--contrast",nargs="+",default=["T1","T2","PD"])
    p.add_argument("--split",nargs="+",choices=["train","valid"],default=["train","valid"])
    p.add_argument("--workers",type=int,default=2)
    a=p.parse_args();main(a.contrast,a.split,a.workers)
