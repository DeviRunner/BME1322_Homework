"""Extract held-out reference points from the original image, blind to the plans."""
import sys,time
import nibabel as nib
import numpy as np
from scipy import ndimage as ndi
from acquired_eval import nfbs_regions as seg
from . import ROOT, HERE, LOCAL, LOCK, sha, load, save, verify_files
from .select import source

def one(r,net):
    key=r['id']
    raw=source(r)
    mask=LOCAL/'masks'/(key+'.nii.gz')
    meta=mask.with_suffix('.json')
    m=load(meta)
    assert sha(raw)==m['image'] and sha(mask)==m['mask']
    dst=LOCAL/'regions'/(key+'.json')
    lab=dst.with_suffix('.npz')
    if not dst.exists():
        im=nib.as_closest_canonical(nib.load(raw))
        mi=nib.as_closest_canonical(nib.load(mask))
        assert nib.aff2axcodes(im.affine)==('R','A','S')
        assert mi.shape==im.shape
        np.testing.assert_allclose(im.affine,mi.affine,atol=1e-4)
        # Resample the scoring copies only. Keep the scanner obliquity and
        # the centre of the native voxel grid when changing pitch to 1 mm.
        pitch=np.linalg.norm(im.affine[:3,:3],axis=0)
        shape=np.rint(pitch*np.array(im.shape)).astype(int)
        old_from_new=np.eye(4)
        old_from_new[:3,:3]=np.diag(1./pitch)
        old_from_new[:3,3]=.5*((np.array(im.shape)-1)-(shape-1)/pitch)
        V=im.affine@old_from_new
        np.testing.assert_allclose(np.linalg.norm(V[:3,:3],axis=0),1.,atol=1e-6)
        def transform(x,order):
            return ndi.affine_transform(x,old_from_new[:3,:3],old_from_new[:3,3],output_shape=tuple(shape),
                                         order=order,mode='constant',prefilter=False)
        vol=transform(im.get_fdata(dtype=np.float32),1)
        support=transform(np.asarray(mi.dataobj,dtype='u1'),0)>0
        val,labels=seg.estimate(net,vol,support,V,128)
        if min(v['edge'] for v in val['points'])==0:
            val,labels=seg.estimate(net,vol,support,V,160)
        assert len(val['points'])==8
        np.savez_compressed(lab,segmentation=labels)
        save(dst,dict(protocol=sha(LOCK),image=m['image'],mask=m['mask'],segmentation=sha(lab),
                      code=sha(__file__),**val),True)
    v=load(dst)
    assert v['protocol']==sha(LOCK) and v['image']==m['image'] and v['mask']==m['mask']
    assert v['code']==sha(__file__) and v['segmentation']==sha(lab)
    return sha(dst)

if __name__=='__main__':
    spec=load(LOCK)
    verify_files(spec['files'])
    rows=spec['subjects']
    if '--available' in sys.argv:
        rows=[r for r in rows if (LOCAL/'masks'/(r['id']+'.nii.json')).exists()]
    (LOCAL/'regions').mkdir(exist_ok=True,parents=True)
    net,version=seg.session(6)
    res={}
    t=time.time()
    for j,r in enumerate(rows,1):
        res[r['id']]=one(r,net)
        if j==1 or j%5==0 or j==len(rows):
            print('Segmented',j,'/',len(rows),round(time.time()-t,1),'s',flush=True)
    if '--available' not in sys.argv:
        assert len(res)==40
        save(HERE/'regions.json',dict(protocol=sha(LOCK),code=sha(__file__),records=res,
                                      weights=seg.SHA,runtime=version),True)
