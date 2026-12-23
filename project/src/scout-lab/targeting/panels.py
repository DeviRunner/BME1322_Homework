"""Recover published figure levels AFTER lock, by matching paper to released T2.

There is no agent image, score or planned geometry in the correspondence search.
The GEOMETRICALLY nearest already prescribed slice is used later, never the one
looking most like an article panel. Figure images are used under CC BY 4.0.
"""
from functools import lru_cache
from pathlib import Path
import hashlib
import numpy as np
from scipy import ndimage as ndi,signal,optimize
import nibabel as nib
from PIL import Image
from geometry import read_json,write_json
from . import HERE,coalign
from .experiment import RUN,OUT
from .reference_roi import reference
from fetch_data import digest

FIG=HERE/"data/figures"
# All extents are pixel-center spans in the publisher's 1900 px PNGs.
RECT={
    "chu-12":{f"2{c}":(x,378 if j<4 else 1119,457,366)
              for j,(x,c) in enumerate(zip([52,515,977,1440]*2,"cdefghij"))},
    "chu-10":{f"1-{k+1}":(x,1824,402,402) for k,x in enumerate((386,791,1196))}}
def article(sub):
    return FIG/("chu2.png" if sub=="chu-12" else "chu1.png")

@lru_cache(maxsize=2)
def gray(sub):
    with Image.open(article(sub)) as im:
        assert im.width==1900
        return np.asarray(im.convert("L"),dtype=np.float32)

def patch(sub,key):
    i,j,w,h=RECT[sub][key]
    return gray(sub)[j:j+h,i:i+w]

def ncc(x,y):
    x=x.astype(float);y=y.astype(float)
    x-=x.mean();y-=y.mean()
    return float(np.sum(x*y)/(np.sqrt(np.sum(x*x)*np.sum(y*y))+1e-10))

def match3d(v,ref,scale):
    # v is [row, column, coronal]. Restrict label letters and the near-white border.
    h,w=ref.shape
    n=int((h-14)/scale*.5)*2+1
    m=int((w-14)/scale*.5)*2+1
    y,x=np.mgrid[:n,:m]
    py=(y-n//2)*scale+(h-1)/2;px=(x-m//2)*scale+(w-1)/2
    sampled=ndi.map_coordinates(ndi.gaussian_filter(ref,.32*scale),[py,px],order=1)
    wt=np.ones((n,m),np.float32)
    wt[(py<66)&(px<67)]=0.
    wt/=wt.sum()
    a=sampled-(sampled*wt).sum()
    target=wt*a/np.sqrt(np.sum(wt*a*a))
    def cross(k,b):
        return signal.fftconvolve(b,k[::-1,::-1,None],mode='valid',axes=(0,1))
    mu=cross(wt,v)
    var=cross(wt,v*v)-mu*mu
    cc=cross(target,v)/np.sqrt(np.maximum(var,5))
    ij=np.unravel_index(np.argmax(cc),cc.shape)
    return float(cc[ij]),np.array(ij)+[n//2,m//2,0]

@lru_cache(maxsize=4)
def local_field(sub,side):
    label=reference(sub,"hippocampus")
    ix=label["ijk"][label["side"]==side]
    center=np.round(np.median(ix,axis=0)).astype(int)
    center[2]=int((ix[:,2].min()+ix[:,2].max())/2)
    x,y,z=center
    # Symmetric window, all source levels in the target plus anterior/posterior context.
    v=np.asanyarray(nib.load(coalign.volume(sub)).dataobj)
    vol=v[x-68:x+69,y-68:y+69,z-39:z+40].transpose(1,0,2)[::-1]
    return np.ascontiguousarray(vol,dtype=np.float32),center

def refine(ref,v,guess,scale):
    h,w=ref.shape
    y,x=np.mgrid[8:h-8:3,8:w-8:3]
    keep=(x>=65)|(y>=65)
    signal_ref=ref[y[keep],x[keep]]
    yoff=y[keep]-(h-1)/2;xoff=x[keep]-(w-1)/2
    scores=[]
    for z in range(max(0,guess[2]-2),min(v.shape[2],guess[2]+3)):
        plane=v[:,:,z]
        def loss(t):
            yy,xx,s=t
            data=ndi.map_coordinates(plane,[yy+yoff/s,xx+xoff/s],order=1)
            return -ncc(data,signal_ref)
        y0,x0=guess[:2]
        fit=optimize.minimize(loss,[y0,x0,scale],method='L-BFGS-B',
                bounds=[(y0-3,y0+3),(x0-3,x0+3),(scale-.42,scale+.42)],
                options={'eps':.002,'ftol':1e-9,'maxiter':25})
        scores.append((-float(fit.fun),int(z),*fit.x))
    scores.sort(reverse=True)
    return scores[0],scores[0][0]-scores[1][0]

def recover(sub,key,test_sub,side,mirror=False,scales=None):
    v,center=local_field(test_sub,side)
    ref=patch(sub,key)
    if mirror:v=v[:,::-1]
    if scales is None:scales=[5.90] if sub=="chu-12" else [4.6,5.25,5.95,6.65]
    trials=[]
    for s in scales:
        c,pos=match3d(v,ref,s)
        trials.append((c,s,pos))
    cc,s,idx=max(trials,key=lambda a:a[0])
    (best,z,cy,cx,mag),gap=refine(ref,v,idx,s)
    xyz=center+np.array([(cx-68)*(-1 if mirror else 1),68-cy,z-39])
    return dict(panel=key,source=test_sub,side="R" if side else "L",flipped=bool(mirror),
            source_voxel=xyz,source_slice=int(xyz[2]+1),pixel_ratio=mag,ncc=best,adjacent_margin=gap)

def run():
    out={}
    assert (RUN/"manifest.json").exists()
    for sub in RECT:
        out[sub]={}
        for key in RECT[sub]:
            # Coronal display convention in the paper: lateral to the right on the screen.
            # For Fig 1 the caption states left; Fig 2 does not specify a side.
            candidates=[recover(sub,key,sub,0)]
            if sub=="chu-12":candidates.append(recover(sub,key,sub,1,True))
            result=max(candidates,key=lambda v:v["ncc"])
            if result["ncc"]<.78:
                candidates.extend([recover(sub,key,sub,side,flip,[4.2,4.9,5.6,6.3,7.,7.8,8.6])
                                   for side,flip in ([(0,False),(0,True),(1,False),(1,True)] if sub=="chu-12" else [(0,False),(0,True)])])
                result=max(candidates,key=lambda v:v["ncc"])
            # Negative control: wrong subject, same side and display, same scale.
            bad=recover(sub,key,"chu-10" if sub=="chu-12" else "chu-12",int(result["side"]=="R"),
                        result["flipped"],[float(result["pixel_ratio"])])
            result["other_person_ncc"]=bad["ncc"]
            result["figure_sha"]=digest(article(sub))
            print(key,result["side"],"ijk",result["source_voxel"].round(2),
                  "scale, r, margin, wrong",np.round([result["pixel_ratio"],result["ncc"],result["adjacent_margin"],bad["ncc"]],3),flush=True)
            out[sub][key]=result
        write_json(OUT/"panel_correspondences.json",out)

if __name__=="__main__":run()
