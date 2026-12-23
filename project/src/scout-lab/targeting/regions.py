"""Local atlas matching for any compact target with a mask in the teaching atlas.

Input to this file is limited to template plans, pre-estimated transforms, a
three-scout packet OR a prescribed sparse coronal observation. No native images,
manual points, literature figures, participant identifiers or label maps enter.
"""
from dataclasses import replace
from functools import lru_cache
import base64,gzip,json
import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation
from geometry import ROOT,Stack,points,array,require_rigid
from estimator import validate,atlas_images
from .observe import Request,Observation

@lru_cache(maxsize=1)
def gui_atlas():
    text=(ROOT.parent/"atlas-agent"/"atlas-data.js").read_text(encoding="utf8")
    atlas=json.loads(text.split("globalThis.ATLAS_DATA = ",1)[1].strip().rstrip(";"))
    layers={k:np.frombuffer(gzip.decompress(base64.b64decode(v)),np.uint8).reshape(atlas["shape"],order="F")
            for k,v in atlas["volumes"].items() if k in ("ctx","sub","cerebellum")}
    if atlas["origin"]!=[-91,-126,-72] or atlas["shape"]!=[182,218,182]:
        raise ValueError("Unexpected atlas grid")
    return layers,array(atlas["origin"])

@lru_cache(maxsize=20)
def _coords(source,labels,side):
    layers,origin=gui_atlas()
    volume=layers[source]
    x=np.argwhere(np.isin(volume,np.array(labels,dtype="uint8")))+origin
    if source=="ctx" and side in ("left","right"):
        x=x[x[:,0]<0] if side=="left" else x[x[:,0]>0]
    if len(x)<10:raise ValueError("Empty atlas target")
    if side=="both":
        # Use the actual left/right label identities when available. Never classify a
        # left-labelled voxel as right solely because it lies near the midline.
        if source=="sub" and len(labels)==2:
            a=volume[tuple((x-origin).astype(int).T)]==labels[0]
            groups=[x[a],x[~a]]
            groups.sort(key=lambda g:g[:,0].mean())
        else: groups=[x[x[:,0]<=0],x[x[:,0]>0]]
    else:groups=[x]
    if not all(len(g)>0 for g in groups):raise ValueError("Laterality mismatch")
    return tuple(groups)

def groups(plan):
    t=plan.get("target") or {}
    if not t.get("hasMask"):raise ValueError("No volumetric target is defined")
    return _coords(t["source"],tuple(t["labels"]),t["side"])

def bounds(coords):
    x=np.vstack(coords)
    return x.min(0),x.max(0)

def request(M,plan):
    lo,hi=bounds(groups(plan))
    spans=hi-lo
    if max(spans)>153 or spans[1]>117:raise ValueError("diffuse_target")
    pitch=1.
    fov=2*np.ceil((spans[[0,2]]+38.)/2.)+1
    space=max(2.25,(spans[1]+6.)/8.)
    full=Stack((lo+hi)/2.,array([1,0,0]),array([0,0,1]),array([0,-1,0]),fov,
               9,1.8,5,"coronal_search",None,space-1.8)
    return Request("target",full.transform(M),pitch)

def pixels(M,plan,packet):
    inv=np.linalg.inv(M)
    if isinstance(packet,Observation):
        check=request(M,plan)
        shape,frame=check.stack.pixel_grid(check.pitch)
        actual=packet.request.stack.pixel_grid(packet.request.pitch)
        if (packet.request.kind!="target" or shape!=actual[0] or not np.allclose(frame,actual[1],atol=1.e-5)):
            raise ValueError("Unexpected target packet geometry")
        x=points(inv@frame,np.moveaxis(np.indices(shape),0,-1))
        im=packet.signal
        return x.reshape(-1,3),im.ravel(),np.broadcast_to(np.arange(9),shape).ravel(),False
    if set(packet)!={"images","pixel_to_scanner"}:raise ValueError("Three-scout packet required")
    im,frames=validate(packet["images"],packet["pixel_to_scanner"])
    i,j=np.indices(im.shape[1:])
    pix=np.stack([j,i,np.zeros_like(i)],axis=-1)
    x=np.stack([points(inv@a,pix) for a in frames])
    return x.reshape(-1,3),im.ravel(),np.repeat(np.arange(3),i.size),True

