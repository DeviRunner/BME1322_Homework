"""Individual AC, PC and callosal landmark search on nine sagittal observations.

The posterior splenial margin and the inferior AFID 20 are separate targets.
The developmental models store local intensity patterns, no evaluation examples.
"""
import numpy as np
from scipy import ndimage as ndi, signal
from functools import lru_cache
from pathlib import Path
from geometry import ROOT, Stack, array, read_json, points, unit, homogeneous, require_rigid
from .observe import Request

HERE=Path(__file__).resolve().parent
AC=array(read_json(ROOT/"plans/whole-acpc.json")["referencePointsRAS"])
CC=array(read_json(ROOT/"plans/whole-callosal.json")["referencePointsRAS"])
KEYS=("AC","PC","genu","splenium_inferior","splenium_posterior")
STEP=np.array([1.5,.625,.625])
ORIGIN=np.array([-6.,-8.-100*STEP[1],4.-68*STEP[2]])

def request(M):
    plan=Stack(array([0,-8,4]),array([0,-1,0]),array([0,0,1]),array([1,0,0]),
               array([201,137])*STEP[1],9,1.2,5,"midline",None,.3)
    return Request("midline",plan.transform(M),STEP[1])

@lru_cache(maxsize=16)
def templates(exclude=None):
    with np.load(HERE/"model"/"patches.npz",allow_pickle=False) as f:
        if not np.allclose(f['steps'],STEP):raise ValueError("Patch resolution mismatch")
        a,centers=f["examples"],f["anchors"]
    if exclude is not None:
        a,centers=np.delete(a,exclude,axis=0),np.delete(centers,exclude,axis=0)
    a=ndi.gaussian_filter(a,(0,0,0,.50,.50))
    avg=np.sort(a,axis=0)[1:-1].mean(axis=0)
    return avg,np.median(centers,axis=0)

def ncc(observation,patch,weight):
    def cross(x,y):
        return signal.correlate(x,y,mode="valid",method="fft")
    a=observation.astype('float64')
    w=weight/weight.sum()
    q=patch-(patch*w).sum()
    q=q*w/np.sqrt(np.sum(w*q*q)+1e-12)
    std=np.sqrt(np.maximum(cross(a*a,w)-cross(a,w)**2,.0001))
    return cross(a,q)/std

def subvoxel(score,pos):
    i=np.array(pos)
    ans=i.astype(float)
    for k,d in enumerate(score.shape):
        if 0<i[k]<d-1:
            u=i.copy();u[k]-=1
            v=i.copy();v[k]+=1
            x,y,z=score[tuple(u)],score[tuple(i)],score[tuple(v)]
            if 2*y>x+z+1e-8:
                ans[k]+=np.clip(.5*(z-x)/(2*y-x-z),-.5,.5)
    return ans

def match(vol,t,prior,k):
    r=15 if k<2 else 20
    q=t[:,22-r:23+r,22-r:23+r]
    pad=np.array([2,12,12]) if k<2 else np.array([2,17,16])
    half=(np.asarray(q.shape)-1)//2
    i0=np.rint((prior-ORIGIN)/STEP).astype(int)
    lo,hi=i0-half-pad,i0+half+pad+1
    if np.any(lo<0) or np.any(hi>vol.shape):raise ValueError("Bad search area")
    obs=vol[tuple(slice(a,b) for a,b in zip(lo,hi))]
    g=np.mgrid[-2:3,-r:r+1,-r:r+1].transpose(1,2,3,0)*STEP
    widths=[2.3,4.,4.] if k<2 else [2.6,5.1,5.1]
    wt=np.exp(-.5*np.sum((g/widths)**2,axis=-1))
    corr=ncc(obs,q,wt)
    xyz=ORIGIN+(np.moveaxis(np.indices(corr.shape),0,-1)+i0-pad)*STEP
    scales=[2.6,4.0,3.6] if k<2 else [3.,6.,4.9]
    objective=corr-.037*np.sum(((xyz-prior)/scales)**2,axis=-1)
    peak=np.unravel_index(np.argmax(objective),objective.shape)
    found=ORIGIN+(subvoxel(objective,peak)+i0-pad)*STEP
    other=objective[np.linalg.norm(xyz-found,axis=-1)>3.]
    return dict(local=found,score=float(corr[peak]),separation=float(objective[peak]-other.max()),
                boundary=bool(any(i in (0,n-1) for i,n in zip(peak[1:],corr.shape[1:]))))

