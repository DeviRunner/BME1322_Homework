"""Evaluation-only 3-D contours. Reference data are never imported by agent.py."""
from pathlib import Path
import io,zipfile
import numpy as np
import h5py,nibabel as nib
from geometry import points,read_json
from fetch_data import digest
from simulate import perturbation
from .sources import DATA,WORK,minc_frame
from .experiment import RUN,OUT
from . import coalign,HERE
CACHE=HERE/"work"/"references"
COBRA={
    "hippocampus":("hippocampus-subfields/labels",[101,102,104,105,106],[1,2,4,5,6]),
    "amygdala":("amygdala/labels",[26],[126]),
    "thalamus":("5-atlas-subcortical/labels_manual",[3],[6]),
    "pallidum":("5-atlas-subcortical/labels_manual",[2],[5]),
    "cerebellum":("cerebellum/labels",list(range(1,14)),list(range(101,114)))}
def zip_labels(folder,n):
    # Extract foreground only in original file axis order; MINC direction, origin and
    # dimension order can differ even for two labels of the same physical image.
    with zipfile.ZipFile(DATA/"cobra/labels.zip") as archive:
        assert archive.comment==b"5b8f86e14e917739c6eb6a7ac84274badbb55e1e"
        f=archive.read(f"atlases-master/{folder}/brain{n}_labels.mnc")
    idx=[];ids=[]
    with h5py.File(io.BytesIO(f)) as h:
        d=h["minc-2.0/image/0"];im=d["image"]
        A=minc_frame(h)
        real_range=[d["image-min"][()],d["image-max"][()]]
        assert np.allclose(im.attrs["valid_range"],real_range)
        assert real_range[0]==0 and im.dtype==np.dtype("uint8")
        for i in range(0,len(im),20):
            a=im[i:i+20]
            loc=np.nonzero(a)
            if not len(loc[0]):continue
            pts=np.column_stack(loc).astype('int16')
            pts[:,0]+=i
            idx.append(pts);ids.append(a[loc])
    return np.vstack(idx),np.concatenate(ids),A

def reference(sub,key):
    pred=RUN/sub/key/"prediction.json"
    if digest(pred)!=read_json(RUN/"manifest.json")[pred.relative_to(RUN).as_posix()]:
        raise ValueError("Cannot score uncommitted predictions")
    fname=CACHE/sub/(key+".npz")
    if not fname.exists():
        fname.parent.mkdir(parents=True,exist_ok=True)
        if sub.startswith("chu"):
            assert key=="hippocampus"
            g=[];labels=[];sides=[]
            h=nib.load(coalign.volume(sub))
            for i,letter in enumerate("LR"):
                m=nib.load(DATA/"chu"/f"sub-{sub[-2:]}-{letter}.nii.gz")
                np.testing.assert_allclose(h.affine,m.affine,atol=.001)
                assert h.shape==m.shape
                data=np.asanyarray(m.dataobj)
                ix=np.nonzero(data)
                tag=data[ix]
                assert set(np.unique(tag))<={1,2,3,4,5,6,7}
                g.append(np.column_stack(ix).astype('int16'))
                labels.append(tag);sides.append(np.full(len(tag),i,np.uint8))
            ijk,ids,side,A=np.vstack(g),np.concatenate(labels),np.concatenate(sides),h.affine
        else:
            folder,left,right=COBRA[key]
            ijk,ids,A=zip_labels(folder,sub[-1])
            take=np.isin(ids,left+right)
            ijk,ids=ijk[take],ids[take]
            side=np.isin(ids,right).astype("uint8")
        assert set(np.unique(side))=={0,1}
        pos=[points(A,ijk[side==j].mean(0)) for j in [0,1]]
        if pos[0][0]>=pos[1][0]:raise ValueError("Left/right disagreement in released labels")
        np.savez_compressed(fname,ijk=ijk,side=side,ids=ids,affine=A)
    with np.load(fname,allow_pickle=False) as h:
        return {k:h[k] for k in h.files}

def ref_geometry(sub,g,variant="primary"):
    if sub.startswith("chu"):
        # Subfield 5 is entorhinal cortex. Keep it in the original data, exclude
        # from the primary whole-hippocampus comparison and report a sensitivity.
        T=coalign.frame(sub)
        if variant=="header":T=perturbation(sub,1)
        if variant=="reverse":T=perturbation(sub,1)@np.linalg.inv(read_json(coalign.path_for(sub))["T2_from_T1"])
        incl=np.ones(len(g["ids"]),bool) if variant=="with_ERC" else g["ids"]!=5
    else:T=perturbation(sub,1);incl=np.ones(len(g["ids"]),bool)
    return T@g["affine"],incl