@lru_cache(maxsize=2)
def appearance(sigma):
    v,origin=atlas_images()
    lo=ndi.gaussian_filter(v,sigma)
    # Reduce intensity trends while retaining an intensity cue in homogeneous tissue.
    return lo-.65*ndi.gaussian_filter(v,7.),origin

def weight_map(mask,xyz):
    lo=mask.min(0)-18.
    shape=np.round(mask.max(0)-lo+19).astype(int)
    raw=np.ones(shape,dtype='uint8')
    raw[tuple((mask-lo).astype(int).T)]=0
    dist=ndi.distance_transform_edt(raw)
    return ndi.map_coordinates(dist,(xyz-lo).T,order=1,prefilter=False,cval=1e3)

def lookup(roi,xyz,value,plane,strict):
    center=roi.mean(0)
    width=roi.max(0)-roi.min(0)
    radial=weight_map(roi,xyz)
    hit=radial<1.6 if strict else radial<1.15
    counts=np.bincount(plane[hit].astype(int),minlength=3 if strict else 9)
    seen=np.count_nonzero(counts>=6)
    out=dict(center=center,across_planes=[int(v) for v in counts],observed_planes=int(seen),
             delta=np.zeros(3),scale=np.ones(3),pitch_rad=0.,flags=[])
    if seen<(2 if strict else 3) or hit.sum()<36:
        out["flags"]=["insufficient_intersection"]
        return out
    # Fixed context weights are chosen before fitting and cover the border of the mask.
    take=np.flatnonzero(radial<15.)
    if len(take)>14000:take=take[np.linspace(0,len(take)-1,14000).astype(int)]
    X=xyz[take]-center
    raw=value[take].astype(float)
    w=np.exp(-.5*(radial[take]/6.)**2)
    w/=w.sum()
    if np.sqrt(w@(raw-w@raw)**2)<.025:
        out["flags"]=["low_local_contrast"]
        return out
    # Center/contrast balancing per slice reduces inter-slice bias. The data plane
    # means retain part of their signal to localize the through-plane displacement.
    for p in np.unique(plane[take]):
        sel=plane[take]==p
        raw[sel]-=.65*np.average(raw[sel],weights=w[sel])
    raw-=w@raw
    obs=w*raw/max(np.sqrt(w@(raw*raw)),1e-6)
    # A small shrinkage prior on the displacement and log-scale discourages large
    # changes when the support is sparse. The planner keeps its original FOV and axes.
    use_scale=not strict
    def cost(theta,v,origin,detail=False,sub=1):
        shift=theta[:3]
        zoom=np.exp(theta[3:6]/27) if use_scale else np.ones(3)
        local=Rotation.from_rotvec([theta[6]/28.,0.,0.]).as_matrix() if use_scale else np.eye(3)
        s=slice(None,None,sub)
        pos=(((X[s]-shift)@local)/zoom+(center-origin)).T
        y=ndi.map_coordinates(v,pos,order=1,prefilter=False,output=np.float64,mode='constant',cval=0.)
        ww=w[s]/w[s].sum()
        y-=ww@y
        val=obs[s]/w[s].sum()@y/max(1.e-6,np.sqrt(ww@(y*y)))
        if detail:return float(val)
        return -val+.0017*float(shift@shift)+.0020*float(theta[3:]@theta[3:])
    z=np.zeros(7 if use_scale else 3)
    q=z.copy()
    maxdelta=5. if strict else 9.
    limits=[(-maxdelta,maxdelta)]*3+([(-5.,4.2)]*3+[(-5.,5.)] if use_scale else [])
    for sigma,sub in [(2.3,3),(1.15 if not strict else 1.7,1)]:
        a,origin=appearance(sigma)
        fn=lambda t:cost(t,a,origin,False,sub)
        r=minimize(fn,q,method="L-BFGS-B",bounds=limits,
            options={"eps":.035,"maxiter":22,"maxls":10,"ftol":2.e-6})
        q=r.x
    start=cost(z,a,origin,True)
    end=cost(q,a,origin,True)
    if end<.30:out["flags"].append("low_similarity")
    if end<start+.008:out["flags"].append("insufficient_gain")
    if max(abs(q[:3]))>=maxdelta-.05:out["flags"].append("outside_search")
    out.update(ncc_before=start,ncc_candidate=end,proposed_delta=q[:3],
               proposed_scale=np.exp(q[3:6]/27) if use_scale else np.ones(3),
               proposed_pitch_rad=q[6]/28. if use_scale else 0.)
    if not out["flags"]:
        out.update(delta=out["proposed_delta"],scale=out["proposed_scale"],pitch_rad=out["proposed_pitch_rad"])
    return out

