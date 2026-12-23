"""Recover Puccio Fig. 1 display windows using only public paper + NFBS.
No code supplied by the model and no Agent plan is read here.
The corrected red silhouette initializes a search over all 125 volumes.
Then check independent grey texture in the corrected mask and report
the top different person and other planes for each panel separately.
"""
from pathlib import Path
import json, numpy as np, nibabel as nib
from scipy.ndimage import map_coordinates, gaussian_filter, binary_erosion
from scipy.optimize import minimize
from PIL import Image
from concurrent.futures import ThreadPoolExecutor

BASE=Path(__file__).resolve().parent
HERE=BASE/'work'
D=BASE.parent/'proposal_eval/local/nfbs'
IDS=sorted(x.name[:-7] for x in (D/'mask').glob('*.nii.gz'))
BBOX={'axial':(206,15,356,193),'coronal':(206,196,356,349)}
def roi(plane):
    x,y,r,b=BBOX[plane]
    return np.asarray(Image.open(HERE/'NFBS1.jpg'),float)[y:b,x:r,:3]
def load(s,t):
    v=nib.load(D/t/(s+'.nii.gz'))
    assert nib.aff2axcodes(v.affine)==('P','I','R')
    return np.asanyarray(v.dataobj)
def summary(p):
    img=roi(p)
    a=(img[:,:,0]-img[:,:,1])>43
    y,x=np.where(a)
    return np.array([x.mean(),y.mean()]),np.array([x.std(),y.std()]),a,img.mean(axis=2)
def ncc(a,b):
    a=a.astype('float64'); b=b.astype('float64')
    a-=a.mean(); b-=b.mean()
    return float(np.sum(a*b)/np.sqrt(max(1e-20,np.sum(a*a)*np.sum(b*b))))
def rawfit(source,plane,vol,g):
    mu,sd,mask,intensity=summary(plane)
    # image rows run towards posterior (axial) / inferior (coronal)
    # image columns run towards left or right (both conventions tried).
    good=binary_erosion(mask,iterations=3)
    yi,xi=np.where(good)
    pix=np.stack((xi-mu[0],yi-mu[1])).astype(float)
    vals=intensity[yi,xi]
    ns=np.arange(vol.shape[0])
    rows=[]
    for sign in [-1,1]:
        xy=np.array([g['cx'],g['cy']])
        dx,dy=g['steps']
        scale0=(dx+dy)/2
        init=np.r_[xy,scale0,scale0]
        def intensity_score(z,t,step=1):
            u,v=pix[:,::step]
            ix=t[0]+sign*t[2]*u
            iy=t[1]+t[3]*v
            out=map_coordinates(vol[z],(iy,ix),order=1,output=np.float32,prefilter=False)
            return ncc(vals[::step],out)
        z=g['idx']
        q=intensity_score(z,init,2)
        rows.append(dict(sid=source,plane=plane,idx=z,sign=sign,xy=init[:2].tolist(),steps=init[2:].tolist(),coarse=q,dice=g['dice']))
    return rows
def coarse(s):
    a=load(s,'mask').astype('uint8')
    v=load(s,'t1')
    data={}
    for p in BBOX:
        mu,sd,mask,im=summary(p)
        vol=a.swapaxes(0,1) if p=='axial' else a
        arr=v.swapaxes(0,1) if p=='axial' else v
        y,x=np.mgrid[3:im.shape[0]-3:5,3:im.shape[1]-3:5]
        px=(x-mu[0]).ravel();py=(y-mu[1]).ravel()
        ref=mask[y,x].ravel()
        mass=vol.sum((1,2))
        choices=np.where((mass>.82*mask.sum())&(mass<3.6*mask.sum()))[0]
        # 1-D moments of each real slice, to estimate its plausible figure scale.
        wx=vol.sum(axis=1).astype(float); wy=vol.sum(axis=2).astype(float)
        def m(w):
            x=np.arange(w.shape[1],dtype=float)
            d=np.maximum(mass,1)
            mu=w@x/d
            return mu,np.sqrt(np.maximum((w@np.square(x))/d-mu**2,0))
        cx,sx=m(wx); cy,sy=m(wy)
        tmp=[]
        for i in choices:
            dx=sx[i]/sd[0];dy=sy[i]/sd[1]
            if not .88<dx/dy<1.14:continue
            scale=(dx+dy)/2
            for sign in [1,-1]:
                ix=np.rint(cx[i]+sign*px*scale).astype(int)
                iy=np.rint(cy[i]+py*scale).astype(int)
                pred=vol[i,iy.clip(0,vol.shape[1]-1),ix.clip(0,vol.shape[2]-1)]
                dice=2.*np.sum(ref*pred)/(ref.sum()+pred.sum())
                tmp.append(dict(idx=int(i),cx=cx[i],cy=cy[i],steps=[dx,dy],dice=float(dice)))
        hits=[]
        keep=set()
        for r in sorted(tmp,key=lambda a:-a['dice']):
            if r['idx'] in keep:continue
            keep.add(r['idx'])
            hits.extend(rawfit(s,p,arr,r))
            if len(keep)>=12:break
        data[p]=sorted(hits,key=lambda r:-r['coarse'])[:4]
    return data

