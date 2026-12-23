"""Only for full-volume training supervision and separate pseudo-reference analysis.

No subject frames or landmarks are included in the three-image estimator.
The identical multi-start MI algorithm uses the archived development population
target for fitting. Held out new subjects use a separate MNI-only registration.
"""
from concurrent.futures import ProcessPoolExecutor,as_completed
import time,argparse,collections
import numpy as np,nibabel as nib
from scipy import ndimage as ndi
from . import HERE,ROOT,WORK
from .collect import sha,read
from .cohort import load,participants,path
from geometry import ATLAS,array,write_json,read_json,points,require_rigid,relative_rotation
from full_model import fixed_inputs,moving_inputs,solver
from simulate import resample
from train_control import DEV,aligned as aligned_annotated
from functools import lru_cache

def record(row):return WORK/"alignment"/row["split"]/(row["id"]+".json")
def aligned_path(row):return WORK/"aligned"/(row["id"]+".npy")
@lru_cache(None)
def grid():
    ref=nib.load(ATLAS/"T1w.nii.gz")
    old=nib.load(ROOT/"models/control_mean.nii.gz")
    mask=nib.load(ATLAS/"brain.nii.gz")
    assert np.allclose(ref.affine,old.affine) and np.allclose(ref.affine,mask.affine)
    x,y,z=np.ogrid[-91:91:2,-126:92:2,-72:110:2]
    c=(x/48)**2+((y+16)/58)**2+((z-0)/44)**2<=1
    brain=np.asarray(mask.dataobj)[::2,::2,::2]>0
    prior=np.asarray(old.dataobj)[::2,::2,::2]
    atlas=np.asarray(ref.dataobj)[::2,::2,::2].astype(np.float32)
    return ref.shape,ref.affine,brain,c,prior,atlas

def local_corr(a,b,c):
    def high(v):
        v=np.array(v,dtype=np.float32)
        x=(ndi.gaussian_filter(v,.85)-ndi.gaussian_filter(v,4))[c].astype(float)
        x-=np.mean(x)
        return x/max(np.linalg.norm(x),1e-8)
    return float(high(a)@high(b))

def fit_frame(v,f,train):
    # A full-volume reference has no access to scout estimates.
    main="learned" if train else "mni"
    check="mni" if train else "learned"
    mov,c=moving_inputs(v,f)
    def candidates(model,angles):
        ref,mask=fixed_inputs(model)
        return sorted([solver(ref,mask,mov,c,deg) for deg in angles],key=lambda s:-s[0])
    q=candidates(main,[-12.,9.,30.])
    score,M=q[0]
    M=require_rigid(M)
    # Cross-template disagreement is a QC flag; it is never an optimization signal.
    ctlpose=candidates(check,[0.,25.])[0][1]
    angles=relative_rotation(M,ctlpose)
    shifts=float(np.linalg.norm(points(M,[0,-15,0])-points(ctlpose,[0,-15,0])))
    return M,dict(kind="full3D_MI_"+main,mi=score,alt_deg=angles,alt_mm=shifts,
                  start_deg=relative_rotation(M,q[1][1]),start_mm=float(np.linalg.norm(M[:3,3]-q[1][1][:3,3])))

def align(row):
    train=row["split"]=="train"
    rec=record(row)
    if rec.exists() and (not train or aligned_path(row).is_file()):
        prev=read_json(rec)
        if prev.get("teacher_sha")!=sha(__file__) or prev["source_sha"]!=sha(path(row)):raise ValueError("Stale registration")
        return prev
    shape,template,brain,central,prior,atlas=grid()
    if row["site"]=="SNSX":
        assert train and row["id"] in DEV
        from references import manual
        _,M=manual(row["id"],np.eye(4))
        raw=aligned_annotated(row["id"],template,shape)
        diag=dict(kind="manual_AFIDs",alt_deg=0.,alt_mm=0.)
    else:
        v,f=load(row)
        M,diag=fit_frame(v,f,train)
        if train:
            raw=resample(v,f,shape,M@template)
        else:
            raw=resample(v,f,brain.shape,M@template@np.diag([2.,2.,2.,1.]))
        del v
    a=raw[::2,::2,::2] if train else raw
    high=float(np.percentile(a[brain],93))
    b=float(np.percentile(a[brain],50))
    if high<=1e-7:raise ValueError("No signal "+row["id"])
    cg=local_corr(a,prior,central)
    ca=local_corr(a,atlas,central)
    frac=float((a[brain]>.12*high).mean())
    flags=[]
    if row["site"]!="SNSX":
        if max(cg,ca)<.22 or frac<.77:flags.append("insufficient_anatomy")
        if diag["alt_deg"]>8 or diag["alt_mm"]>8:flags.append("template_disagreement")
        if diag["start_deg"]>10 or diag["start_mm"]>10:flags.append("unstable_fit")
    result=dict(id=row["id"],site=row["site"],split=row["split"],source_sha=sha(path(row)),teacher_sha=sha(__file__),
                native_from_atlas=M,diagnostics=diag,local_ncc_control=cg,local_ncc_mni=ca,signal_fraction=frac,
                flags=flags,brain_median=b,brain_p93=high)
    if train:
        # Winsorize each individual and use a common tissue scale.
        # Do not clip away the cold portion of the FOV.
        out=aligned_path(row);out.parent.mkdir(exist_ok=True,parents=True)
        x=np.rint(np.clip(raw*(.9/high),0.,1.25)*4096.).astype(np.uint16)
        temp=out.with_suffix(".pending")
        with temp.open("wb") as h:np.save(h,x,allow_pickle=False)
        temp.replace(out)
        result["aligned_sha"]=sha(out)
    write_json(rec,result)
    return result

def run(sources,split,workers):
    rows=participants(sources,split)
    assert all(r["split"]==split for r in rows)
    if split=="test":
        assert (HERE/"frozen.json").is_file() and (WORK/"test"/"committed.json").is_file()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs={pool.submit(align,r):r["id"] for r in rows}
        records=[]
        for job in as_completed(jobs):
            try:r=job.result()
            except Exception as e:
                print("FAILED",jobs[job],type(e).__name__,str(e)[:360],flush=True)
                raise
            records.append(r)
            print(r["id"],"NCC",round(r["local_ncc_control"],2),round(r["local_ncc_mni"],2),
                "tissue",round(r["signal_fraction"],2),"alt",round(r["diagnostics"]["alt_deg"],1),round(r["diagnostics"]["alt_mm"],1),r["flags"],flush=True)
    print(len(records),"alignments;",sum(bool(r['flags']) for r in records),"flagged")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("split",choices=["train","valid","test"])
    p.add_argument("--sources",nargs="+",choices=["ucla","ixi","snsx"],default=["ucla","ixi","snsx"])
    p.add_argument("--workers",type=int,default=2)
    args=p.parse_args()
    run(args.sources,args.split,args.workers)
