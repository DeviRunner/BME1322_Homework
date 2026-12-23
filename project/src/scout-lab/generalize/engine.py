"""C2 T1 scout registration. The only per-scan arguments are images and their geometry.
No participant ID, header, site, label map, 3D subject or known motion can enter.
"""
from functools import lru_cache
from pathlib import Path
import numpy as np,nibabel as nib
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
from scipy.optimize import minimize
import estimator as old
from geometry import ATLAS,array,require_rigid,relative_rotation,points,read_json,homogeneous
from . import ART
from fetch_data import digest

NAMES=("SNSX","Guys","HH","IOP","UCLA")
SIGMAS=old.SCALES
MIDDLE=old.MID
TAGS=("T","R","X")

@lru_cache(1)
def shared():
    manifest=read_json(ART/"training.json")
    assert len(manifest["sites"])==5
    for name,h in manifest['artifacts'].items():
        if digest(ART/(name+".nii.gz"))!=h:raise ValueError("Inconsistent model component "+name)
    a,origin=old.atlas_images()
    def read(name):
        v=nib.load(ART/(name+".nii.gz"))
        if v.shape!=a.shape or not np.allclose(v.affine,homogeneous(translation=origin)):raise ValueError("Wrong grid "+name)
        return np.ascontiguousarray(v.dataobj,dtype=np.float32)
    balanced=read("balanced")
    pooled=.75*balanced+.25*a
    # Same spatial weight as the earlier C. The T control changes appearance only.
    xyz=np.ogrid[:182,:218,:182]
    w=np.exp(-.5*sum(((q+origin[i]-[0.,-16.,-2.][i])/[35.,48.,30.][i])**2 for i,q in enumerate(xyz))).astype(np.float32)
    w+=.035
    trust=read("support")
    soft=w*(.25+.75*trust)+.006
    return pooled,w,soft,origin,balanced

def residual(x,lo):
    return (x-lo)/(.35+lo)

@lru_cache(maxsize=3)
def common_level(sigma):
    a,w,soft,origin,_=shared()
    radius=max(8.,sigma*2.)
    y=ndi.gaussian_filter(a,sigma)
    b=ndi.gaussian_filter(a,radius)
    return y,residual(y,b),origin

@lru_cache(maxsize=1)
def source_arrays():
    return tuple(np.ascontiguousarray(nib.load(ART/(k+".nii.gz")).dataobj,dtype=np.float32) for k in NAMES)

@lru_cache(maxsize=1)
def coarse_sources():
    mni,_=old.atlas_images()
    # Compare all source means in identical geometry and intensity units.
    return tuple(ndi.gaussian_filter(.85*a+.15*mni,2.6) for a in source_arrays())

def subject_mixture(weights):
    pooled,_,_,_,bal=shared()
    out=.25*pooled
    for v,w in zip(source_arrays(),weights):out+=(.75*float(w))*v
    return out

class Metric:
    """Plane-balanced global and local contrast correlations on a learned support."""
    def __init__(self,im,mats,center,sigma,step,mode,image=None):
        self.mode=mode
        _,w,soft,origin,_=shared()
        self.mask=w if mode=="T" else soft
        x,self.obs=old.samples(im,mats,sigma,step)
        self.shape=self.obs.shape
        self.relative=np.ascontiguousarray((x-center).reshape(-1,3).T)
        self.offset=(MIDDLE-origin)[:,None]
        self.sigma=sigma
        radius=max(8.,sigma*2.)
        if image is None:self.vol,self.high,_=common_level(sigma)
        else:
            self.vol=ndi.gaussian_filter(image,sigma)
            self.high=residual(self.vol,ndi.gaussian_filter(image,radius))
        if mode!="T":
            _,slow=old.samples(im,mats,radius,step)
            self.detail=residual(self.obs,slow)
        self.mix={5.:.32,2.6:.52,1.35:.54}[sigma] if mode!="T" else 0.
    def indices(self,q):
        r=Rotation.from_euler("xyz",q[3:]/old.AXIS_SCALE).as_matrix()
        return (r@self.relative)+(self.offset+q[:3,None])
    def field(self,buf,idx):
        return ndi.map_coordinates(buf,idx,order=1,prefilter=False).reshape(self.shape)
    def correlation(self,x,y,w,sums):
        x0=x-(w*x).sum(1,keepdims=True)/sums
        y0=y-(w*y).sum(1,keepdims=True)/sums
        num=(x0*w*y0).sum(1)
        den=np.sqrt((x0*x0*w).sum(1)*(y0*y0*w).sum(1)+1.e-9)
        return num/den
    def evaluate(self,q,detail=False):
        g=self.indices(q)
        w=self.field(self.mask,g).astype(np.float64)
        sums=w.sum(1,keepdims=True)+1.e-8
        cc=self.correlation(self.obs,self.field(self.vol,g),w,sums)
        if self.mix:
            extra=self.correlation(self.detail,self.field(self.high,g),w,sums)
            cc=(1.-self.mix)*cc+self.mix*extra
        if detail:return cc
        return -float(cc.mean())
    def select(self,q):
        g=self.indices(q)
        w=self.field(self.mask,g).astype(np.float64)
        sums=w.sum(1,keepdims=True)+1.e-8
        score=array([self.correlation(self.obs,self.field(a,g),w,sums).mean() for a in coarse_sources()])
        prob=np.exp((score-score.max())/.032)
        return score,prob/prob.sum()