def refine(s,p,starts):
    mu,sd,mask,im=summary(p)
    v=load(s,'t1')
    vols=v.swapaxes(0,1) if p=='axial' else v
    yi,xi=np.where(binary_erosion(mask,iterations=3))
    xx,yy=xi-mu[0],yi-mu[1]
    truth=im[yi,xi]
    tissue=load(s,'mask')
    if p=='axial':tissue=tissue.swapaxes(0,1)
    out=[]
    for r in starts:
        sign=r['sign']
        def fit(z,start):
            img=gaussian_filter(vols[z].astype('f4'),.39)
            def score(w,step=2):
                x,y,u,h=w
                col=x+sign*xx[::step]*u
                row=y+yy[::step]*h
                obs=map_coordinates(img,(row,col),order=1,prefilter=False)
                return ncc(obs,truth[::step])
            b=np.r_[4.,4.,.12,.12]
            t=minimize(lambda s:-score(s),start,method='L-BFGS-B',bounds=list(zip(start-b,start+b)),options=dict(maxiter=24,eps=1.e-4))
            x,y,u,h=t.x
            iy,ix=np.mgrid[:im.shape[0],:im.shape[1]]
            a=map_coordinates(tissue[z],(y+(iy-mu[1])*h,x+(ix-mu[0])*sign*u),order=0)>0
            return dict(source=s,view=p,idx=int(z),ncc=score(t.x,1),dice=float(2*np.sum(a&mask)/(a.sum()+mask.sum())),origin=mu.tolist(),
                xy=[x,y],sign=sign,step=[u,h],bbox=BBOX[p])
        out.append(fit(r['idx'],np.r_[r['xy'],r['steps']]))
    best=max(out,key=lambda r:r['ncc'])
    for i in range(best['idx']-7,best['idx']+8):
        if i!=best['idx']:out.append(fit(i,np.r_[best['xy'],best['step']]))
    return sorted(out,key=lambda r:-r['ncc'])
def main():
    assert len(IDS)==125
    rough=HERE/'nfbs_coarse.json'
    if not rough.exists():
        with ThreadPoolExecutor(3)as pool:allrows=list(pool.map(coarse,IDS))
        rough.write_text(json.dumps(allrows),encoding='utf8')
    allrows=json.loads(rough.read_text(encoding='utf8'))
    answer={}
    for p in BBOX:
        rows=sorted([d[p] for d in allrows if d[p]],key=lambda r:-r[0]['coarse'])
        print(p,len(rows),'candidates',[(r[0]['sid'],round(r[0]['coarse'],3),r[0]['idx']) for r in rows[:6]],flush=True)
        with ThreadPoolExecutor(3)as pool:
            fits=list(pool.map(lambda x:refine(x[0]['sid'],p,x),rows[:8]))
        fits.sort(key=lambda z:-z[0]['ncc'])
        most=fits[0][0]; nxt=fits[1][0]
        z=most['idx']
        answer[p]=dict(top=most,second=nxt,nearest5=next(f for f in fits[0] if abs(f['idx']-z)>=5),
           other_candidates=[r[0]for r in fits[2:]],source_count=len(IDS),scored_count=len(rows),full_refits=len(fits))
        print(p,most,'next',round(nxt['ncc'],4),flush=True)
    (HERE/'nfbs_plates.json').write_text(json.dumps(answer,indent=2),encoding='utf8')
if __name__=='__main__':main()