def corrected_groups(plan,matches):
    parts=groups(plan)
    if len(parts)!=len(matches):raise ValueError("Mismatch in mask parts")
    return [((g-array(m["center"]))*array(m["scale"]))@Rotation.from_rotvec([m["pitch_rad"],0.,0.]).as_matrix().T+array(m["center"])+array(m["delta"])
            for g,m in zip(parts,matches)]

def recommend(plan,base,parts):
    # The template's field, thickness and number of slices are unchanged.
    # Local mode moves the entire field. Whole-brain mode moves only the preview.
    if base.basis in {"parallel","perpendicular"}:
        def tilt(parts):
            ang=[]
            for a in parts:
                m=np.cov(a[:,1:].T)
                if np.linalg.eigvalsh(m)[-1]<1.2**2*np.linalg.eigvalsh(m)[0]:return None
                ang.append(np.arctan2(2*m[0,1],m[0,0]-m[1,1]))
            return np.angle(np.exp(1j*np.array(ang)).mean())*.5
        old,new=tilt(groups(plan)),tilt(parts)
        if old is not None and new is not None:
            delta=.5*np.angle(np.exp(2j*(new-old)))
            if abs(delta)<np.deg2rad(12):
                rot=Rotation.from_rotvec([delta,0,0]).as_matrix()
                base=replace(base,v=rot@base.v,n=rot@base.n)
    if plan["scope"]=="target":
        initial=groups(plan)
        axes=np.stack([base.u,base.v,base.n],axis=1)
        pred=np.vstack(parts)@axes
        old=np.vstack(initial)@axes
        mid=lambda x:(x.min(axis=0)+x.max(axis=0))/2
        shift=(mid(pred)-mid(old))@axes.T
        base=replace(base,center=base.center+shift)
    # Select the slice with a broad predicted intersection. Do not optimize against
    # a later observation, any literature illustration or manual segmentation.
    if not any(np.linalg.norm(a.mean(0)-b.mean(0))>1.e-6 or len(a)!=len(b) or
               not np.allclose(a,b) for a,b in zip(parts,groups(plan))):
        return base
    areas=[]
    for g in parts:
        idx=(g-base.center)@base.n/(base.thickness+base.gap)+(base.count-1)/2
        a=np.histogram(idx,np.arange(base.count+1)-.5)[0]
        areas.append(ndi.gaussian_filter1d(a.astype(float),.72))
    score=sum(areas)
    if len(parts)==2 and np.min(areas,axis=0).max()>0:
        score=score+np.min(areas,axis=0)*2
    return replace(base,preview=int(np.argmax(score))+1) if score.max()>0 else base

def locate(M,plan,packet):
    M=require_rigid(M)
    X,y,i,strict=pixels(M,plan,packet)
    matches=[lookup(g,X,y,i,strict) for g in groups(plan)]
    final=corrected_groups(plan,matches)
    template=Stack.from_plan(plan)
    stack=recommend(plan,template,final).transform(M)
    out={"method":"three-visible" if strict else "follow-up",
         "parts":matches,"pose":M,"applied":any(not p["flags"] for p in matches),
         "flags":sorted(set(z for p in matches for z in p["flags"])),
         "estimated_centroids_RAS":[points(M,x.mean(0)) for x in final],
         "scope":plan['scope'],"nominal_center_RAS":points(M,template.center)}
    return stack,out