def solve_arrays(images,pixel_to_scanner,variant=None,with_parent=False):
    if variant is None:variant=read_json(ART/"selection.json")["selected"]
    if variant not in TAGS:raise ValueError("Unknown C2 variant")
    raw,mats=old.validate(images,pixel_to_scanner)
    lo,hi=np.percentile(raw,[12,96])
    im=np.clip((raw-lo)/max(hi-lo,1.e-5),0.,1.08)
    center=old.foreground_center(im,mats)
    first="T" if variant=="T" else "R"
    initial=Metric(im,mats,center,SIGMAS[0],5,first)
    candidates=[]
    for pitch in (-38.,-17.,4.,23.):
        q=np.zeros(6);q[3]=np.deg2rad(pitch)*old.AXIS_SCALE
        r=old.optimize(initial,q,28)
        candidates.append((float(r.fun),r.x))
    candidates.sort(key=lambda w:w[0])
    mid=Metric(im,mats,center,SIGMAS[1],3,first)
    top=candidates[0][1]
    starts=[top]
    for _,q in candidates[1:]:
        if np.linalg.norm(top-q)>3.5:starts.append(q);break
    if len(starts)==1:starts.append(top+array([1.5,-2.,1.,5.,-2.,4.]))
    both=sorted([old.optimize(mid,x) for x in starts],key=lambda r:r.fun)
    fine=Metric(im,mats,center,SIGMAS[2],2,first)
    best=old.optimize(fine,both[0].x,34)
    pose0,other=[old.matrix(r.x,center) for r in both]
    delta=relative_rotation(pose0,other)
    shift=float(np.linalg.norm(points(np.linalg.inv(pose0),MIDDLE)-points(np.linalg.inv(other),MIDDLE)))
    def pack(solution,metric,name,extra=None):
        T=require_rigid(old.matrix(solution.x,center))
        cc=metric.evaluate(solution.x,True)
        flags=[]
        if cc.mean() < (.56 if name=="T" else .46) or min(cc)<(.34 if name=="T" else .26):flags.append("low_similarity")
        if delta>6. or shift>6.:flags.append("initialization_disagreement")
        if not solution.success:flags.append("optimizer_stopped")
        if extra and extra.get("fallback"):flags.append("unstable_adaptation")
        diag=dict(model="C2-"+name,metric="wNCC" if name=="T" else "weighted global + local NCC",
                  score=float(cc.mean()),per_plane=cc,initial_center=center,multistart_deg=delta,
                  multistart_shift_mm=shift,flags=flags,review=bool(flags))
        if extra:diag["routing"]=extra
        return dict(simulationOnly=True,scanner_from_atlas=require_rigid(np.linalg.inv(T)),atlas_from_scanner=T,diagnostics=diag)
    base=pack(best,fine,first)
    if variant!="X":return base
    fits,weights=mid.select(best.x)
    mixture=subject_mixture(weights)
    adapt0=Metric(im,mats,center,SIGMAS[1],3,"X",mixture)
    adapt1=Metric(im,mats,center,SIGMAS[2],2,"X",mixture)
    a=old.optimize(adapt0,best.x,19)
    b=old.optimize(adapt1,a.x,26)
    move=old.matrix(b.x,center)
    anchor=base["atlas_from_scanner"]
    da=relative_rotation(move,anchor)
    ds=float(np.linalg.norm(points(np.linalg.inv(move),MIDDLE)-points(base["scanner_from_atlas"],MIDDLE)))
    fallback=bool(da>8 or ds>8 or not np.isfinite(b.fun) or b.fun>adapt1.evaluate(best.x)+.0001)
    diag=dict(order=list(NAMES),scores=fits,weights=weights,adjust_deg=da,adjust_mm=ds,fallback=fallback)
    result=pack(best,fine,"X",diag) if fallback else pack(b,adapt1,"X",diag)
    return (result,base) if with_parent else result

def solve(packet,variant=None,with_parent=False):
    x,mats=old.load_scout(packet)
    return solve_arrays(x,mats,variant,with_parent)
