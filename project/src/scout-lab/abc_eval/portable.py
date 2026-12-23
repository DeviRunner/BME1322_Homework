"""NumPy-only CNN inference from the current three scout images in the standard scanner geometry."""
import numpy as np
from functools import lru_cache
from scipy.special import expit,softmax
from scipy.spatial.transform import Rotation
from . import MODELS,load,sha
from geometry import homogeneous,require_rigid
from estimator import validate,MID

def conv(x,w,b,stride,groups):
    cout,cin,k,_=w.shape;pad=k//2
    v=np.pad(x,((0,0),(pad,pad),(pad,pad)),mode='constant')
    fields=np.lib.stride_tricks.sliding_window_view(v,(k,k),axis=(1,2))[:,::stride,::stride]
    _,h,width,_,_=fields.shape
    data=fields.reshape(groups,cin,h,width,k,k).transpose(0,1,4,5,2,3).reshape(groups,cin*k*k,h*width)
    out=w.reshape(groups,cout//groups,-1)@data
    out=out.reshape(cout,h,width)+b[:,None,None]
    return out*expit(out)
@lru_cache(2)
def weights(name):
    d=MODELS/name
    record=load(d/'cnn.json')
    assert record['source']==sha(MODELS/'fit.json') and record["portable"]==sha(d/"portable.npz")
    with np.load(d/"portable.npz",allow_pickle=False) as z: net={k:z[k] for k in z.files}
    f=load(MODELS/'fit.json')
    net['geometry']=np.array(f['development']['train']['geometry'])
    return net
def forward(x,net):
    x=x.astype(np.float32)/127.5-1.
    for i,(_,_,_,stride,groups) in enumerate(net['stages']):
        x=conv(x,net["w"+str(i)],net["b"+str(i)],stride,groups)
    x=net["fc0"]@x.reshape(-1)+net['fb0']
    return net["fc1"]@(x*expit(x))+net['fb1']
def infer(images,mats,name='cnn'):
    images,mats=validate(images,mats)
    net=weights(name)
    if images.shape!=(3,161,161) or not np.allclose(mats,net['geometry'],atol=1.e-6):
        raise ValueError("B requires the specified centered 1.5 mm scouts")
    lo,hi=np.percentile(images,[12.,96.])
    x=np.rint(np.clip((images-lo)/max(hi-lo,1.e-6),0.,1.2)*212.5).astype(np.uint8)
    raw=forward(x,net)
    pose=raw[:6]*net['sd']+net['mean']
    prob=softmax(raw[6:])
    category=('T1','T2','PD')[int(prob.argmax())]
    R=Rotation.from_rotvec(pose[3:],degrees=True).as_matrix()
    return require_rigid(homogeneous(R,pose[:3]-R@MID)),category,prob
def test(name='cnn'):
    from . import WORK,save
    model=weights(name)
    x=np.load(WORK/"learning/valid-X.npy",mmap_mode='r',allow_pickle=False)
    indices=model['check_indices']
    y=np.stack([forward(x[k],model) for k in indices])
    d=float(np.max(abs(y-model['check_result'])))
    print('PyTorch to NumPy',len(indices),'packets, maximum difference',d)
    assert d<.001
    save(MODELS/name/"export_test.json",dict(n=len(indices),max_delta=d,
         runner=sha(__file__),model=sha(MODELS/name/'portable.npz')),True)
if __name__=="__main__":test()
