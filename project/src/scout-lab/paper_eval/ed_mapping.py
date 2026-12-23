"""Recover an Edinburgh figure frame for evaluation only.
The authors' T1-minus-T2 derivative uses T2 array indices. Fit a mapping
from T2 world RAS to the untouched T1 world RAS by two separate routes.
No predictions, scout data or model code.
"""
from pathlib import Path
import json
import SimpleITK as sitk, numpy as np,nibabel as nib
from scipy import ndimage as nd
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation
HERE=Path(__file__).resolve().parent
D=HERE.parent/'abc_eval/data/ED'
E=HERE/'work/ed_geometry.json'
def f(mod):return D/'sub-005/anat'/('sub-005_'+mod+'w.nii.gz')
def sitk_image(raw,aff):
    im=sitk.GetImageFromArray(np.ascontiguousarray(raw.transpose(2,1,0).astype('f4')))
    sp=np.linalg.norm(aff[:3,:3],axis=0)
    im.SetOrigin(aff[:3,3].tolist()); im.SetSpacing(sp.tolist())
    im.SetDirection((aff[:3,:3]/sp).ravel().tolist())
    return im
def fit(a,b,mode,seed):
    tr=sitk.Euler3DTransform()
    reg=sitk.ImageRegistrationMethod()
    reg.SetNumberOfThreads(2)
    if mode=='mi':reg.SetMetricAsMattesMutualInformation(48)
    else:reg.SetMetricAsCorrelation()
    reg.SetMetricSamplingStrategy(reg.RANDOM)
    reg.SetMetricSamplingPercentage(.034,seed)
    reg.SetInterpolator(sitk.sitkLinear)
    reg.SetOptimizerAsRegularStepGradientDescent(1.8,.002,140,relaxationFactor=.6,gradientMagnitudeTolerance=2e-7)
    reg.SetOptimizerScalesFromPhysicalShift()
    reg.SetShrinkFactorsPerLevel([4,2,1])
    reg.SetSmoothingSigmasPerLevel([2,1,0])
    reg.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
    reg.SetInitialTransform(tr,inPlace=True)
    reg.Execute(a,b)
    mat=np.eye(4)
    mat[:3,:3]=np.array(tr.GetMatrix()).reshape(3,3);mat[:3,3]=tr.GetTranslation()
    return mat
def ncc(y,x):return np.corrcoef(y,x)[0,1]
def register():
    sitk.ProcessObject.SetGlobalDefaultNumberOfThreads(2)
    a,b=[nib.load(f(k)) for k in ('T1','T2')]
    x=a.get_fdata(dtype='f4'); y=b.get_fdata(dtype='f4')
    z=nib.load(D/'derivatives/sub-005/anat/sub-005_T1wCoregT2wDifference.nii').get_fdata(dtype='f4')
    assert z.shape==y.shape
    t1=sitk_image(np.clip(x,0,1600),a.affine)
    first=fit(sitk_image(np.clip(y,0,2200),b.affine),t1,'mi',645)
    second=fit(sitk_image(np.clip(z,0,17000),b.affine),t1,'corr',839)
    print('MI and difference fits',first.round(3),second.round(3),flush=True)
    def points(mat,ijk):return mat[:3,:3]@ijk+mat[:3,3:4]
    vol=lambda img,s:img-nd.gaussian_filter(img,s)
    hx=vol(x,(2.5,2.,2.5));hy=vol(y,(2.5,2.5,1.25));hz=vol(z,(2.5,2.5,1.25))
    ijk=np.array(np.where((z>1500)|(y>320)))
    ijk=ijk[:,np.random.default_rng(455).choice(ijk.shape[1],135000,replace=False)]
    xyz=points(b.affine,ijk)
    t2_vals=hy[tuple(ijk)]
    diff=hz[tuple(ijk)]
    # In the difference image the T2 term is known and independent of the T1 fit.
    def evalm(M,ss):
        new=points(np.linalg.inv(a.affine)@M,xyz[:,ss])
        src=nd.map_coordinates(hx,new,order=1,prefilter=False)
        X=np.column_stack([src,t2_vals[ss],np.ones_like(src)])
        co=np.linalg.lstsq(X,diff[ss],rcond=None)[0]
        return float(ncc(diff[ss],X@co)),co
    a1,b1=slice(0,45000),slice(45000,None)
    print('alignment check',[(evalm(v,b1)[0],evalm(v,b1)[1].tolist())for v in [np.eye(4),first,second]],flush=True)
    start=max([first,second],key=lambda v:evalm(v,a1)[0])
    def h(u):
        m=np.eye(4)
        m[:3,:3]=Rotation.from_rotvec(u[:3]/70.).as_matrix()
        m[:3,3]=u[3:]
        return m@start
    opt=minimize(lambda u:-evalm(h(u),a1)[0],np.zeros(6),method='L-BFGS-B',bounds=[(-5,5)]*6,options=dict(eps=.0003,maxiter=36))
    final=h(opt.x)
    r,co=evalm(final,b1)
    delta=np.linalg.norm(points(first-final,xyz[:,b1]),axis=0)
    print('T1 from T2',final.round(4),'agreement',r,co,'MI vs final mm',np.percentile(delta,[50,95]),flush=True)
    obj=dict(T1_from_T2=final.tolist(),MI=first.tolist(),difference=second.tolist(),coefficients=co.tolist(),r=float(r),
        sample=90000,median_mm=float(np.median(delta)),p95_mm=float(np.percentile(delta,95)))
    E.write_text(json.dumps(obj,indent=2),encoding="utf8")
if __name__=='__main__':register()
