"""Three-plane-only six-DoF slice-to-volume estimation in physical space.

This module knows only the atlas and the supplied image/geometry arrays.
There is no subject file, perturbation, segmentation or AFID input.
"""
from functools import lru_cache
import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation
import nibabel as nib

from geometry import ATLAS,ROOT,array,points,homogeneous,require_rigid,relative_rotation

AXIS_SCALE=60.0       # radius in mm used to condition angular degrees of freedom
MID=np.array([0.,-17.,7.])
SCALES=(5.,2.6,1.35)


def load_scout(path):
    with np.load(path,allow_pickle=False) as f:
        if set(f.files)!={"images","pixel_to_scanner"}:
            raise ValueError("Scout input may contain only three images and their pixel matrices")
        return validate(f["images"],f["pixel_to_scanner"])


def validate(images,mats):
    images=np.asarray(images,dtype=np.float32)
    mats=array(mats)
    if (images.ndim!=3 or images.shape[0]!=3 or min(images.shape[1:])<48 or max(images.shape[1:])>1024
            or mats.shape!=(3,4,4) or not np.isfinite(images).all() or not np.isfinite(mats).all()):
        raise ValueError("Expected three finite 2D scouts and three 4x4 physical affine matrices")
    if not np.allclose(mats[:,3],[0,0,0,1]):
        raise ValueError("Invalid homogeneous matrix")
    w=mats[:,:3,:3]
    d=np.linalg.norm(w,axis=1)
    if (d<.1).any() or (d>20).any() or not np.allclose(d[:,:2],d[0,0],atol=.01):
        raise ValueError("Supply isotropic in-plane millimetre spacing")
    frames=w/d[:,None,:]
    if not np.allclose(frames.transpose(0,2,1)@frames,np.eye(3),atol=1.e-4):
        raise ValueError("Non-orthogonal frame")
    if not np.allclose(abs(frames[:,:,2]),np.eye(3)[::-1],atol=.01):
        raise ValueError("Expected axial, coronal and sagittal scanner planes")
    centers=mats@np.array([(images.shape[2]-1)/2,(images.shape[1]-1)/2,0.,1.])
    if np.max(np.abs(centers[:,:3]))>.05:
        raise ValueError("This model expects all three scout centers at scanner (0,0,0)")
    spread=np.ptp(np.percentile(images,[10,95],axis=(1,2)),axis=0)
    if np.min(spread)<1.e-5:
        raise ValueError("Insufficient scout contrast")
    return images,mats


@lru_cache(maxsize=1)
def atlas_images():
    vol=nib.load(ATLAS/"T1w.nii.gz")
    if vol.shape!=(182,218,182) or not np.allclose(vol.affine[:3,:3],np.eye(3)):
        raise ValueError("Atlas must be the pinned 1 mm MNI grid")
    a=np.ascontiguousarray(vol.dataobj,dtype=np.float32)
    a=np.clip((a-500.)/6900.,0.,1.12)
    return a,vol.affine[:3,3].copy()


@lru_cache(maxsize=2)
def appearance(model):
    a,origin=atlas_images()
    if model not in ("mni","calibrated"):
        raise ValueError("Unknown appearance model")
    # A fixed soft weighting reduces sensitivity to skull size, neck and defacing.
    # All weights are defined in atlas space before seeing the test subject.
    xyz=np.ogrid[:182,:218,:182]
    center=np.array([0.,-16.,-2.])
    radii=[22.,36.,19.] if model=="mni" else [35.,48.,30.]
    weights=np.exp(-.5*sum(((x+origin[i]-center[i])/radii[i])**2
                           for i,x in enumerate(xyz))).astype(np.float32)
    if model=="calibrated":
        trained=nib.load(ROOT/"models/control_mean.nii.gz")
        if not np.allclose(trained.affine,homogeneous(translation=origin)) or trained.shape!=a.shape:
            raise ValueError("Calibrated model grid mismatch")
        a=.75*np.ascontiguousarray(trained.dataobj,dtype=np.float32)+.25*a
        weights+=.035
    return a,weights,origin


@lru_cache(maxsize=6)
def references(sigma,model):
    a,weights,origin=appearance(model)
    return ndi.gaussian_filter(a,sigma),weights,origin


def foreground_center(images,mats):
    """Coarse initialization obtained entirely from the three input slices."""
    summaries=[]
    for im,mat in zip(images,mats):
        y,x=np.where(ndi.gaussian_filter(im,1.25)>.28)
        if len(x)<.028*im.size:
            raise ValueError("Visible anatomy too small")
        xyz=points(mat,np.column_stack([x,y,np.zeros_like(y)]))
        summaries.append(np.percentile(xyz,[1,99],axis=0))
    x=(summaries[0][:,0].mean()+summaries[1][:,0].mean())/2
    y=summaries[0][:,1].mean()
    z=max(summaries[1][1,2],summaries[2][1,2])-78.
    return np.array([x,y,z])