def symmetry(vol):
    # Estimate a plane x = a + b*(y+10) + c*(z-3) within the measured sagittal packet.
    # Each local estimate minimizes reflected intensity disagreement. Ridge toward the
    # global pose and robust reweighting limit the effect of asymmetric anatomy.
    from scipy.ndimage import uniform_filter
    v=ndi.gaussian_filter(vol,(0.,1.,1.))
    u=np.arange(-2.25,2.26,.25)
    vals=[]
    def interp(x):
        i=(x+6.)/1.5
        a=min(int(i),7)
        return (1.-i+a)*v[a]+(i-a)*v[a+1]
    for pos in u:
        cost=0.
        for d in (1.5,2.5,3.5):
            cost=cost+np.minimum((interp(pos+d)-interp(pos-d))**2,.12)
        vals.append(uniform_filter(cost,21))
    scores=np.stack(vals)[:,16:-16:10,16:-16:10]
    ix=scores.argmin(axis=0)
    disp=u[ix].reshape(-1)
    y,z=np.meshgrid((ORIGIN[1]+STEP[1]*np.arange(vol.shape[1]))[16:-16:10],
                    (ORIGIN[2]+STEP[2]*np.arange(vol.shape[2]))[16:-16:10],indexing="ij")
    X=np.c_[np.ones(y.size),(y.ravel()+10)/35,(z.ravel()-3)/25]
    conf=np.minimum(.12,np.ptp(scores,axis=0)).ravel()
    conf=conf/(conf.mean()+1e-8)
    w=conf.copy()
    for _ in range(4):
        fit=np.linalg.solve((X*w[:,None]).T@X+np.diag([8.,35.,40.]),(X*w[:,None]).T@disp)
        w=conf/(1.+((X@fit-disp)/1.1)**2)
    return fit/np.array([1,35,25])

def plane_x(coef,x):
    return coef[0]+coef[1]*(x[1]+10)+coef[2]*(x[2]-3)

def frame(pair,right):
    anterior=unit(pair[0]-pair[1])
    up=unit(np.cross(right,anterior))
    return np.column_stack((unit(np.cross(anterior,up)),anterior,up))

def detect(M,packet,exclude=None):
    M=require_rigid(M)
    if packet.request.kind!="midline":raise ValueError("Need a midline packet")
    for x,y in zip(request(M).stack.pixel_grid(STEP[1]),packet.request.stack.pixel_grid(packet.request.pitch)):
        if not np.allclose(x,y,atol=1e-5):raise ValueError("Midline geometry does not match the given pose")
    vol=packet.signal[::-1,::-1,:].transpose(2,0,1).copy()
    examples,priors=templates(exclude)
    coef=symmetry(vol)
    matches={}
    for k,key in enumerate(KEYS):
        item=match(vol,examples[k],priors[k],k)
        pt=item["local"].copy()
        pt[0]=plane_x(coef,pt)
        item.update(scanner=points(M,pt),on_plane=pt)
        matches[key]=item
    return dict(plane=coef,landmarks=matches)

def adjust(M,findings,basis):
    if basis not in ("acpc","callosal"):raise ValueError("Unknown reference line")
    acpc=basis=="acpc"
    keys=("AC","PC") if acpc else ("genu","splenium_posterior")
    source=AC if acpc else CC
    hits=[findings["landmarks"][k] for k in keys]
    pair=np.stack([v["on_plane"] for v in hits])
    length=np.linalg.norm(pair[0]-pair[1])
    coef=findings["plane"]
    flags=[]
    if min(v["score"] for v in hits)<(.46 if acpc else .49):flags.append("low_similarity")
    if any(v["boundary"] for v in hits):flags.append("outside_search")
    limits=(19.,36.) if acpc else (52.,92.)
    if not limits[0]<=length<=limits[1]:flags.append("inconsistent_length")
    if np.any(np.abs(pair[:,0])>3.8):flags.append("off_midline")
    if min(v["separation"] for v in hits)<.018:flags.append("ambiguous_peak")
    if flags:
        return M.copy(),flags
    r=frame(pair,[1.,-coef[1],-coef[2]])@frame(source,[1.,0.,0.]).T
    delta=homogeneous(r,pair.mean(0)-r@source.mean(0))
    return require_rigid(M@delta),flags
