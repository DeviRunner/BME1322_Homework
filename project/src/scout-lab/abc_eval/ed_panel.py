"""Figure 5a identifies participant 5 and left hemisphere. Recover the layer in its original T1–T2 display grid."""
from . import DATA,MAN,OUT,WORK,ROOT,load,save,sha
from PIL import Image
import numpy as np,nibabel as nib
from scipy import ndimage as ndi
from scipy.optimize import minimize

PANEL=DATA/'papers/sulci/Fig5.jpg'
DIR=OUT/'paper_planes'
EFILE=MAN/'ed_paper_plane.json'
def path(n):return DATA/'ED/derivatives'/f'sub-{n:03d}'/'anat'/f'sub-{n:03d}_T1wCoregT2wDifference.nii'
def ed_t2(n):return DATA/'ED'/f'sub-{n:03d}'/'anat'/f'sub-{n:03d}_T2w.nii.gz'
def prepare():
    p=Image.open(PANEL).convert("RGB").crop((2,2,406,310))
    q=np.asarray(p).astype(np.float32)/255
    valid=~ndi.binary_dilation(np.ptp(q,axis=-1)>.08,iterations=3)
    valid[268:,:102]=False;valid[274:,364:]=False
    valid[:2]=False;valid[-2:]=False;valid[:,:2]=False;valid[:,-2:]=False
    wanted=q.mean(axis=-1)
    im=nib.load(path(5));v=np.asanyarray(im.dataobj,dtype=np.float32)
    assert v.shape==(256,256,80)
    v=v.transpose(0,2,1)[:,::-1].copy();v=np.clip(v/16000.,-.38,1.45)
    return p,wanted,valid.astype(np.float32),v
def coarse(q,w,v):
    import cv2
    cv2.setNumThreads(1)
    rows=[]
    for zoom in np.arange(.26,.521,.015):
        shape=(round(q.shape[1]*zoom),round(q.shape[0]*zoom/2.))
        if shape[1]>v.shape[1]:continue
        wt=cv2.resize(w,shape,interpolation=cv2.INTER_AREA)
        a=cv2.resize(q*w,shape,interpolation=cv2.INTER_AREA)/np.maximum(wt,1.e-5)
        a-=np.sum(a*wt)/wt.sum()
        b=a*wt/np.sqrt((wt*a**2).sum()+1.e-10)
        for z in range(256):
            data=v[z]
            def hit(x,m):return cv2.matchTemplate(x,m,cv2.TM_CCORR)
            vals=hit(data,b)/np.sqrt(np.maximum(hit(data**2,wt)-hit(data,wt)**2/wt.sum(),.004*wt.sum()))
            y,x=np.unravel_index(vals.argmax(),vals.shape)
            rows.append(dict(cc=float(vals[y,x]),center=[float(x+(shape[0]-1)/2.),float(y+(shape[1]-1)/2.)],
                 index=z,spacing=[shape[0]/q.shape[1],shape[1]/q.shape[0]]))
    top=[]
    for s in sorted(rows,key=lambda r:-r['cc']):
        if any(abs(s['index']-r['index'])<2 for r in top):continue
        top.append(s)
        if len(top)==26:break
    return top
def project(grid,t,seed):
    center=np.array(seed['center'])+t[:2]*[1.,.5]
    step=np.array(seed['spacing'])*np.exp(t[2:4]/80)
    theta=t[4]*.01
    c,s=np.cos(theta),np.sin(theta)
    A=np.array([[c,-s*2],[s/2,c]])@np.diag(step)
    return A@grid+center[:,None]
def show(x,t):return np.clip((x-t[5])/(t[6]-t[5]),0.,1.)
def refine(q,mask,v,seed,i,factor=4,initial=None):
    h,w=q.shape
    iy,ix=np.where(mask[::factor,::factor])
    iy*=factor;ix*=factor
    y=q[iy,ix].astype(float)
    y-=y.mean();y/=np.linalg.norm(y)
    grid=np.array([ix-(w-1)/2.,iy-(h-1)/2.])
    def cost(t):
        pix=project(grid,t,seed)
        x=ndi.map_coordinates(v[i],pix[::-1],order=1,prefilter=False).astype(float)
        x=show(x,t);x-=x.mean()
        return -float((x*y).sum()/(np.linalg.norm(x)+1.e-12))
    if initial is None:initial=np.r_[np.zeros(5),0.,1.]
    res=minimize(cost,initial,method='L-BFGS-B',bounds=[(-10,10),(-10,10),(-14,14),(-14,14),(-6,6),(-.28,.18),(.31,1.42)],
          options={'maxiter':45,'ftol':1.e-10,'eps':.0005,'gtol':1.e-6})
    return dict(ncc=-float(res.fun),index=i,fit=res.x,start=seed)
def main():
    p,q,mask,v=prepare()
    cand=coarse(q,mask,v)
    for r in cand[:3]:print("coarse",r,flush=True)
    matches=sorted([refine(q,mask,v,r,r['index']) for r in cand],key=lambda r:-r['ncc'])
    best=matches[0];z=best['index']
    trials=[refine(q,mask,v,best['start'],i,2,best['fit']) for i in range(z-3,z+4)]
    trials+=matches
    trials.sort(key=lambda r:-r['ncc'])
    uniq={}
    for obj in trials:uniq.setdefault(obj['index'],obj)
    rows=sorted(uniq.values(),key=lambda r:-r['ncc'])
    best=rows[0];z=best['index']
    h,w=q.shape;yy,xx=np.mgrid[:h,:w]
    pix=project(np.stack([(xx-xx.mean()).ravel(),(yy-yy.mean()).ravel()]),best['fit'],best['start'])
    x=ndi.map_coordinates(v[z],pix[::-1],order=1,prefilter=False).reshape(q.shape)
    img=Image.fromarray(np.rint(show(x,best['fit'])*255).astype('uint8'))
    DIR.mkdir(exist_ok=True,parents=True)
    img.save(DIR/'ed_sa_match.png');p.save(DIR/'ed_sa_paper.png')
    alt=next(r for r in rows if abs(r['index']-z)>=5)
    print('best',z,best['ncc'],'others',[(r['index'],round(r['ncc'],3)) for r in rows[:8]],'far',alt['ncc'],flush=True)
    assert best['ncc']>=.90 and best['ncc']-alt['ncc']>.07 and z>127
    result=dict(subject='ED05',target='cg',key='ed_sa',panel='Fig. 5a',doi='10.1038/sdata.2019.1',
      thumbnail=sha(PANEL),source=sha(path(5)),raw=sha(ed_t2(5)),layer=z,
      best=best,next_5mm=alt,distinct_fits=rows,version=sha(__file__))
    save(EFILE,result,True)
if __name__=='__main__':main()
