"""Numerical reconstruction and plot inputs. Only for displaying locked predictions."""
from pathlib import Path
from PIL import Image
import numpy as np
from scipy import ndimage as ndi
from . import WORK,ROOT,OUT,load,save,sha
from geometry import points
import base64,io,csv
MEDIA=WORK/'display'
def image_uri(im,quality=87,fmt="WEBP"):
    if isinstance(im,np.ndarray):im=Image.fromarray(im)
    f=io.BytesIO()
    if fmt=='WEBP':im.save(f,format=fmt,quality=quality,method=3)
    else:im.save(f,format=fmt,optimize=True)
    return "data:image/"+fmt.lower()+";base64,"+base64.b64encode(f.getvalue()).decode('ascii')
def window(v):
    vals=v[::4,::4,::3]
    lo,hi=np.percentile(vals,[.15,99.72])
    return float(min(0,lo)),float(max(hi,lo+.001))
def gray(x,lim):
    return np.rint(np.clip((x-lim[0])/(lim[1]-lim[0]),0,1)*255).astype(np.uint8)
def grid(st,pixels=192):
    w,h=np.maximum(12,np.round(st.fov*pixels/max(st.fov)).astype(int))
    y,x=np.mgrid[:h,:w]
    dx=((x+.5)/w-.5)*st.fov[0];dy=(.5-(y+.5)/h)*st.fov[1]
    return st.centers()[st.preview-1]+dx[:,:,None]*st.u+dy[:,:,None]*st.v
def recon(v,frame,st,lim,pixels=192,labels=None):
    xyz=grid(st,pixels)
    def draw(u,F,n,order):
        inv=np.linalg.inv(F)
        idx=np.moveaxis(points(inv,xyz),-1,0)
        ray=(inv[:3,:3]@st.n)[:,None,None]
        result=np.zeros(xyz.shape[:2],np.float32)
        for dz in st.thickness*((np.arange(n)+.5)/n-.5):
            result+=ndi.map_coordinates(u,idx+dz*ray,order=order,prefilter=False,cval=0.,output='float32')
        return result/n
    signal=draw(v,frame,5 if st.thickness>2 else 3,1)
    im=gray(signal,lim)
    mask=None
    if labels is not None:
        q=draw(labels[0],labels[1],3,0)>0.
        edge=ndi.binary_dilation(q,iterations=1)&~ndi.binary_erosion(q,iterations=1)
        a=np.zeros(q.shape+(4,),np.uint8)
        a[q]=[255,204,66,80];a[edge]=[255,211,66,228]
        mask=a
    return im,mask
def b64mask(mask):return image_uri(mask,fmt="PNG") if mask is not None else None
def decimal(v):
    if v is None or v=='':return None
    try:return round(float(v),5)
    except ValueError:return v
def fields(row,include):
    return {k:decimal(row.get(k)) for k in include if row.get(k) not in ("",None)}
def csvrows(p):
    with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def media_root(stem):return MEDIA/stem
def scout_images(raw):return [image_uri(gray(x,(0.,1.12)),quality=91) for x in raw]
def export_only(d,files):
    d.mkdir(exist_ok=True,parents=True)
    for name,uri in files.items():
        if uri:
            with Image.open(io.BytesIO(base64.b64decode(uri.split(",")[1]))) as im:im.save(d/(name+'.png'))
