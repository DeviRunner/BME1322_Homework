"""Two image-only estimators. No access to subjects, test sets, original volumes, labels or motion."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
from scipy.special import xlogy
from functools import lru_cache
from geometry import points,relative_rotation,require_rigid
import estimator as old
from . import portable
from .pyramid import STRIDE,readlevel

def cc(x,y,w,den):
    x0=x-(w*x).sum(1,keepdims=True)/den
    y0=y-(w*y).sum(1,keepdims=True)/den
    return (w*x0*y0).sum(1)/np.sqrt((w*x0**2).sum(1)*(w*y0**2).sum(1)+1.e-10)

class NMI:
    """Separate Parzen-smoothed normalized mutual information in each 2D plane."""
    def __init__(self,x,bins):
        self.b=bins
        i=np.arange(bins)
        kernel=np.exp(-.5*((i[None,:]-i[:,None])/.70)**2)
        self.g=kernel/kernel.sum(0)
        # The scanner image is fixed. Only the interpolated template axis changes.
        self.idx=bins*np.rint(x*((bins-1)/1.08)).astype(np.int64)
        self.idx+=bins*bins*np.arange(3)[:,None]
    def __call__(self,y,w):
        b=self.b
        f=np.clip(y*((b-1)/1.08),0.,b-1.0001)
        a=f.astype(np.int64)
        idx=(self.idx+a).ravel()
        top=(f-a)*w
        h=np.bincount(idx,(w-top).ravel(),3*b*b)+np.bincount(idx+1,top.ravel(),3*b*b)
        h=self.g@h.reshape(3,b,b)@self.g.T
        h=h/(h.sum((1,2),keepdims=True)+1.e-12)
        ent=lambda t:-xlogy(t,t).sum(-1)
        return (ent(h.sum(1))+ent(h.sum(2)))/(ent(h.reshape(3,-1))+1.e-10)-1.

class Metric:
    def __init__(self,im,mats,center,level,c,prior=None,prior_weight=1.,criterion='NMI'):
        sig=old.SCALES[level];self.step=STRIDE[level]
        self.vol=readlevel(c,level)
        sampling=(5,3,2)[level]
        xyz,self.x=old.samples(im,mats,sig,sampling)
        self.d=np.ascontiguousarray((xyz-center).reshape(-1,3).T/self.step)
        self.offset=(old.MID-old.atlas_images()[1])[:,None]
        self.base=c=='MNI';self.cc_only=criterion=='NCC'
        self.prior=prior;self.coef=prior_weight
        if self.base:
            self.nmi=NMI(self.x,(16,20,24)[level])
        else:
            _,slow=old.samples(im,mats,max(8.,2.*sig),sampling)
            self.detail=(self.x-slow)/(.35+slow)
            self.mix=(.32,.52,.54)[level]
    def evaluate(self,q,detail=False):
        r=Rotation.from_euler('xyz',q[3:]/old.AXIS_SCALE).as_matrix()
        idx=r@self.d+(self.offset+q[:3,None])/self.step
        def interp(buf):
            return ndi.map_coordinates(buf,idx,order=1,prefilter=False,output=np.float64).reshape(self.x.shape)
        y=interp(self.vol[0]);w=interp(self.vol[1])
        sums=w.sum(1,keepdims=True)+1.e-9
        global_cc=cc(self.x,y,w,sums)
        penalty=0.
        if self.base:
            score=global_cc if self.cc_only else 4.*self.nmi(y,w)+.22*global_cc
        else:
            fine_cc=cc(self.detail,interp(self.vol[2]),w,sums)
            score=global_cc*(1.-self.mix)+fine_cc*self.mix
            if self.prior is not None:
                # Prior defined about the predicted anchor, in physical mm and radians*60.
                penalty=self.coef*np.sum(((q-self.prior)/[4.,5.,5.,6.,5.,6.])**2)*.006
        if detail:return score
        return -float(score.mean())+penalty

def pre(im):
    lo,hi=np.percentile(im,[12,96])
    return np.clip((im-lo)/max(hi-lo,1.e-5),0.,1.08)
def out(M,diag):
    return dict(simulationOnly=True,scanner_from_atlas=require_rigid(M),
                atlas_from_scanner=require_rigid(np.linalg.inv(M)),diagnostics=diag)
def compare_seed(seed,pose):
    return relative_rotation(seed,pose),float(np.linalg.norm(points(seed,old.MID)-points(pose,old.MID)))
def solve_arrays(images,pixel_to_scanner,method,prior_weight=1.,criterion='NMI'):
    im,mats=old.validate(images,pixel_to_scanner)
    x=pre(im)
    prior=None;extra={};flags=[]
    if method=="A":
        c="MNI";center=old.foreground_center(x,mats)
        candidates=[]
        for pitch in (-38.,-17.,4.,23.):
            q=np.zeros(6);q[3]=np.deg2rad(pitch)*old.AXIS_SCALE
            candidates.append(q)
        name="fixed MNI wNCC" if criterion=="NCC" else "fixed MNI, Parzen NMI + global NCC"
    elif method=="B":
        seed,c,prob=portable.infer(im,mats)
        center=points(seed,old.MID)
        prior=np.r_[np.zeros(3),Rotation.from_matrix(seed[:3,:3].T).as_euler("xyz")*old.AXIS_SCALE]
        candidates=[prior,prior+[0.,0.,0.,-13.,0.,0.],prior+[0.,0.,0.,13.,0.,0.]]
        extra=dict(initial_cnn=seed,contrast_route=c,probability=prob)
        if max(prob)<.65:flags.append("ambiguous_contrast")
        name="CNN pose + learned global/local NCC"
    else:raise ValueError("A or B expected")
    def metric(l):return Metric(x,mats,center,l,c,prior,prior_weight,criterion)
    init=metric(0)
    coarse=sorted([old.optimize(init,p,28) for p in candidates],key=lambda r:r.fun)
    top=coarse[0].x
    other=next((r.x for r in coarse[1:] if np.linalg.norm(top-r.x)>3.5),None)
    if other is None:other=(prior if prior is not None else top+np.array([1.5,-2.,1.,5.,-2.,4.]))
    mid=metric(1)
    sols=sorted([old.optimize(mid,p) for p in (top,other)],key=lambda r:r.fun)
    a,b=[np.linalg.inv(old.matrix(r.x,center)) for r in sols]
    delta,shift=compare_seed(a,b)
    fine=metric(2)
    best=old.optimize(fine,sols[0].x,36)
    M=np.linalg.inv(old.matrix(best.x,center))
    values=fine.evaluate(best.x,detail=True)
    if method=='B':
        angle,offset=compare_seed(M,seed)
        extra.update(cnn_delta_deg=angle,cnn_delta_mm=offset)
        if angle>8. or offset>8.:flags.append("large_refinement")
    if delta>6. or shift>6.:flags.append('initialization_disagreement')
    minimum=.24 if method=='A' and criterion=="NMI" else .43
    if np.mean(values)<minimum or np.min(values)<.60*minimum:flags.append('low_similarity')
    if not best.success:flags.append("optimizer_stopped")
    return out(M,dict(model=method,metric=name,score=float(np.mean(values)),per_plane=values,
               initial_center=center,multistart_deg=delta,multistart_shift_mm=shift,
               flags=flags,review=bool(flags),**extra))
def solve(packet,method):
    return solve_arrays(*old.load_scout(packet),method)
