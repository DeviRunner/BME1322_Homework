"""Pack the physically perturbed training set and estimate per-contrast appearance maps."""
from collections import Counter
import numpy as np,nibabel as nib, time
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
from . import WORK,MODELS,MAN,HERE,ROOT,load,save,sha,sign
from .cohorts import records,ALL,OLD,label
from .prepare import dest,version
from .motion import count
from geometry import points,ATLAS
CATEGORIES=("T1","T2","PD")
MID=np.array([0.,-17.,7.])
PACK=WORK/"learning"
def catalog():
    spec=load(ALL)
    train,dev,reg=[set(spec["participants"][k]) for k in ("train","valid","reg")]
    assert not (train&dev or train&reg or dev&reg)
    allrows=[]
    for mode in ("train","valid"):
        for s in records(mode):
            path=dest(s);m=load(path/"meta.json")
            assert m["version"]==version() and m["split"]==mode and m["id"]==s["id"]
            assert all(sha(path/f)==v for f,v in m["files"].items())
            allrows.append(dict(**s,accepted=m["include"],reason=m["Qc"]["flags"],hash=sha(path/"meta.json"),
                          n=count(mode) if m["include"] else 0))
    save(MAN/"development.json",allrows,True)
    return allrows
def pack(rows,mode):
    use=[r for r in rows if r["split"]==mode and r["accepted"]]
    n=sum(u["n"] for u in use)
    nps=PACK/(mode+"-X.npy")
    x=np.lib.format.open_memmap(nps,dtype=np.uint8,mode='w+',shape=(n,3,161,161))
    targets=[];volumes=[];codes=[];people=[];head=0;mats=None
    maxstep=[];angles=[];move=[]
    for r in use:
        with np.load(dest(r)/"three.npz",allow_pickle=False) as h:
            images=h["images"]
            if mats is None:mats=h["pixel_to_scanner"]
            np.testing.assert_allclose(mats,h["pixel_to_scanner"])
            q=h["scanner_from_atlas"];t=h["motion"]
            assert np.isfinite(images).all() and images.shape==(r["n"],3,161,161)
            lo,hi=np.percentile(images,[12.,96.],axis=(1,2,3),keepdims=True)
            vals=np.clip((images-lo)/np.maximum(hi-lo,1e-6),0.,1.2)
            x[head:head+len(q)]=np.rint(vals*212.5).astype(np.uint8)
            xyz=q[:,:3,:3]@MID+q[:,:3,3]
            rot=Rotation.from_matrix(q[:,:3,:3]).as_rotvec(degrees=True)
            targets.extend(np.column_stack([xyz,rot]))
            maxstep.extend(np.max(abs(t[:,:3,3]),axis=1))
            angles.extend(Rotation.from_matrix(t[:,:3,:3]).magnitude()*180/np.pi)
            move.extend(t[:,:3,3])
            codes.extend([CATEGORIES.index(r["contrast"])]*len(q))
            people.extend([r["id"]]*len(q));volumes.extend([label(r)]*len(q));head+=len(q)
    assert 0<max(maxstep)<10 and 0<max(angles)<10 and head==n
    x.flush();del x
    f=PACK/(mode+"-Y.npz")
    np.savez(f,pose=np.array(targets,dtype="float32"),category=np.array(codes,dtype=np.int64),
             subjects=np.array(people),scans=np.array(volumes),motion=np.array(move),angle=np.array(angles))
    print(mode,n,"from",len(set(people)),"participants","max step",max(maxstep),"max angle",max(angles),flush=True)
    return dict(n=n,participants=len(set(people)),images=len(use),contrast=dict(Counter(u["contrast"] for u in use)),
        min_t=np.min(move,axis=0),max_t=np.max(move,axis=0),max_abs=max(maxstep),
        angle_min=min(angles),angle_max=max(angles),X=sha(nps),Y=sha(f),geometry=mats)
def aligned(r):
    if r["contrast"]=="T1":
        p=OLD/"aligned"/(r["id"]+".npy")
        assert sha(p)==load(OLD/"alignment/train"/(r["id"]+".json"))["aligned_sha"]
        return p
    return dest(r)/"aligned.npy"
def appearance(rows,c):
    ref=nib.load(ATLAS/"T1w.nii.gz")
    mask=np.asarray(nib.load(ATLAS/"brain.nii.gz").dataobj,dtype='float32')
    use=[r for r in rows if r["split"]=="train" and r["accepted"] and r["contrast"]==c]
    bysite=sorted(set(r["site"] for r in use))
    mu=np.zeros(ref.shape,dtype="float64");m2=np.zeros_like(mu)
    detail=[]
    for site in bysite:
        good=[u for u in use if u["site"]==site]
        n=len(good);cut=max(1,n//10)
        assert n>=8
        files=[np.load(aligned(r),mmap_mode="r",allow_pickle=False) for r in good]
        a=np.zeros(ref.shape,np.float32);var=np.zeros_like(a)
        for i in range(0,a.shape[0],6):
            block=slice(i,i+6)
            w=np.stack([f[block] for f in files],axis=3)
            w.sort(axis=3)
            v=w[:,:,:,cut:-cut].astype(np.float32)/4096.
            a[block]=v.mean(axis=3)
            var[block]=v.var(axis=3)
        avg=ndi.gaussian_filter(a,.45)
        mu+=avg;m2+=var.astype(np.float64)+avg.astype(np.float64)**2
        detail.append(dict(site=site,ids=[g["id"] for g in good],n=n,trim=cut))
        del files,a,var,w,v,avg
    mu/=len(bysite)
    spread=np.sqrt(ndi.gaussian_filter(np.maximum(0.,m2/len(bysite)-mu**2).astype("float32"),2.))
    conf=(.17+.83*ndi.gaussian_filter(mask,3.))*(.35+.65/(1.+(spread/.155)**2))
    name=MODELS/(c+"_appearance.npz")
    np.savez_compressed(name,center=mu.astype(np.float16),confidence=conf.astype(np.float16),affine=ref.affine)
    print(c,"template",len(use),"sources",bysite,flush=True)
    return dict(filename=name.name,sha=sha(name),groups=detail)
def main():
    if (MAN/"reg_frozen.json").exists():raise RuntimeError("Locked")
    rows=catalog()
    PACK.mkdir(exist_ok=True,parents=True);MODELS.mkdir(exist_ok=True,parents=True)
    dev={s:pack(rows,s) for s in ("train","valid")}
    np.testing.assert_allclose(dev["train"]["geometry"],dev["valid"]["geometry"])
    refs={c:appearance(rows,c) for c in CATEGORIES}
    save(MODELS/"fit.json",dict(development=dev,subjects=sha(ALL),templates=refs,source=version(),builder=sha(__file__),
         split=sha(MAN/"development.json"),normalization="P12/P96, clip [0, 1.2], uint8",anchor=MID),True)
if __name__=="__main__":main()
