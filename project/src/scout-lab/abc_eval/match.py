"""Offline image retrieval, separate from inference. Requires cv2 (CPU); no test predictions or scores are read.
Coarse masked ZNCC followed by joint display-window, in-plane and through-plane refinement.
"""
import argparse,time
import numpy as np,nibabel as nib,cv2
from scipy import ndimage as ndi
from scipy.optimize import minimize
from functools import lru_cache
from . import WORK,HERE,sha,load,save
from .panel_defs import LOC,fig,dataset,valid
cv2.setNumThreads(1)
DST=WORK/'retrieval'
P=3.35
def version():return sha(__file__)+'-'+sha(HERE/'panel_defs.py')
@lru_cache(20)
def query(k):
    ax,(x,y,x1,y1),pitch=LOC[k]
    img=cv2.imdecode(np.fromfile(str(fig(k)),dtype=np.uint8),cv2.IMREAD_COLOR)[y:y1,x:x1]
    q=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY).astype(np.float32)/255.
    valid=np.ones_like(q,bool)
    if not k.startswith("wm"):
        # Remove only near-white material connected to outer panel boundaries.
        z=q>.90
        borders=z.copy();borders[1:-1,1:-1]=False
        bg=ndi.binary_propagation(borders,mask=z)
        valid&=~ndi.binary_dilation(bg,iterations=1)
    color=np.ptp(img.astype(float),axis=-1)>26
    valid&=~ndi.binary_dilation(color,iterations=2 if k.startswith("wm") else 1)
    valid[:2]=False;valid[-2:]=False;valid[:,:2]=False;valid[:,-2:]=False
    if k=='wm_co':valid[:24,:18]=False
    if k=='wm_ax':valid[:23,:14]=False
    assert valid.sum()>.2*valid.size
    return q,valid.astype(np.float32)
def axes(ax):
    return ((1,2),(0,2),(0,1))[ax]
def layers(v,ax):
    # The master view increases in native x, or decreases in y for the sagittal plane.
    a,b=axes(ax)
    return v.transpose(ax,b,a)[:,::-1,::(-1 if ax==0 else 1)]
def stack(v,k,sp):
    ax=LOC[k][0]
    j=np.arange(1,v.shape[ax]-1,max(1,round(2.65/sp[ax])))
    a,b=axes(ax)
    t=layers(v,ax)
    w,h=[round(v.shape[s]*sp[s]/P) for s in (a,b)]
    pad=22
    # Physical distances in a uniformly reduced, padded display plane.
    cut=np.pad(np.stack([cv2.resize(t[m],(w,h),interpolation=cv2.INTER_AREA) for m in j]),
                ((0,0),(pad,pad),(pad,pad)),mode='constant')
    return cut,j,np.array([w,h]),pad
def sweep(v,k,sp):
    q,mask=query(k)
    ax,_,pitch=LOC[k]
    cut,idx,d,pad=stack(v,k,sp)
    n,h,w=cut.shape
    montage=np.ascontiguousarray(cut.reshape(n*h,w))
    power=montage**2
    hw=np.array(q.shape[::-1])
    best=[]
    # Physical scales, crop offsets, and unknown horizontal display convention.
    for mm in pitch*np.geomspace(.75,1.25,10):
        shape=tuple(np.maximum(8,np.round(hw*mm/P)).astype(int))
        wt=cv2.resize(mask,shape,interpolation=cv2.INTER_AREA)
        target=cv2.resize(q*mask,shape,interpolation=cv2.INTER_AREA)/np.maximum(wt,1.e-5)
        target-=np.sum(target*wt)/wt.sum()
        base=target*wt/np.sqrt(np.sum(target**2*wt)+1.e-10)
        for flip in ([1] if ax==0 else [1,-1]):
            zslice=slice(None,None,flip)
            def dot(m,y):
                r=cv2.matchTemplate(m,y[:,zslice],cv2.TM_CCORR)
                # Valid points only. No image is allowed to wrap into a neighboring slice.
                return np.lib.stride_tricks.as_strided(
                       r, shape=(n,h-shape[1]+1,w-shape[0]+1),strides=(h*r.strides[0],*r.strides),writeable=False)
            corr=dot(montage,base)
            var=dot(power,wt)-dot(montage,wt)**2/wt.sum()
            val=corr/np.sqrt(np.maximum(var,.001*wt.sum()))
            # Reject nearly empty fields. Negative texture alone is not a match.
            j=np.argmax(val.reshape(n,-1),axis=1);ii=np.arange(n)
            yy,xx=np.unravel_index(j,val.shape[1:])
            merit=val[ii,yy,xx]
            for m in merit.argsort()[-10:]:
                # Map pixel center of target to original array indices in layers().
                sc=np.array([v.shape[g] for g in axes(ax)])/d
                xy=(np.array([xx[m],yy[m]])+(np.array(shape)-1.)/2.-pad+.5)*sc-.5
                step=sc*np.array(shape)/hw
                best.append(dict(coarse=float(merit[m]),xy=xy,step=step,layer=int(idx[m]),flip=flip))
    chosen=[]
    for item in sorted(best,key=lambda z:-z['coarse']):
        if all(item['flip']!=r['flip'] or abs(item['layer']-r['layer'])*sp[ax]>5. or
               np.linalg.norm(item['xy']-r['xy'])>16. for r in chosen):
            chosen.append(item)
        if len(chosen)==6:break
    return chosen
