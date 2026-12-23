"""Local display rasters only. Voxel order is [column, row, layer]."""
import math
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
from geometry import Stack,array,homogeneous
from .regions import groups
from .graphics import gray,uri

def atlas_mask(plan,mat,shape,M,fits=()):
    # Independently map every predicted structure to the final displayed pixel
    # grid. Distorted ROI contours describe atlas propagation, not a segmentation
    # trained on the participants' manual labels.
    from .regions import gui_atlas
    layers,origin=gui_atlas()
    out=np.zeros(shape,np.uint8)
    for j,xyz in enumerate(groups(plan)):
        grid=np.zeros(layers["sub"].shape,np.uint8)
        grid[tuple((xyz-origin).astype(int).T)]=1
        H=np.eye(4)
        if fits:
            t=fits[j]
            q=array(t["center"])
            R=Rotation.from_rotvec([t["pitch_rad"],0,0]).as_matrix()@np.diag(t["scale"])
            H=homogeneous(R,q+array(t["delta"])-R@q)
        A=np.linalg.inv(M@H@homogeneous(translation=origin))@mat
        out|=ndi.affine_transform(grid,A[:3,:3],A[:3,3],output_shape=shape,order=0,prefilter=False)
    return out

def reference_mask(xyz,mat,shape):
    vox=np.zeros(shape,dtype=np.uint8)
    from geometry import points
    inv=np.linalg.inv(mat)
    for i in range(0,len(xyz),200000):
        p=np.floor(points(inv,xyz[i:i+200000])+.5).astype(int)
        keep=((p>=0)&(p<np.array(shape))).all(1)
        vox[tuple(p[keep].T)]=1
    # Suppress isolated display holes only. This fill never affects measurements.
    neighbours=ndi.convolve(vox,np.ones((3,3,1),np.uint8),mode="constant")
    return vox|(neighbours==8).astype("uint8")

def boundary(x):
    er=ndi.minimum_filter(x,size=(3,3,1),mode="constant",cval=0)
    return np.logical_and(x>0,er==0).astype(np.uint8)

def sprite(data,overlay=None):
    w,h,n=data.shape
    cols=max(1,round(math.sqrt(n*h/w)))
    rows=math.ceil(n/cols)
    def sheet(a):
        pad=np.zeros((rows*cols,h,w),np.uint8)
        pad[:n]=a.transpose(2,1,0)
        return pad.reshape(rows,cols,h,w).transpose(0,2,1,3).reshape(rows*h,cols*w)
    result={"w":w,"h":h,"count":n,"cols":cols,"image":uri(sheet(data),quality=91)}
    if overlay is not None:
        result["mask"]=uri(sheet(overlay),"PNG")
    return result

def display_wave(stack,vol,mat,plan=None,pose=None,matches=None,reference=None):
    data=gray(vol,(.25,99.85),.90)
    code=None
    if plan and (plan.get("target") or {}).get("hasMask"):
        a=atlas_mask(plan,mat,data.shape,array(pose),matches)
        code=boundary(a)*85
        if reference is not None:
            b=reference_mask(reference,mat,data.shape)
            code+=boundary(b)*170
    return sprite(data,code)

def scout_tiles(a):
    return [uri(np.uint8(np.clip(im,0,1)*255.)) for im in a]
def observation_tiles(a):
    return [uri(x) for x in gray(a,(.2,99.8)).transpose(2,1,0)]
