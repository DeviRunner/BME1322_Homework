"""Independent full-volume *proxy* support for development and the AFID sensitivity study.

FreeSurfer SynthStrip 1, Hoopes et al., 2022. This independent PyTorch adapter uses
the public MIT weights, a centred LIA grid, half precision on CUDA, and evaluates
the full-resolution convolutions in overlapping slabs. It is NOT used on NFBS,
and the deployed 3-slice model does not access its masks or the original MRI.
Model: https://surfer.nmr.mgh.harvard.edu/docs/synthstrip/
Reference: https://github.com/freesurfer/freesurfer/blob/dev/mri_synthstrip/mri_synthstrip
"""
from pathlib import Path
import sys,hashlib,json,time,os,urllib.request,gc
import torch
from torch.nn import functional as F
import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

BASE=Path(__file__).resolve().parent
ROOT=BASE.parent
LOC=BASE/'local'
WEIGHTS=LOC/'download/synthstrip.1.pt'
URL='https://surfer.nmr.mgh.harvard.edu/docs/synthstrip/requirements/synthstrip.1.pt'
DIGEST='37417f802196186441aae3e7f385d94f8a98c64a88acaeaa2723af995c653e33'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def weights(device):
    if not WEIGHTS.exists():
        WEIGHTS.parent.mkdir(parents=True,exist_ok=True)
        urllib.request.urlretrieve(URL,WEIGHTS)
    assert sha(WEIGHTS)==DIGEST
    raw=torch.load(WEIGHTS,map_location='cpu',weights_only=True)['model_state_dict']
    dtype=torch.float16 if device=='cuda' else torch.float32
    return {k:v.to(device=device,dtype=dtype) for k,v in raw.items()}
def block(x,w,tag,num=2):
    for n in range(num):
        base=tag+'.'+str(n)+'.conv.'
        x=F.conv3d(x,w[base+'weight'],w[base+'bias'],padding=1)
        if tag!='remaining' or n<2:x=F.leaky_relu_(x,negative_slope=.2)
    return x
