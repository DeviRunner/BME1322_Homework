"""Recover the source plane of Tullo et al. Fig.3 using a figure-only reference fit.

Fit released, unmodified label maps to the lower row of the paper. Check the
result against a different signal: the upper row's actual T1 intensities.
No planned plane is read by this script. There is no search against agent output.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi,optimize
from .panels import FIG,ncc
from .reference_roi import zip_labels
from .sources import scan_path,read_minc
from .experiment import RUN,OUT
from geometry import points,read_json,write_json

# left, width, horizontal world dimension, vertical dimension, plane axis
# Paper's sagittal has anterior on the right.
PANELS={"axial":(1172,401,0,1,2),"coronal":(2,485,0,2,1),"sagittal":(493,673,1,2,0)}
def paper(plane):
    x,w,*_=PANELS[plane]
    a=np.asarray(Image.open(FIG/"tullo3.jpg").convert("RGB"),dtype=np.float32)
    raw=a[2:379,x:x+w].mean(axis=-1)
    color=a[385:385+377,x:x+w]
    mask=np.ptp(color,axis=-1)>65
    mask=ndi.binary_closing(mask,np.ones((3,3)))
    return raw,mask

def contours(xyz,ids,plane):
    _,_,u,v,n=PANELS[plane]
    raw,mask=paper(plane)
    yi,xi=np.nonzero(mask)
    y0,y1,x0,x1=yi.min()-5,yi.max()+6,xi.min()-5,xi.max()+6
    y,x=np.mgrid[y0:y1:2,x0:x1:2]
    ref=mask[y,x]
    mu=np.array([xi.mean(),yi.mean()])
    spread=np.array([xi.std(),yi.std()])
    # Use rounded 0.30 mm slices in physical RAS, irrespective of MINC storage order.
    origin=xyz.min(axis=0)
    ind=np.rint((xyz-origin)/.3).astype(int)
    shape=tuple(ind.max(0)+1)
    grid=np.zeros(shape,np.uint8)
    grid[tuple(ind.T)]=ids
    grid=np.transpose(grid,(u,v,n))
    ranks=[]
    for k in range(grid.shape[2]):
        a=grid[:,:,k]
        i,j=np.nonzero(a)
        if len(i)<1200:continue
        sizes=[len(i),ref.sum()*4]
        if min(sizes)<.45*max(sizes):continue
        for sign in ([1,-1] if n!=0 else [1]):
            sx=spread[0]/i.std()
            sy=spread[1]/j.std()
            if not .57<sx<1.35 or not .57<sy<1.35 or abs(sx-sy)>.14:continue
            scale=np.mean([sx,sy])
            ii=(x-mu[0])*(sign/scale)+i.mean()
            jj=-(y-mu[1])/scale+j.mean()
            sim=ndi.map_coordinates(a,[ii,jj],order=0)>0
            dice=2.*np.sum(ref&sim)/(ref.sum()+sim.sum())
            # Center of full panel in mm
            c=origin.copy()
            c[u]+=.3*(i.mean()+(raw.shape[1]/2-mu[0])*sign/scale)
            c[v]+=.3*(j.mean()-(raw.shape[0]/2-mu[1])/scale)
            c[n]+=.3*k
            ranks.append(dict(dice=dice,center=c,scale=scale/.3,sign=sign))
    return sorted(ranks,key=lambda d:d["dice"],reverse=True)

def confirm(img,A,plane,items):
    if not items:return {"dice":0.,"ncc":-1.}
    raw,_=paper(plane)
    _,_,u,v,n=PANELS[plane]
    y,x=np.mgrid[9:raw.shape[0]-9:3,9:raw.shape[1]-9:3]
    target=raw[y,x]
    dx=(x-raw.shape[1]/2).ravel()
    dy=(y-raw.shape[0]/2).ravel()
    inv=np.linalg.inv(A)
    def predicted(q,sign):
        c=q[:3]
        grid=np.tile(c,(len(dx),1))
        grid[:,u]+=sign*dx/q[3]
        grid[:,v]-=dy/q[4]
        return ndi.map_coordinates(img,points(inv,grid).T,order=1,prefilter=False,cval=0.,output=np.float32).reshape(target.shape)
    top=items[0]
    variants=[]
    for start in [top]+[item for item in items[1:8] if abs(item["center"][n]-top["center"][n])>1.3][:1]:
        q=np.r_[start["center"],start["scale"],start["scale"]]
        sign=start["sign"]
        def fun(x):return -ncc(target,predicted(x,sign))
        dist=np.array([3.,3.,3.,.16,.16])
        f=optimize.minimize(fun,q,method="L-BFGS-B",bounds=list(zip(q-dist,q+dist)),
                            options=dict(maxiter=24,eps=.002,ftol=1.e-7))
        variants.append({**start,"initial_ncc":-fun(q),"ncc":-f.fun,"center_refined":f.x[:3],"pixels_per_mm":f.x[3:]})
    return max(variants,key=lambda v:v['ncc'])

def run():
    assert (RUN/"manifest.json").exists()
    results={}
    for n in range(1,6):
        sub=f"cobra-{n}"
        idx,ids,A=zip_labels("5-atlas-subcortical/labels",n)
        xyz=points(A,idx)
        img,V=read_minc(scan_path(sub))
        results[sub]={}
        for key in PANELS:
            matches=contours(xyz,ids,key)
            r=confirm(img,V,key,matches)
            print(sub,key,round(float(r['dice']),3),round(float(r['ncc']),3),flush=True)
            results[sub][key]=r
        del img
        write_json(OUT/"tullo_correspondences.json",results)

if __name__=="__main__":run()
