"""Orthographic 3D renderings of the actual MNI T1 and brain mask for the plane selector.
Rebuild with python -m scan_agent.build_atlas, no network or graphics hardware needed.
"""
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
import nibabel as nib
from PIL import Image,ImageDraw
from geometry import ATLAS
OUT=Path(__file__).parent/'web'
OUT.mkdir(exist_ok=True)
clip=lambda a: np.clip(a,0,1)
gauss=ndi.gaussian_filter
unit=lambda v: v/np.linalg.norm(v,axis=0)
def main():
    ref=nib.load(ATLAS/'T1w.nii.gz')
    vol=ref.get_fdata(dtype=np.float32)
    brain=np.asanyarray(nib.load(ATLAS/'brain.nii.gz').dataobj)>0
    level=5000.
    signal=gauss(np.clip((vol-3700)/2500,0,1)*brain,.66)
    tissue=signal>(level-3700)/2500
    blobs,k=ndi.label(tissue)
    tissue=blobs==np.argmax(np.bincount(blobs.ravel())[1:])+1
    obj=gauss(tissue.astype('f'),.88)*.66+signal*.34
    look=unit(np.array([-.78,.52,.47]))
    right=unit(np.cross([0,0,1],look))
    up=np.cross(look,right)
    center=np.array([0,-18,7])-ref.affine[:3,3]
    frame=np.stack([right,up,look],axis=0)
    s=3.47
    w,h=1000,920
    Y,X=np.indices((h,w),dtype='f')
    x=(X-w/2)/s
    y=(h/2-Y)/s
    # Project an isosurface front-to-back. Coarse sample in depth, then refine in world space.
    step=1.0
    dim=(h//2,w//2,226)
    m=frame.T@np.diag([2/s,-2/s,-step])[:,[1,0,2]]
    r0=center+frame.T@np.array([-w/2/s,h/2/s,112.])
    buf=ndi.affine_transform(obj,m,r0,output_shape=dim,order=1,mode='constant',prefilter=False)
    seen=buf>.49
    depth=112.-np.argmax(seen,axis=2)*step
    depth[~seen.any(axis=2)]=-123
    del buf,seen
    depth=ndi.zoom(depth,2,order=1).astype('f')
    trouble=ndi.maximum_filter(depth,3)-ndi.minimum_filter(depth,3)>2.2
    flat=np.nonzero(trouble)
    ray=center[None,:]+x[flat][:,None]*right+y[flat][:,None]*up
    for i in range(0,len(ray),7000):
        sub=slice(i,i+7000)
        coords=ray[sub,None,:]+(112.-np.arange(226))[None,:,None]*look
        on=ndi.map_coordinates(obj,coords.transpose(2,0,1),order=1)>.49
        depth[flat[0][sub],flat[1][sub]]=np.where(on.any(axis=1),112.-np.argmax(on,axis=1),-123)
    root=center[:,None,None]+right[:,None,None]*x+up[:,None,None]*y
    def hit(z):return root+look[:,None,None]*z
    def at(v,z):return ndi.map_coordinates(v,hit(z),order=1,mode='constant')
    # Refine the surface position in submillimetre increments.
    a=depth-1.25
    b=depth+2.5
    for _ in range(6):
        mid=(a+b)*.5
        on=at(obj,mid)>.49
        a=np.where(on,mid,a)
        b=np.where(on,b,mid)
    depth=(a+b)*.5
    valid=(depth>-100)&(at(obj,a)>.36)
    depth[~valid]=-120
    coord=hit(depth)
    grad=np.stack([ndi.map_coordinates(-ndi.gaussian_filter1d(obj,.76,axis=i,order=1),coord,order=1) for i in range(3)])
    grad/=np.maximum(np.linalg.norm(grad,axis=0),.001)
    normals=np.einsum('ij,jkl->ikl',frame,grad)
    nx,ny,nz=normals
    nz=clip(nz)
    ao=0
    for sigma,p in [(2,.38),(5,.38),(13,.24)]:
        density=ndi.map_coordinates(gauss(tissue.astype('f'),sigma),coord,order=1)
        ao+=p*clip((.66-density)*2.9)
    nlight=unit(np.array([-.56,.74,.77]))
    diffuse=clip(np.einsum('i,ijk->jk',nlight,normals))
    hvec=unit(nlight+[0,0,1])
    spec=clip(np.einsum('i,ijk->jk',hvec,normals))**13
    field=clip(.4+.5*(y/89)+.17*x/72)
    edge=clip((1-nz)**3)
    luma=(.13+.66*diffuse+.23*nz+.25*spec)*(.11+.89*ao**1.45)*(.60+.40*clip((depth+25)/107))
    rgb=luma[:,:,None]*np.array([.80,.92,1.])+np.array([.014,.036,.055])
    rgb+=((edge*.20+clip(nx*.74+ny*.61)**2*.46)*(.28+.72*ao))[:,:,None]*np.array([.12,.75,.9])
    rgb=clip(rgb)
    alpha=valid.astype('f')
    surface=np.concatenate([rgb,alpha[:,:,None]],axis=2)
    def raster(floatimg):
        return Image.fromarray((clip(floatimg)*255+.5).astype('uint8'))
    def project(coords):return [(w/2+float(right@v)*s,h/2-float(up@v)*s) for v in coords]
    for axis,name in ((2,'axial'),(1,'coronal'),(0,'sagittal')):
        # The camera-facing section of the cortex is translucent. The revealed image is a T1 cut.
        target=[0,0,7][axis]-ref.affine[axis,3]
        face=(target-root[axis])/look[axis]
        point=hit(face)
        shell=ndi.map_coordinates(brain.astype('f'),point,order=1)
        raw=ndi.map_coordinates(vol,point,order=1)
        coords=point-center[:,None,None]
        a,b=[k for k in [0,1,2] if k!=axis]
        bounds=np.array([86.,103.,82.])
        v1=np.eye(3)[a]*bounds[a];v2=np.eye(3)[b]*bounds[b];normal=np.eye(3)[axis]
        offset=normal*(target-center[axis])
        plane=(abs(coords[a])<=bounds[a])&(abs(coords[b])<=bounds[b])
        inside=(valid & (depth>face))|(shell>.2)
        above=inside[:,:,None]
        floating=plane&~valid
        v=clip((raw-2800)/5050)
        slab=clip(v[:,:,None]*np.array([.76,.9,.92])+[.0,.075,.089])
        front=np.copy(surface)
        front[:,:,:3]=np.where(above,front[:,:,:3]*[.56,.75,.87]+[.02,.048,.067],front[:,:,:3])
        opacity=clip((shell-.02)*1.15)*inside
        front[:,:,:3]=front[:,:,:3]*(1-.72*opacity[:,:,None])+slab*(.72*opacity[:,:,None])
        front[:,:,3]=np.maximum(alpha*np.where(inside,.58+.42*opacity,1.),shell)
        floating&=shell<=.2
        front[floating,:3]=[.07,.86,.81]
        front[floating,3]=.083
        front[:,:,:3]+=clip(1.7-abs(depth-face)/1.3)[:,:,None]*np.array([.04,.61,.49])*alpha[:,:,None]
        img=raster(front)
        lines=Image.new('RGBA',(w,h))
        d=ImageDraw.Draw(lines,'RGBA')
        for k in [-1,0,1]:
            org=offset+normal*5*k
            quad=project([org-v1-v2,org-v1+v2,org+v1+v2,org+v1-v2,org-v1-v2])
            color=(86,241,224,224 if k==0 else 63)
            d.line(quad,fill=color,width=3 if k==0 else 2,joint='curve')
            if k==0:
                for p in quad[:-1]:
                    xx,yy=p
                    d.ellipse((xx-4,yy-4,xx+4,yy+4),fill=(166,255,243,255))
        img=Image.alpha_composite(img,lines)
        img.save(OUT/(name+'.webp'),quality=94,method=5)
        print(name,img.getbbox(),flush=True)
    out=Path(__file__).parent/'work'
    out.mkdir(exist_ok=True)
    thumb=Image.new('RGB',(3*460,423),'#0a111c')
    for i,name in enumerate(['axial','coronal','sagittal']):
        v=Image.open(OUT/(name+'.webp')).resize((460,423),Image.Resampling.LANCZOS)
        thumb.paste(v,(460*i,0),v)
    thumb.save(out/'atlas_render.png')
if __name__=='__main__':main()
