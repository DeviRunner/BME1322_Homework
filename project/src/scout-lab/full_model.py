"""Independent 3D-to-3D rigid registration control, SimpleITK Mattes mutual information.
The fixed image is the MNI template. The transform returned by ITK therefore
maps template coordinates to moving-image (scanner) coordinates directly.
"""
from functools import lru_cache
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
import nibabel as nib
import SimpleITK as sitk
from geometry import ATLAS, ROOT, RAS_TO_LPS as L, array, homogeneous, points, require_rigid, relative_rotation

sitk.ProcessObject.SetGlobalDefaultNumberOfThreads(2)


def as_itk(data,matrix):
    im=sitk.GetImageFromArray(np.ascontiguousarray(data.transpose(2,1,0)))
    spacing=np.linalg.norm(matrix[:3,:3],axis=0)
    im.SetSpacing(spacing.tolist())
    im.SetOrigin((L@matrix[:3,3]).tolist())
    im.SetDirection(((L@matrix[:3,:3])/spacing).ravel().tolist())
    return im


def from_itk(tx):
    zero=np.array(tx.TransformPoint([0.,0.,0.]))
    rot=np.column_stack([np.array(tx.TransformPoint(x.tolist()))-zero for x in np.eye(3)])
    return require_rigid(homogeneous(L@rot@L,L@zero))


@lru_cache(maxsize=3)
def fixed_inputs(model):
    trained=model!="mni"
    path=ROOT/"models"/"control_mean.nii.gz" if model=="learned" else model
    ref=nib.load(path if trained else ATLAS/"T1w.nii.gz")
    # 2 mm grid. No information from the three-slice estimator is used here.
    a=ndi.gaussian_filter(np.asanyarray(ref.dataobj,dtype=np.float32),.95)[::2,::2,::2]
    # Focus MI on central neuroanatomy. The 3D volume still supplies both
    # head-extent initialization and a densely sampled 3D moving image.
    xyz=np.ogrid[-91:91:2,-126:92:2,-72:110:2]
    support=(sum(((x-c)/r)**2 for x,c,r in zip(xyz,[0,-16,-2],[50,65,43]))<=1).astype('uint8')
    affine=ref.affine@np.diag([2.,2.,2.,1.])
    return as_itk(np.minimum(a,1.1 if trained else 8500.),affine),as_itk(support,affine)


def moving_inputs(data,affine):
    # Head extent on the 3D image, using no landmarks or hidden pose.
    a=data[::2,::2,::2]
    hi=np.percentile(a[a>0],96)
    fg=ndi.gaussian_filter(np.clip(a/hi,0.,1.),1.)>.24
    locs=np.array(np.where(fg)).T
    if len(locs)<1000:
        raise ValueError("Empty 3D image")
    xyz=points(affine,2*locs)
    top=np.percentile(xyz[:,2],99.8)
    head=xyz[xyz[:,2]>top-96.]
    center=(np.percentile(head,[1,99],axis=0).mean(axis=0))
    center[2]=top-78.
    return as_itk(np.clip(data/hi,0.,1.1).astype('float32'),affine),center


def solver(fixed,mask,moving,center,pitch):
    origin=array([0.,-17.,7.])
    rot=Rotation.from_euler("x",pitch,degrees=True).as_matrix()
    tx=sitk.Euler3DTransform()
    tx.SetCenter((L@origin).tolist())
    tx.SetMatrix((L@rot@L).ravel().tolist())
    tx.SetTranslation((L@(center-origin)).tolist())
    reg=sitk.ImageRegistrationMethod()
    reg.SetMetricAsMattesMutualInformation(numberOfHistogramBins=36)
    reg.SetMetricFixedMask(mask)
    reg.SetMetricSamplingStrategy(reg.REGULAR)
    reg.SetMetricSamplingPercentagePerLevel([.6,.15],seed=1332)
    reg.SetInterpolator(sitk.sitkLinear)
    reg.SetShrinkFactorsPerLevel([2,1])
    reg.SetSmoothingSigmasPerLevel([2.6,1.1])
    reg.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
    reg.SetOptimizerAsRegularStepGradientDescent(learningRate=2.2,minStep=.035,
                 numberOfIterations=105,relaxationFactor=.65,gradientMagnitudeTolerance=1.e-6)
    reg.SetOptimizerScalesFromPhysicalShift()
    reg.SetInitialTransform(tx,inPlace=True)
    reg.Execute(fixed,moving)
    return -float(reg.GetMetricValue()),from_itk(tx)


def estimate_3d(measured,voxel_to_scanner,model="learned"):
    fixed,mask=fixed_inputs(model)
    moving,c=moving_inputs(measured,voxel_to_scanner)
    candidates=[solver(fixed,mask,moving,c,deg) for deg in (-4.,15.,33.)]
    candidates.sort(key=lambda pair:pair[0],reverse=True)
    score,M=candidates[0]
    alt=candidates[1][1]
    return M,{"metric":"Mattes MI (3D)","score":score,"initial_center":c,
              "multistart_deg":relative_rotation(M,alt),
              "multistart_shift_mm":float(np.linalg.norm(M[:3,3]-alt[:3,3]))}