def matrix(q,center):
    r=Rotation.from_euler('xyz',q[3:]/AXIS_SCALE).as_matrix()
    return homogeneous(r,MID+q[:3]-r@center)


def samples(images,mats,sigma,step):
    pix=np.linalg.norm(mats[0,:3,0])
    blur=np.sqrt(max(.01,sigma**2-.8**2))/pix
    xx=ndi.gaussian_filter(images,(0.,blur,blur))[:,::step,::step]
    row,col=np.mgrid[0:images.shape[1]:step,0:images.shape[2]:step]
    indices=np.stack([col,row,np.zeros_like(row)],axis=2).reshape(-1,3)
    xyz=np.array([points(m,indices) for m in mats])
    return xyz,xx.reshape(3,-1).astype(float)


class Similarity:
    """Plane-balanced, spatially weighted normalized cross-correlation."""
    def __init__(self,images,mats,center,sigma,step,model="mni"):
        self.vol,self.mask,self.origin=references(sigma,model)
        xyz,self.obs=samples(images,mats,sigma,step)
        self.relative=np.ascontiguousarray((xyz-center).reshape(-1,3).T)
        self._offset=(MID-self.origin)[:,None]
        self.sigma=sigma
        self.shape=self.obs.shape

    def evaluate(self,q,detail=False):
        r=Rotation.from_euler('xyz',q[3:]/AXIS_SCALE).as_matrix()
        ijk=(r@self.relative)+(self._offset+q[:3,None])
        y=ndi.map_coordinates(self.vol,ijk,order=1,prefilter=False).reshape(self.shape)
        w=ndi.map_coordinates(self.mask,ijk,order=1,prefilter=False).reshape(self.shape)
        w=w.astype(np.float64)
        # Freeze normalization *within* each candidate; each plane has the same vote.
        sums=w.sum(1,keepdims=True)+1.e-8
        x0=self.obs-(w*self.obs).sum(1,keepdims=True)/sums
        y0=y-(w*y).sum(1,keepdims=True)/sums
        num=(x0*w*y0).sum(1)
        den=np.sqrt((x0*x0*w).sum(1)*(y0*y0*w).sum(1)+1.e-9)
        cc=num/den
        if detail:
            return cc
        return -float(cc.mean())


def optimize(objective,q,iterations=34):
    bounds=[(-28.,28.),(-35.,35.),(-35.,35.),
            (-np.deg2rad(57)*AXIS_SCALE,np.deg2rad(40)*AXIS_SCALE),(-28.,28.),(-32.,32.)]
    return minimize(objective.evaluate,q,method="L-BFGS-B",bounds=bounds,
                    options={"maxiter":iterations,"maxls":13,"ftol":2.e-7,"gtol":1.e-5,
                             "eps":.035,"maxcor":9})


def estimate(images,mats,model="mni"):
    raw,mats=validate(images,mats)
    lo,hi=np.percentile(raw,[12,96])
    images=np.clip((raw-lo)/max(hi-lo,1.e-5),0.,1.08)
    center=foreground_center(images,mats)
    obj0=Similarity(images,mats,center,SCALES[0],5,model)
    candidates=[]
    for pitch in [-38.,-17.,4.,23.]:
        q=np.zeros(6)
        q[3]=np.deg2rad(pitch)*AXIS_SCALE
        r=optimize(obj0,q,28)
        candidates.append((float(r.fun),r.x))
    candidates.sort(key=lambda pair:pair[0])
    obj1=Similarity(images,mats,center,SCALES[1],3,model)
    top=candidates[0][1]
    starts=[top]
    for _,q in candidates[1:]:
        if np.linalg.norm(top-q)>3.5:
            starts.append(q)
            break
    if len(starts)==1:
        starts.append(top+array([1.5,-2.,1.,5.,-2.,4.]))
    refined=[optimize(obj1,start) for start in starts]
    refined.sort(key=lambda item:item.fun)
    obj2=Similarity(images,mats,center,SCALES[2],2,model)
    best=optimize(obj2,refined[0].x,34)
    q=best.x
    T=require_rigid(matrix(q,center))
    cc=obj2.evaluate(q,True)
    other=matrix(refined[1].x,center)
    delta=relative_rotation(matrix(refined[0].x,center),other)
    shift=float(np.linalg.norm(points(np.linalg.inv(T),MID)-points(np.linalg.inv(other),MID)))
    flags=[]
    if cc.mean()<.56 or min(cc)<.34:
        flags.append("low_similarity")
    if delta>6. or shift>6.:
        flags.append("initialization_disagreement")
    if not best.success:
        flags.append("optimizer_stopped")
    diag={"model":model,"metric":"mean of three weighted normalized cross-correlations",
          "score":float(cc.mean()),"per_plane":cc,"initial_center":center,"multistart_deg":delta,
          "multistart_shift_mm":shift,"flags":flags,"review":bool(flags)}
    return T,diag

