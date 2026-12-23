"""From three predicted 2D supports and a frozen B pose to a 3D support estimate.

No source image, subject ID, motion field or reference segmentation is allowed here.
An ellipsoid alone would discard real anatomy. Fit the average training shape by
matching the signed distance on observed contours, with a weak quadratic prior.
"""
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import time,sys
import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import least_squares
from geometry import points,require_rigid
from .acquire import packet,path,DATA,LOC,OUT,load,save,sha
from .box_geometry import AT_FRAME
@lru_cache(None)
def template():
    f=DATA/'shape.npz';assert sha(f)==load(DATA/'shape.json')['template']
    with np.load(f,allow_pickle=False) as z:return {k:z[k] for k in z.files}
def contour(prob):
    # Use one filled support per plane. Border truncation is recorded independently.
    x=prob.astype('f4')/255.
    labels,n=ndi.label(x>=.5)
    if not n:return None
    hist=np.bincount(labels.ravel());j=hist[1:].argmax()+1
    if hist[j]<270:return None
    m=ndi.binary_fill_holes(labels==j)
    trimmed=bool(m[:2].any() or m[-2:].any() or m[:,:2].any() or m[:,-2:].any())
    pts=[]
    for ax in (0,1):
        i,j=np.nonzero(np.diff(m,axis=ax))
        a=x[i,j];b=x[i+int(ax==0),j+int(ax==1)]
        t=np.clip((.5-a)/np.where(abs(b-a)>1.e-4,b-a,1.),0,1)
        pts.append(np.column_stack([j+t*(ax==1),i+t*(ax==0),np.zeros(len(i))]))
    edge=np.concatenate(pts)
    if len(edge)<60:return None
    return edge,trimmed,float(1.-m.sum()/max(1,np.sum(x>=.5)))
def estimate(prob,geom,registration):
    frame=require_rigid(np.array(registration['M']))@AT_FRAME
    atlas_from_scanner=np.linalg.inv(frame)
    prior=template();mu=prior['mean_centre'];sizes=prior['sizes']
    all_points=[];trim=0;speckles=[]
    for p,g in zip(prob,geom,strict=True):
        c=contour(p)
        if c is None:continue
        edge,border,noise=c
        trim+=int(border);speckles.append(noise)
        all_points.append(points(atlas_from_scanner@g,edge))
    if len(all_points)<2:
        return dict(first=None,retry=None,review=['too_few_contours'],count=len(all_points),trim=trim)
    pts=np.vstack(all_points)
    low=pts.min(0);high=pts.max(0)
    lowq,highq=np.percentile(pts,[.35,99.65],axis=0)
    ctr0=.5*(lowq+highq);span0=highq-lowq
    xx=pts-mu
    scale=sizes/2
    # Parameterization in mm. The last 3 entries are changes to the half-size.
    lo=np.r_[np.full(3,-24.),scale*(prior['lo']-1)]
    hi=np.r_[np.full(3,24.),scale*(prior['hi']-1)]
    weight=np.sqrt(len(xx))*.15/np.r_[np.full(3,5.),.06*scale]
    def mapped(q):
        s=1.+q[3:]/scale
        y=(xx-q[:3])/s
        return ((y+mu-prior['affine'][:3,3])/2.).T,y,s
    def residual(q):
        idx,_,_=mapped(q)
        return np.r_[ndi.map_coordinates(prior['dist'],idx,order=1,mode='nearest',output=float),q*weight]
    def jac(q):
        idx,y,s=mapped(q)
        G=np.stack([ndi.map_coordinates(v,idx,order=1,mode='nearest',output=float) for v in prior['gradient']],axis=1)
        return np.vstack([np.hstack((-G/s,-G*y/(s*scale))),np.diag(weight)])
    def attempt(start):
        fit=least_squares(residual,np.clip(start,lo+.001,hi-.001),jac=jac,bounds=(lo,hi),
                 loss='soft_l1',f_scale=2.25,ftol=1e-5,xtol=2e-4,max_nfev=35)
        q=fit.x;s=1.+q[3:]/scale
        center=mu+q[:3];ext=sizes*s
        absres=abs(fit.fun[:-6])
        features=np.r_[center,ext,(low+high)/2,high-low,ctr0,span0,
                       np.median(absres),np.percentile(absres,90)]
        return dict(parameters=q,centre=center,sizes=ext,objective=float(fit.cost/len(xx)),
                    median_distance=float(np.median(absres)),p90=float(np.percentile(absres,90)),
                    features=features,limit=int(np.sum(np.minimum(hi-q,q-lo)<.02)),success=bool(fit.success))
    z0=attempt(np.zeros(6))
    flags=[]
    if trim:flags.append('border')
    if len(all_points)<3:flags.append('missing')
    if z0['p90']>9.5 or z0['median_distance']>4:flags.append('poor_template_match')
    if not z0['success']:flags.append('stopped')
    if z0['limit']:flags.append('scale_limit')
    # One retry if fit or registration was flagged. It never reads a reference.
    if flags or registration['flags']:
        start=np.r_[ctr0-mu,(span0-sizes)/2]+np.array([1.,-1.,1.,1.5,-1.,1.5])
        z1=attempt(start)
        best=min([z0,z1],key=lambda r:r['objective'])
        delta=abs(np.asarray(z1['parameters'])-np.asarray(z0['parameters']))
        if max(delta[:3])>3. or max(delta[3:])*2>5.:flags.append('unstable_size_or_centre')
        if z1['success'] and best['success'] and 'stopped' in flags:flags.remove('stopped')
    else:z1=None;best=z0
    # Preserve the unchanged GUI's B review flags. A shape fit cannot clear a
    # doubtful head orientation or confer acquisition permission.
    return dict(first=z0,retry=z1,chosen=int(best is not z0),review=registration['flags']+flags,
                count=len(all_points),trim=trim,speckle=max(speckles))
def process(item):
    k,rmeta,bhash=item
    obs=packet(k);bi=path(k);seg=LOC/'pred_masks'/(k+'.npy')
    b=load(bi)
    assert sha(obs)==b['input']==rmeta['image'] and sha(bi)==bhash and sha(seg)==rmeta['prediction']
    with np.load(obs,allow_pickle=False) as f:
        assert set(f.files)=={'images','pixel_to_scanner'} and f['images'].shape==(3,161,161)
        frames=f['pixel_to_scanner']
    v=np.load(seg,allow_pickle=False)
    assert v.shape==(3,161,161)
    d=estimate(v,frames,b)
    file=LOC/'fit'/(k+'.json');save(file,d)
    return k,sha(file)
def main(n):
    mask=load(OUT/'support_seal.json')
    b=load(OUT/'B_seal.json')['records']
    assert mask['model']==sha(DATA/'scout_support.json')
    assert len(b)==len(mask['records'])==909
    (LOC/'fit').mkdir(exist_ok=True,parents=True)
    tasks=[(r['packet'],r,b[r['packet']]) for r in mask['records']]
    report={}
    with ProcessPoolExecutor(n) as pool:
        start=time.time()
        for i,(k,sig) in enumerate(pool.map(process,tasks),1):
            report[k]=sig
            if i%150==0 or i==len(tasks):print('fit',i,'elapsed',round(time.time()-start,2),flush=True)
    save(OUT/'fit_seal.json',dict(inputs=sha(OUT/'support_seal.json'),B=sha(OUT/'B_seal.json'),
        template=sha(DATA/'shape.json'),fit=sha(Path(__file__)),records=report),True)
if __name__=='__main__':main(int(sys.argv[1]) if len(sys.argv)>1 else 3)
