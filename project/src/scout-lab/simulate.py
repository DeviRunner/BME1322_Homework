"""Offline virtual scanner. Never imported by the three-slice estimator."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import nibabel as nib
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
from geometry import DATA, Stack, homogeneous, points, array, write_json, require_rigid

# For each plane the first two columns map increasing pixel column and row
# (image right and down). The last vector samples through the slab.
SCOUT_FRAMES=np.array([
    [[1,0,0],[0,-1,0],[0,0,1]],
    [[1,0,0],[0,0,-1],[0,-1,0]],
    [[0,-1,0],[0,0,-1],[1,0,0]]
],dtype=float).transpose(0,2,1)
NAMES=("axial","coronal","sagittal")
DEFAULT_SEED=1332


def seed_for(subject,trial,seed=DEFAULT_SEED):
    return int.from_bytes(hashlib.sha256(f"{seed}-{subject}-{trial}".encode()).digest()[:8],"little")


def perturbation(subject,trial=1,seed=DEFAULT_SEED):
    """Uniform direction, <0.95 mm translation. Rotations are around (0,0,0)."""
    if trial==0:
        return np.eye(4)
    rng=np.random.default_rng(seed_for(subject,trial,seed))
    def axis():
        v=rng.normal(size=3)
        return v/np.linalg.norm(v)
    translation=axis()*(.95*rng.random()**(1/3))
    rotation=Rotation.from_rotvec(axis()*np.deg2rad(rng.uniform(1.,5.)))
    return homogeneous(rotation.as_matrix(),translation)


def sample(volume,affine,xyz):
    # xyz stores the leading physical-coordinate axis (3,...).
    inv=np.linalg.inv(affine)
    ijk=inv[:3,:3]@xyz.reshape(3,-1)+inv[:3,3,None]
    return ndi.map_coordinates(volume,ijk,order=1,prefilter=False,output=np.float32,
                               mode="constant",cval=0).reshape(xyz.shape[1:])


def resample(volume,affine,shape,output_affine,dtype=np.float32):
    """Pull from native grid through the moved coordinate frame in one interpolation."""
    m=np.linalg.solve(affine,output_affine)
    return ndi.affine_transform(volume,m[:3,:3],m[:3,3],output_shape=shape,output=dtype,
                                mode="constant",cval=0,order=1,prefilter=False)


def save_nifti(path,values,affine):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    img=nib.Nifti1Image(values,affine)
    img.set_sform(affine,code=1)
    img.set_qform(affine,code=1)
    img.header.set_xyzt_units("mm")
    img.header["descrip"]="Research simulation only - no scanner connection"
    nib.save(img,str(path))


def raster_grid(spacing=1.5):
    # Standardized, subject-independent grid, including the brain and upper neck.
    # It carries no hints about the hidden rotation, translation or landmarks.
    half_width=np.array([100.,135.,157.])
    dims=2*np.ceil(half_width/spacing).astype(int)+1
    return tuple(int(k) for k in dims),homogeneous(np.diag([spacing]*3),-spacing*((dims-1)/2))


@dataclass
class Scanner:
    image: np.ndarray
    voxel_to_scanner: np.ndarray

    @classmethod
    def from_file(cls,path,scanner_from_native):
        raw=nib.load(path)
        if len(raw.shape)!=3 or raw.header.get_xyzt_units()[0]!="mm":
            raise ValueError("Requires a 3D native scan with mm units")
        return cls(np.asanyarray(raw.dataobj),require_rigid(scanner_from_native)@raw.affine)

    def scout(self,noise_seed=0,size=161,pitch=1.5,thickness=5.,samples=7,noise=.018):
        """T1-based GRE-scout proxy. Not a Bloch simulation or a real GRE acquisition.

        No 3D percentiles, segmentations or landmark-based centering are used.
        Each 2D image is the average of thin samples across its own slice profile.
        """
        if size%2!=1 or pitch<=0 or thickness<=0 or samples<1:
            raise ValueError("Use an odd scout size and positive physical sampling")
        axis=(np.arange(size)-(size-1)/2)*pitch
        x,y=np.meshgrid(axis,axis)
        loc=np.stack((x,y,x*0),axis=0)
        dz=(np.arange(samples)+.5-samples/2)*thickness/samples
        mats=[]
        slices=[]
        for frame in SCOUT_FRAMES:
            base=(frame@loc.reshape(3,-1)).reshape(3,size,size)
            arr=np.zeros((size,size),np.float32)
            for offset in dz:
                arr+=sample(self.image,self.voxel_to_scanner,base+frame[:,2,None,None]*offset)
            arr=ndi.gaussian_filter(np.maximum(arr/samples,0),.48)
            slices.append(arr)
            mats.append(homogeneous(frame@np.diag([pitch,pitch,thickness]),base[:,0,0]))
        a=np.stack(slices)
        a/=max(np.percentile(a,98.5),1.)
        a=np.clip(a,0,1.12)**.82
        rng=np.random.default_rng(noise_seed)
        a=np.hypot(a+rng.normal(0.,noise,a.shape),rng.normal(0.,noise,a.shape))
        return {"images":np.asarray(a,dtype=np.float32),"pixel_to_scanner":np.stack(mats)}

    def volume(self,spacing=1.5):
        dims,m=raster_grid(spacing)
        return resample(self.image,self.voxel_to_scanner,dims,m),m

    def scan(self,stack:Stack,pixel_mm=1.,subsamples=None):
        """A second virtual acquisition using finite thickness and no target overlay."""
        shape,m=stack.pixel_grid(pixel_mm)
        n=subsamples or max(3,int(np.ceil(stack.thickness/.7)))
        data=np.zeros(shape,dtype=np.float32)
        for off in (np.arange(n)+.5-n/2)*stack.thickness/n:
            grid=m.copy()
            grid[:3,3]+=off*stack.n
            data+=resample(self.image,self.voxel_to_scanner,shape,grid)
        return data/n,m

    def export_scan(self,folder,stack,pixel_mm=1.):
        data,m=self.scan(stack,pixel_mm)
        folder=Path(folder)
        save_nifti(folder/"stack.nii.gz",data,m)
        write_json(folder/"plan.json",stack.export(pixel_mm))
        return data,m


def save_scout(folder,packet):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(folder/"scout.npz",**packet)
    write_json(folder/"geometry.json",{
        "model":"MP2RAGE-based 3-slice GRE geometry proxy, not quantitative GRE",
        "originRAS":[0,0,0],"units":"mm","planes":NAMES,
        "storedLayout":"images[plane,row,column], through-plane coordinate 0 at slab midpoint",
        "pixelColumnRowPlaneToVirtualScannerRAS":packet["pixel_to_scanner"]})
    for name,s,m in zip(NAMES,packet["images"],packet["pixel_to_scanner"]):
        save_nifti(folder/(name+".nii.gz"),s.T[:,:,None],m)


def native_file(subject):
    return DATA/"ds004470"/(subject+"_T1w.nii.gz")

