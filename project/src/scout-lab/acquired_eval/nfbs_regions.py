"""Exploratory internal targets on NFBS. This module NEVER sees a planning transform.

Frozen SynthSeg 2.0 non-robust U-Net, QSMxT ONNX export. Local, reduced-FOV
postprocessing for central structures only, not the full FreeSurfer pipeline.
"""
import argparse,sys,time
import numpy as np
import nibabel as nib
from scipy import ndimage as ndi
from geometry import points
from proposal_eval.box_geometry import support_file
from . import HERE,ROOT,LOCK,LOCAL,sha,load,save

URL='https://huggingface.co/qsmxt/qsm-onnx-weights/resolve/main/synthseg-2.0.onnx'
SHA='c0a09b745d50527fceb36f2a6876991a8e41a11b3daa6eb1aa368c69a96d76d1'
NET=LOCAL/'synthseg-2.0.onnx'
DIR=LOCAL/'regions'
CONFIG=HERE/'regions_protocol.json'
# Posterior order from the official prediction script (unique sorted label values).
LABELS=[0,2,3,4,5,7,8,10,11,12,13,14,15,16,17,18,24,26,28,41,42,43,44,46,47,49,50,51,52,53,54,58,60]
ROIS={'L caudate':11,'R caudate':50,'L putamen':12,'R putamen':51,
      'L thalamus':10,'R thalamus':49,'L hippocampus':17,'R hippocampus':53}
SWAP=list(range(33))
for i,j in zip([1,2,3,4,5,6,7,8,9,10,14,15,17,18],range(19,33),strict=True):
    SWAP[i],SWAP[j]=j,i
assert all(SWAP[SWAP[j]]==j for j in SWAP)


def session(threads):
    assert sha(NET)==SHA
    sys.path.insert(0,str(LOCAL/'onnxlib'))
    import onnxruntime as ort
    s=ort.SessionOptions()
    s.intra_op_num_threads=threads
    s.enable_cpu_mem_arena=False
    s.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    s.add_session_config_entry('session.intra_op.allow_spinning','0')
    s.add_session_config_entry('session.inter_op.allow_spinning','0')
    net=ort.InferenceSession(str(NET),s,providers=['CPUExecutionProvider'])
    assert net.get_inputs()[0].name=='image' and net.get_outputs()[0].shape[-1]==33
    return net,ort.__version__


def component(seg,code):
    # Keep just the largest 26-connected component of each structure.
    lab,n=ndi.label(seg==code,structure=np.ones((3,3,3),np.uint8))
    if n==0:
        raise ValueError('Empty ROI '+str(code))
    idx=1+np.bincount(lab.ravel())[1:].argmax()
    return np.argwhere(lab==idx)


def estimate(net,vol,mask,V,d):
    # No rotation/translation from B or atlas. Use the independent full-mask centroid
    # solely for a memory-limited RAS crop, and undo that crop for all coordinates.
    centre=np.rint(ndi.center_of_mass(mask)).astype(int)
    first=np.clip(centre-d//2,0,np.array(vol.shape)-d)
    cut=tuple(slice(a,a+d) for a in first)
    x=vol[cut]
    lo,hi=np.percentile(x,[.5,99.5])
    assert hi>lo and x.shape==(d,d,d)
    z=np.ascontiguousarray(np.clip((x-lo)/(hi-lo),0,1),np.float32)
    def forward(data):
        return net.run(None,{'image':np.ascontiguousarray(data[None,...,None])})[0][0]
    u=forward(z)
    left=u.argmax(-1).astype('u1')
    v=forward(z[::-1])[::-1]
    right=np.array(SWAP,dtype='u1')[v.argmax(-1)]
    for j,k in enumerate(SWAP):
        u[...,j]+=v[...,k]
    del v
    assert np.isfinite(u).all()
    consensus=u.argmax(-1).astype('u1')
    del u
    labels=np.zeros_like(consensus)
    records=[]
    for name,label in ROIS.items():
        ix=LABELS.index(label)
        coords=component(consensus,ix)
        coord0=component(left,ix)
        coord1=component(right,ix)
        edge=int(min(coords.min(),d-1-coords.max()))
        inside=mask[tuple((coords+first).T)]
        labels[tuple(coords.T)]=label
        xyz=points(V,coords.mean(axis=0)+first)
        a=points(V,coord0.mean(axis=0)+first)
        b=points(V,coord1.mean(axis=0)+first)
        records.append(dict(name=name,label=label,xyz=xyz,raw_xyz=a,flip_xyz=b,
                           flip_delta_mm=float(np.linalg.norm(a-b)),voxels=len(coords),
                           edge=edge,inside_brain=float(np.mean(inside))))
    assert all(records[j]['xyz'][0]<records[j+1]['xyz'][0] for j in range(0,len(records),2))
    return dict(start=first,size=d,affine=V,points=records),labels


def main(threads):
    net,version=session(threads)
    DIR.mkdir(exist_ok=True,parents=True)
    rows=[r for r in load(LOCK)['participants'] if r['cohort']=='NFBS']
    assert len(rows)==125
    save(CONFIG,dict(exploratory=True,subjects=len(rows),planner_locked=sha(HERE/'primary_seal.json'),
         design=sha(LOCK),source=sha(__file__),url=URL,sha256=SHA,onnxruntime=version,
         targets=ROIS,posteriors=LABELS,posteriors_mirrored=SWAP,
         objective='Check whether whole-mask centroid dispersion extends to four bilateral deep structures. No fitting, participant removal or new confirmatory hypothesis tests.',
         procedure='Blind to placements. Canonical 1 mm RAS. 128^3 crop at manually corrected brain mask centroid (reverted after inference). Recompute with 160^3 if an ROI touches the crop. Percentiles 0.5 and 99.5. Average softmax with sagittal mirror, hard argmax, largest component per target. Check centroids of both mirror passes separately.'),True)
    st=time.time()
    sig={}
    for j,r in enumerate(rows,1):
        key=r['sha'][:20]
        file=DIR/(key+'.json')
        lab=DIR/(key+'.npz')
        if not file.exists():
            assert sha(ROOT/r['source'])==r['sha']
            raw=nib.as_closest_canonical(nib.load(ROOT/r['source']))
            m=nib.as_closest_canonical(nib.load(support_file(r)))
            assert nib.aff2axcodes(raw.affine)==('R','A','S')
            np.testing.assert_allclose(raw.affine,m.affine,atol=1e-4)
            np.testing.assert_allclose(raw.header.get_zooms(),1.,atol=2.e-4)
            vol=raw.get_fdata(dtype=np.float32)
            mask=np.asanyarray(m.dataobj)>0
            val,labels=estimate(net,vol,mask,raw.affine,128)
            if min(v['edge'] for v in val['points'])==0:
                val,labels=estimate(net,vol,mask,raw.affine,160)
            np.savez_compressed(lab,segmentation=labels)
            save(file,dict(protocol=sha(CONFIG),image=r['sha'],mask_hash=sha(lab),**val),True)
        v=load(file)
        assert v['protocol']==sha(CONFIG) and v['image']==r['sha'] and v['mask_hash']==sha(lab)
        sig[key]=sha(file)
        if j==1 or j%10==0 or j==len(rows):
            print('Segmented',j,'/',len(rows),round(time.time()-st,1),'s',flush=True)
    save(HERE/'regions_seal.json',dict(config=sha(CONFIG),records=sig),True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--threads',type=int,default=8)
    main(ap.parse_args().threads)
