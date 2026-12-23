"""Fit site-balanced empirical T1 appearance and a stability-weighted spatial support."""
from pathlib import Path
import numpy as np,nibabel as nib
from scipy import ndimage as ndi
from . import HERE,WORK,ART,ROOT
from .cohort import participants,GROUPS,audit
from .teacher import aligned_path,record
from .collect import sha,read
from simulate import save_nifti
from geometry import read_json,write_json,ATLAS
from train_control import DEV

def trimmed(rows,site,shape):
    good=[]
    for r in rows:
        assert r["site"]==site and r["split"]=="train"
        t=read_json(record(r))
        assert t["id"]==r["id"] and t["split"]=="train" and t["teacher_sha"]==sha(HERE/"teacher.py")
        assert t["aligned_sha"]==sha(aligned_path(r))
        if not t["flags"]:good.append(r)
    n=len(good)
    if n<8:raise ValueError("Too few QC-approved subjects in "+site)
    vols=[np.load(aligned_path(r),mmap_mode="r",allow_pickle=False) for r in good]
    assert all(x.shape==shape for x in vols)
    mu=np.zeros(shape,np.float32)
    sig=np.zeros_like(mu)
    k=max(1,n//10)
    for i in range(0,shape[0],6):
        sl=slice(i,i+6)
        b=np.stack([v[sl] for v in vols],axis=3)
        b.sort(axis=3)
        z=b[:,:,:,k:-k].astype(np.float32)/4096.
        mu[sl]=np.mean(z,axis=3)
        sig[sl]=np.var(z,axis=3)
    print(site,n,"accepted",len(rows)-n,"held out for alignment QC","trim",k,flush=True)
    return ndi.gaussian_filter(mu,.45),sig,good,k

def fit():
    if (HERE/"frozen.json").exists():raise RuntimeError("Locked model. Use a separate copy of generalize for retraining.")
    meta=audit()
    ART.mkdir(exist_ok=True,parents=True)
    old=read_json(ROOT/"models/model.json")
    assert old["mean_sha256"]==sha(ROOT/"models/control_mean.nii.gz")
    assert [r["id"] for r in old["training"]]==list(DEV)
    T=nib.load(ATLAS/"T1w.nii.gz")
    mask=nib.load(ATLAS/"brain.nii.gz")
    assert np.allclose(mask.affine,T.affine)
    rows=participants(("snsx","ixi","ucla"),"train")
    assert sorted(r["id"] for r in rows)==meta["splits"]["train"]
    vol=np.zeros(T.shape,dtype=np.float64)
    second=np.zeros_like(vol);within=np.zeros_like(vol)
    control=[]
    sources={}
    def save(name,v):
        if not np.isfinite(v).all():raise ValueError("Data error "+name)
        f=ART/(name+".nii.gz")
        save_nifti(f,v.astype(np.float32),T.affine)
        sources[name]=sha(f)
    for site in GROUPS:
        subset=[r for r in rows if r["site"]==site]
        mean,var,used,k=trimmed(subset,site,T.shape)
        save(site,mean)
        vol+=mean
        second+=mean.astype(float)**2
        within+=var
        keep=[r["id"] for r in used]
        control.append({"site":site,"n":len(keep),"weight":1./len(GROUPS),"trim":k,"ids":keep,
           "supervision":"manual landmarks" if site=="SNSX" else "3D registration via training-only population",
           "excluded":{r["id"]:read_json(record(r))["flags"] for r in subset if r["id"] not in keep}})
        del mean,var
    vol/=len(GROUPS)
    sigma2=np.maximum(0.,second/len(GROUPS)-vol**2)+within/len(GROUPS)
    del second,within
    save("balanced",vol)
    # Location trust from within-site spread plus between-site mean dispersion.
    # Keep a floor on variable but useful boundaries, de-emphasize scalp and neck.
    scatter=np.sqrt(ndi.gaussian_filter(sigma2.astype(np.float32),2.0))
    m=np.asarray(mask.dataobj,dtype='float32')
    tissue=ndi.gaussian_filter(m,3.0)
    reliable=.35+.65/(1.+(scatter/.155)**2)
    confidence=(.17+.83*tissue)*reliable
    save("support",confidence)
    n=sum(s["n"] for s in control)
    manifest={"version":"C2.1","count":n,"attempted":len(rows),"sites":control,"grid":"MNI152NLin6Asym 1 mm",
        "template":".75 * site-balanced T1 + .25 * MNI, subject scale p93 inside brain, spatial trust estimated from intensity scatter",
        "inputs":{r["id"]:{"sha":read_json(record(r))["source_sha"],"transform":sha(record(r))} for r in rows},
        "artifacts":sources,"original":old["mean_sha256"],"cohort":sha(HERE/"cohort.json"),
        "code":{f:sha(HERE/f) for f in ("teacher.py","fit.py","cohort.py","sampling.py","protocol.json")}}
    assert set(manifest["inputs"]).isdisjoint(meta["splits"]["valid"]+meta["splits"]["test"])
    write_json(ART/"training.json",manifest)
    print("Fitted C2:",n,"of",len(rows),sha(ART/"training.json"),flush=True)
if __name__=="__main__":fit()