def refgrade(v,k,sp,r,full=False):
    """Search sub-voxel layer position, ±in-plane rotation and scale. A stored result also includes the nearest actual native layer."""
    ax=LOC[k][0];src=layers(v,ax);q,w=query(k)
    h,b=q.shape
    speed=1 if full else (3 if k.startswith('wm') else 2)
    yy,xx=np.where(w[::speed,::speed]>.5)
    yy*=speed;xx*=speed
    grid=np.array([xx-(b-1)/2,yy-(h-1)/2],np.float64)
    y=q[yy,xx].astype(float)
    y=y-y.mean();y/=max(np.linalg.norm(y),1.e-9)
    sign=r['flip']
    center=np.array(r['xy'],float)
    step=np.array(r['step'],float)
    # Parameters in units of approximately one in-plane source voxel.
    def unpack(t):
        xy=center+t[:2]
        s=step*np.exp(t[2:4]/100)
        theta=t[4]/100
        c=np.cos(theta);sn=np.sin(theta)
        A=np.array([[c,-sn],[sn,c]])@np.diag([s[0]*sign,s[1]])
        return xy,A,r['layer']+t[5],s,theta
    # A prefilter approximates the finite pixels of the published thumbnail.
    rr=int(np.ceil(7/sp[ax]));z0=max(0,int(r['layer'])-rr);z1=min(src.shape[0],int(r['layer'])+rr+2)
    blur=max(.40,(step.mean()*.39))
    vol=np.stack([cv2.GaussianBlur(m,(0,0),blur) for m in src[z0:z1]])
    def evalat(t):
        xy,A,z,s,theta=unpack(t)
        pix=A@grid+xy[:,None]
        obs=ndi.map_coordinates(vol,[np.full(pix.shape[1],z-z0),pix[1],pix[0]],order=1,prefilter=False).astype(float)
        # Display's linear window can clip both tails. Grid of smooth monotone upper windows.
        o=np.minimum(obs,t[6]);o=np.maximum(o,t[7])
        o-=o.mean()
        return -float(np.sum(o*y)/(np.linalg.norm(o)+1.e-10))
    lo,hi=max(-5./sp[ax],z0-r['layer']),min(5./sp[ax],z1-1.-r['layer'])
    bounds=[(-16.,16.),(-16.,16.),(-13.,13.),(-13.,13.),(-7.,7.),(lo,hi),(.27,1.42),(.0,.23)]
    if full:
        initial=np.r_[0.,0.,0.,0.,r.get('angle',0)*100.,0.,r['window']]
    else:
        initial=np.r_[np.zeros(6),(.76 if k[1]=='7' else 1.06),.025]
    ret=minimize(evalat,initial,method='L-BFGS-B',bounds=bounds,
                options=dict(maxiter=33 if full else 21,eps=.002,maxls=10,ftol=1.e-8 if full else 5.e-7,gtol=1.e-6))
    xy,A,z,s,theta=unpack(ret.x)
    m=int(np.round(z))
    tests={}
    if full:
        for i in (m-2,m-1,m,m+1,m+2):
            t=ret.x.copy();t[5]=i-r['layer']
            tests[str(i)]=-evalat(t)
        m=int(max(tests,key=tests.get))
    return dict(coarse=r['coarse'],xy=xy,step=s,layer=z,nearest=m,flip=sign,cc=-float(ret.fun),
        window=ret.x[6:],angle=theta,affine2=A,integer_ncc=tests.get(str(m)),neighbors=tests)
def run(g,n,only=None):
    file=dataset(g,n)
    if not file.exists():print('missing',file.name);return
    tag=version();path=DST/g/f"{n:02d}.json"
    state=load(path) if path.exists() else {}
    if state.get('version')!=tag:
        state=dict(version=tag,source=sha(file),group=g,index=n,panels={})
    ob=nib.load(file)
    assert nib.aff2axcodes(ob.affine)==('R','A','S')
    sp=np.array(ob.header.get_zooms()[:3],float)
    v=None
    for k in valid(g):
        if k in state['panels'] or (only is not None and k not in only):continue
        if v is None:
            v=np.asarray(ob.dataobj,dtype=np.float32)
            scale=np.percentile(v[::3,::3,::3],99.7)
            state['scale']=scale
            v=np.clip(v/scale,0.,1.6)
        start=time.time()
        candidates=sweep(v,k,sp)
        close=sorted([refgrade(v,k,sp,t) for t in candidates],key=lambda r:-r['cc'])
        best=sorted([refgrade(v,k,sp,t,True) for t in close[:3]],key=lambda r:-r['cc'])
        state['panels'][k]=best
        save(path,state)
        r=best[0]
        print(g,n,k,"%.3f f%d z=%.1f (%.2f s)"%(r["cc"],r["flip"],r["layer"],time.time()-start),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--groups',nargs='+',default=['7','3','raw3','wm'])
    p.add_argument('--ids',nargs='+',type=int);p.add_argument('--only',nargs='+')
    args=p.parse_args()
    for n in args.ids or range(1,11):
        for g in args.groups:
            if g=='wm' and n>9:continue
            run(g,n,args.only)
if __name__=='__main__':main()