def up(x):return F.interpolate(x,scale_factor=2,mode='nearest')
def join(x,other):return torch.cat((up(x),other),dim=1)
def final(x,skip,w,chunk):
    depth=skip.size(2);result=[]
    for start in range(0,depth,chunk):
        end=min(depth,start+chunk)
        lo=max(start-4,0);hi=min(end+4,depth)
        tile=join(x[:,:,lo//2:hi//2],skip[:,:,lo:hi])
        z=block(tile,w,'remaining',3)
        result.append(z[0,0,start-lo:end-lo].float().cpu().numpy().copy())
        del z,tile
    return np.concatenate(result,axis=0)
@torch.inference_mode()
def predict(x,w,chunk=16):
    t=torch.from_numpy(x[None,None]).to(next(iter(w.values())))
    skips=[]
    for i in range(6):
        t=block(t,w,'encoder.'+str(i))
        skips.append(t)
        t=F.max_pool3d(t,2)
    for i in range(6):
        t=block(t,w,'decoder.'+str(i))
        if i<5:t=join(t,skips.pop())
    return final(t,skips.pop(),w,chunk)
def warp(x,M,shape,order,fill=0):
    return ndi.affine_transform(x,M[:3,:3],M[:3,3],order=order,mode='constant',
                     output_shape=tuple(shape),output=np.float32,cval=fill,prefilter=False)
def conform(obj):
    ori=nib.orientations
    tr=ori.ornt_transform(ori.io_orientation(obj.affine),ori.axcodes2ornt(('L','I','A')))
    oriented=obj.as_reoriented(tr)
    shape=np.asarray(oriented.shape)
    vox=np.linalg.norm(oriented.affine[:3,:3],axis=0)
    # Orient to LIA without rotating away scanner obliquity. No mask/landmark centering.
    size=np.maximum(1,np.round(shape*vox).astype(int))
    X=np.eye(4);X[:3,:3]=np.diag(1./vox);X[:3,3]=.5*(shape-1)-.5*(size-1)/vox
    arr=np.asanyarray(oriented.dataobj,dtype=np.float32)
    x=warp(arr,X,size,0)
    bbox=ndi.find_objects((x>0).view('u1'),max_label=1)[0]
    assert bbox is not None
    first=np.array([sl.start for sl in bbox]);last=np.array([sl.stop for sl in bbox])
    target=np.clip(((last-first+63)//64)*64,192,320)
    start=(first+last-target)//2
    Y=np.eye(4);Y[:3,3]=start
    y=warp(x,Y,target,0)
    y-=y.min()
    y/=max(float(np.percentile(y,99)),1.e-7)
    np.clip(y,0,1,out=y)
    dst=oriented.affine@X@Y
    return y,np.linalg.solve(dst,obj.affine)
def compute(r,w):
    assert r['role'] in ('train','valid','lhsdev','lhstest','snsx')
    dest=LOC/'proxy'/(r['id']+'.nii.gz')
    record=dest.with_suffix('.json')
    if record.exists():
        d=json.loads(record.read_text())
        assert d['source']==r['sha'] and d['mask']==sha(dest) and d['code']==sha(Path(__file__))
        return d
    file=ROOT/r['source']
    assert sha(file)==r['sha']
    img=nib.load(file)
    x,M=conform(img)
    y=predict(x,w)
    assert np.isfinite(y).all()
    raw=warp(y,M,img.shape,1,100)<1.
    cc,n=ndi.label(raw)
    areas=np.bincount(cc.ravel())
    assert n>0
    mask=cc==(1+np.argmax(areas[1:]))
    del raw,cc
    mask=ndi.binary_fill_holes(mask)
    volume=abs(float(np.linalg.det(img.affine[:3,:3])))*mask.sum()/1000.
    edges=[bool(np.take(mask,[0,-1],axis=ax).any()) for ax in range(3)]
    nii=nib.Nifti1Image(mask.astype('u1'),img.affine)
    nii.header.set_xyzt_units('mm')
    nib.save(nii,dest)
    d=dict(id=r['id'],role=r['role'],source=r['sha'],code=sha(Path(__file__)),model=DIGEST,
           proxy_ml=float(volume),edge_axes=edges,mask=sha(dest),grid=list(x.shape))
    record.write_text(json.dumps(d),encoding='utf8')
    return d
def main():
    torch.set_num_threads(2);torch.backends.cudnn.benchmark=False
    device='cuda' if torch.cuda.is_available() and '--cpu' not in sys.argv else 'cpu'
    (LOC/'proxy').mkdir(exist_ok=True,parents=True)
    w=weights(device)
    # Check spatial equivalence of the tiled last layer, including its halo.
    np.random.seed(72)
    small=np.random.rand(64,64,64).astype(np.float32)
    a,b=predict(small,w,16),predict(small,w,64)
    print(device,'tile max residual',float(np.max(abs(a-b))),flush=True)
    np.testing.assert_allclose(a,b,atol=.15,rtol=.01)
    subjects=json.loads((BASE/'data/split.json').read_text(encoding='utf8'))['subjects']
    people=sorted([r for r in subjects if r['role']!='nfbs'],
                  key=lambda r:['train','valid','lhsdev','lhstest','snsx'].index(r['role']))
    t0=time.time();all_rows=[]
    for j,r in enumerate(people):
        try:d=compute(r,w)
        except torch.cuda.OutOfMemoryError:
            gc.collect();torch.cuda.empty_cache()
            d=compute(r,weights('cpu'))
        all_rows.append(d)
        if j==0 or (j+1)%5==0 or j==len(people)-1:
            print(j+1,r['role'],r['id'],'volume ml',round(d['proxy_ml']),'grid',d['grid'],
                  'seconds',round(time.time()-t0,1),'max allocated MB',round(torch.cuda.max_memory_allocated()/2**20),flush=True)
        if '--one' in sys.argv:return
    assert len(all_rows)==178
    (BASE/'out/proxy.json').write_text(json.dumps(dict(url=URL,sha=DIGEST,cases=all_rows),indent=1),encoding='utf8')
if __name__=='__main__':main()
