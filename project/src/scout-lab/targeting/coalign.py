"""For evaluation and the final virtual T2 readout only, after T1-only inference.

Relate the released 7T T2 reference series and its labels to the same person's
independent T1 scanner frame. No participant masks or agent geometry in this fit.
"""
from pathlib import Path
import numpy as np
import SimpleITK as itk
import nibabel as nib
from geometry import homogeneous,array,write_json,read_json,points,relative_rotation,require_rigid
from simulate import perturbation
from full_model import as_itk,from_itk
from fetch_data import digest
from .sources import DATA,scan_path
from .experiment import RUN,OUT

def volume(sub):
    return DATA/"chu"/("t2_s"+sub[-2:]+"_0.7.nii")

def small(path,step):
    img=nib.load(path)
    a=np.asanyarray(img.dataobj)[::step[0],::step[1],::step[2]].astype("float32")
    A=img.affine@np.diag([*step,1])
    v=np.clip(a/np.percentile(a,99.6),0,1.1)
    return as_itk(v,A)

def solve(fixed,moving):
    pose=itk.Euler3DTransform()
    pose.SetCenter(fixed.TransformContinuousIndexToPhysicalPoint(tuple((np.asarray(fixed.GetSize())-1)/2)))
    reg=itk.ImageRegistrationMethod()
    reg.SetMetricAsMattesMutualInformation(numberOfHistogramBins=48)
    reg.SetMetricSamplingStrategy(reg.REGULAR)
    reg.SetMetricSamplingPercentagePerLevel([.4,.11,.055],seed=7201)
    reg.SetInterpolator(itk.sitkLinear)
    reg.SetShrinkFactorsPerLevel([3,2,1])
    reg.SetSmoothingSigmasPerLevel([2.2,1.4,.65])
    reg.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
    reg.SetOptimizerAsRegularStepGradientDescent(learningRate=1.6,minStep=.018,
            numberOfIterations=110,relaxationFactor=.62,gradientMagnitudeTolerance=1.e-6)
    reg.SetOptimizerScalesFromPhysicalShift()
    reg.SetInitialTransform(pose,inPlace=True)
    reg.Execute(fixed,moving)
    return from_itk(pose),float(-reg.GetMetricValue())

def path_for(sub):
    return OUT/(sub+"_T2_to_T1.json")

def frame(sub):
    return perturbation(sub,1)@require_rigid(read_json(path_for(sub))["T1_from_T2"])

def align(sub):
    assert sub in ("chu-10","chu-12")
    assert (RUN/"manifest.json").is_file()
    path=RUN/sub/"hippocampus/prediction.json"
    assert digest(path)==read_json(RUN/"manifest.json")[path.relative_to(RUN).as_posix()]
    T1=small(scan_path(sub),(2,2,2))
    T2=small(volume(sub),(3,3,2))
    R,val=solve(T2,T1)
    F,other=solve(T1,T2)
    # Check closure on a fixed 6-cm radius around acquisition center. This is
    # a registration stability diagnostic, not a ground truth accuracy estimate.
    grid=np.asarray(np.mgrid[-40:41:40,-40:41:40,-40:41:40]).reshape(3,-1).T
    center=np.array(T2.TransformContinuousIndexToPhysicalPoint(tuple((np.asarray(T2.GetSize())-1)/2)))*[-1,-1,1]
    x=grid+center
    e=np.linalg.norm(points(F@R,x)-x,axis=1)
    write_json(path_for(sub),dict(T1_from_T2=R,T2_from_T1=F,forward_mi=val,reverse_mi=other,
        t2_sha=digest(volume(sub)),t1_sha=digest(scan_path(sub)),
        closure_deg=relative_rotation(F@R,np.eye(4)),median_closure_mm=np.median(e),
        max_closure_mm=np.max(e),scope="paired evaluation after T1 prescription only, no AFIDs or contours in fit"))
    print(sub,"T1<-T2",np.round(R[:3],3),"closure mm",np.round(np.median(e),3),flush=True)

if __name__=="__main__":
    for s in ("chu-10","chu-12"):align(s)
