"""Rigid transforms and finite slice stacks, in RAS+ millimetres. No device interface."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
ATLAS=DATA/"atlas"
RAS_TO_LPS=np.diag([-1.,-1.,1.])
CONVENTIONS="Homogeneous column vectors, physical RAS+ mm. A_from_B maps B coordinates into A."


def array(x):
    return np.asarray(x,dtype=np.float64)


def homogeneous(rotation=np.eye(3),translation=(0.,0.,0.)):
    out=np.eye(4)
    out[:3,:3]=rotation
    out[:3,3]=translation
    return out


def require_rigid(m):
    m=array(m)
    if (m.shape!=(4,4) or not np.isfinite(m).all() or
        not np.allclose(m[3],[0,0,0,1],atol=1e-7) or
        not np.allclose(m[:3,:3].T@m[:3,:3],np.eye(3),atol=2e-5) or
        abs(np.linalg.det(m[:3,:3])-1)>2e-5):
        raise ValueError("Expected a proper rigid RAS+ transform")
    return m


def points(m,xyz):
    """Point arrays use a final dimension of 3. Includes translation."""
    return array(xyz)@m[:3,:3].T + m[:3,3]


def vectors(m,v):
    return array(v)@m[:3,:3].T


def unit(v):
    n=np.linalg.norm(v)
    if not np.isfinite(n) or n<1.e-8:
        raise ValueError("Undefined direction")
    return array(v)/n


def angle(a,b,unoriented=False):
    s=np.dot(unit(a),unit(b))
    return float(np.degrees(np.arccos(np.clip(abs(s) if unoriented else s,-1,1))))


def relative_rotation(m,n):
    return float(np.degrees(Rotation.from_matrix(m[:3,:3].T @ n[:3,:3]).magnitude()))


def write_json(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    def encode(x):
        if isinstance(x,np.ndarray):
            return np.round(x,9).tolist()
        if isinstance(x,np.generic):
            return x.item()
        raise TypeError(type(x).__name__)
    path.write_text(json.dumps(data,default=encode,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


@dataclass
class Stack:
    center: np.ndarray
    u: np.ndarray     # screen right
    v: np.ndarray     # screen up
    n: np.ndarray     # increasing slice number, independent of display convention
    fov: np.ndarray
    count: int
    thickness: float
    preview: int       # one based, as in the GUI
    basis: str
    target: dict | None=None
    gap: float=0.

    def __post_init__(self):
        axes=np.stack([self.u,self.v,self.n])
        if axes.shape!=(3,3) or not np.allclose(axes@axes.T,np.eye(3),atol=3e-5):
            raise ValueError("Plan axes must be orthonormal")
        if (self.center.shape!=(3,) or self.fov.shape!=(2,) or not np.isfinite(self.center).all() or
            not np.logical_and(self.fov>0,self.fov<=400).all() or not 1<=self.preview<=self.count<=512
            or not (0<self.thickness<=20 and 0<=self.gap<=20)):
            raise ValueError("Invalid physical geometry")

    @classmethod
    def from_plan(cls,d):
        if d.get("space")!="MNI152NLin6Asym" or d.get("units")!="mm":
            raise ValueError("Only MNI152NLin6Asym template plans in mm are accepted")
        n=unit(d["sliceDirection"])
        u=unit(d["screenRight"])
        v=unit(d["screenUp"])
        p=cls(array(d["centerRAS"]),u,v,n,array(d["fov"]),int(d["count"]),
              float(d["thickness"]),int(d["preview"]),d["basis"],d.get("target"),float(d.get("gap",0)))
        if "slices" in d and not np.allclose(p.centers(),array([s["centerRAS"] for s in d["slices"]]),atol=2.e-4):
            raise ValueError("Slice coordinates disagree with supplied frame")
        return p

    def transform(self,M):
        M=require_rigid(M)
        return Stack(points(M,self.center),vectors(M,self.u),vectors(M,self.v),vectors(M,self.n),
                     self.fov.copy(),self.count,self.thickness,self.preview,self.basis,self.target,self.gap)

    def centers(self):
        z=(np.arange(self.count)-(self.count-1)*.5)*(self.thickness+self.gap)
        return self.center+z[:,None]*self.n

    def corners(self):
        a,b=self.fov/2
        c=((self.count-1)*(self.thickness+self.gap)+self.thickness)/2
        return array([self.center + i*a*self.u+j*b*self.v+k*c*self.n
                      for i in (-1,1) for j in (-1,1) for k in (-1,1)])

    def pixel_grid(self,pixel_mm=1.):
        """NIfTI storage [column,row,layer]. Pixel centers, no half-voxel shifts."""
        dims=np.ceil(self.fov/pixel_mm-1.e-9).astype(int)
        if (dims<1).any() or (dims>1024).any():
            raise ValueError("Invalid reconstruction dimensions")
        spacing=self.fov/dims
        step=np.column_stack([self.u*spacing[0],-self.v*spacing[1],self.n*(self.thickness+self.gap)])
        first=self.centers()[0]-step[:,:2]@((dims-1)/2)
        return tuple(int(x) for x in dims)+(self.count,),homogeneous(step,first)

    def export(self,pixel_mm=1.):
        dims,affine=self.pixel_grid(pixel_mm)
        first=affine[:3,3]+np.arange(self.count)[:,None]*affine[:3,2]
        return {
            "format":"AtlasMRI/virtual-scanner-plan-v1","simulationOnly":True,
            "space":"virtual-scanner","units":"mm","coordinates":CONVENTIONS,
            "basis":self.basis,"target":self.target,"count":self.count,"preview":self.preview,
            "centerRAS":self.center,"screenRight":self.u,"screenUp":self.v,"sliceDirection":self.n,
            "centerLPS":RAS_TO_LPS@self.center,"sliceDirectionLPS":RAS_TO_LPS@self.n,
            "fov":self.fov,"thickness":self.thickness,"gap":self.gap,"matrixColumnsRowsSlices":dims,
            "pixelSpacingRowColumnMM":np.linalg.norm(affine[:3,[1,0]],axis=0),
            "imageOrientationPatientLPS":np.r_[RAS_TO_LPS@self.u,RAS_TO_LPS@(-self.v)],
            "voxelColumnRowLayerToScannerRAS":affine,
            "slices":[{"number":i+1,"centerRAS":c,"centerLPS":RAS_TO_LPS@c,
                       "firstPixelCenterLPS":RAS_TO_LPS@first[i]} for i,c in enumerate(self.centers())]
        }


def compare(p,q):
    delta=p.center-q.center
    return {
        "angle_deg":angle(p.n,q.n,True),"inplane_deg":angle(p.u,q.u),
        "center_mm":float(np.linalg.norm(delta)),
        "normal_offset_mm":float(abs(delta@q.n)),
        "layer_rms_mm":float(np.sqrt(np.mean(np.sum((p.centers()-q.centers())**2,axis=1)))),
        "corner_rms_mm":float(np.sqrt(np.mean(np.sum((p.corners()-q.corners())**2,axis=1))))
    }

