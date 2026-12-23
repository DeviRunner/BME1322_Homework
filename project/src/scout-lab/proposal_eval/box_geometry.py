"""Physical projected support, in RAS+ millimetres. No prediction code."""
from functools import lru_cache
import itertools
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull
import nibabel as nib
from geometry import homogeneous,points,unit,require_rigid
from references import landmarks
from abc_eval import MAN,ROOT,load,sha
from .acquire import DATA,LOC,OUT,grid

ATLAS=load(DATA/'atlas.json')
ax=ATLAS['axial']['plan']
ac,pc=np.asarray(ax['referencePointsRAS'])
AT_FRAME=homogeneous(np.column_stack([unit(ax[x]) for x in ['screenRight','screenUp','sliceDirection']]),ac)
require_rigid(AT_FRAME)
assert np.allclose(unit(ac-pc),AT_FRAME[:3,1],atol=.00001)
# The sagittal view uses the same AC-PC orientation within the plane as
# the transverse prescription. The legacy GUI has its own in-plane axes.
INDICES={'axial':np.array([0,1]),'sagittal':np.array([1,2])}
def view_matrix(view):
    return np.eye(3) if view=='axial' else np.array([[0.,0.,1.],[-1.,0.,0.],[0.,1.,0.]])

def afid_frame(a):
    """Line through AC-PC; closest constrained midplane using AFID 3 & 19."""
    origin=a[0]
    ap=unit(origin-a[1])
    rel=a[[2,18]]-origin
    _,_,vh=np.linalg.svd(rel-np.outer(rel@ap,ap),full_matrices=False)
    up=unit(vh[0])
    if up[2]<0:up=-up
    right=unit(np.cross(ap,up));up=unit(np.cross(right,ap))
    assert right[0]>0 and up[2]>0
    return require_rigid(homogeneous(np.column_stack([right,ap,up]),origin))

def vertices(mask):
    """Voxel centres spanning the mask convex hull. Exact support in any direction.
    First/last occupied voxel along each ray suffice even for nonconvex masks.
    """
    k=np.nonzero(mask.any(axis=0))
    if not len(k[0]):raise ValueError('Empty reference')
    low=np.argwhere(mask.any(axis=0))
    a=mask.argmax(0)[k];b=mask.shape[0]-1-mask[::-1].argmax(0)[k]
    v=np.vstack([np.column_stack((z,low)) for z in (a,b)])
    return v[ConvexHull(v).vertices]
def projected(vertices,matrix,axes,voxel=True):
    # e.g. inv(scanner_from_plan) @ scanner_from_native; vectorised support
    Y=points(matrix,vertices)@axes
    edge=.5*np.sum(np.abs(matrix[:3,:3].T@axes),axis=0) if voxel else 0.
    return np.stack((Y.min(axis=0)-edge,Y.max(axis=0)+edge))
def corners(b):
    return np.array(list(itertools.product(*b.T)))
def centre_size(b):return (b[1]+b[0])/2,b[1]-b[0]
def margins(lohi,wh):
    return np.array([wh[0]/2+lohi[0,0],wh[0]/2-lohi[1,0],wh[1]/2-lohi[1,1],wh[1]/2+lohi[0,1]])
def support_file(r):
    if r['role']=='nfbs':
        f=LOC/'nfbs/mask'/(r['id']+'.nii.gz')
        assert sha(f)==load(DATA/'nfbs.json')['subjects'][r['id']]['mask']['sha256']
    else:
        f=LOC/'proxy'/(r['id']+'.nii.gz')
        rec=load(f.with_suffix('.json'))
        assert rec['mask']==sha(f) and rec['source']==r['sha']
    return f

def reference(r):
    f=support_file(r)
    raw=nib.load(ROOT/r['source']);mask=nib.load(f)
    assert raw.shape==mask.shape and np.allclose(raw.affine,mask.affine,atol=1e-4)
    A=grid(raw)
    arr=np.asanyarray(mask.dataobj)
    assert np.isfinite(arr).all() and arr.min()>=0 and arr.max()>0.
    m=arr>0.
    vol=float(m.sum()*abs(np.linalg.det(A[:3,:3]))/1000)
    touched=any(np.take(m,[0,-1],axis=i).any() for i in range(3))
    hull=vertices(m)
    if r['role'] in ('train','valid'):
        x=load(ROOT/'generalize/work/alignment'/r['role']/(r['id']+'.json'))
        assert x['source_sha']==r['sha']
        frame=A@np.linalg.inv(raw.affine)@np.array(x['native_from_atlas'])@AT_FRAME
        kind='development';flag=False
    elif r['role']=='nfbs':
        c=load(OUT/'full_reference.json')['cases'][r['id']]
        assert c['source']==r['sha']
        frame=np.asarray(c['matrix'])@AT_FRAME
        kind='automatic_C';flag=c['review']
    else:
        info=next(d for d in load(MAN/'manual_subjects.json') if d['id']==r['id'])
        ref=ROOT/info['reference']
        assert sha(ref)==info['label_sha']
        a=points(A@np.linalg.inv(raw.affine),landmarks(ref))
        frame=afid_frame(a)
        assert np.max(abs(points(np.linalg.inv(frame),a[:2])[:,2]))<1.e-5
        kind='AFID_1_2_3_19';flag=False
    frame=require_rigid(frame)
    full=projected(hull,np.linalg.inv(frame)@A,np.eye(3))
    return dict(frame=frame,kind=kind,flag=flag,box=full,V=A,hull=hull,ml=vol,edge=touched)
