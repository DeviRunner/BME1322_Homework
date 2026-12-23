"""Pack exactly three centered, scanner-aligned, single-plane NIfTI files for infer.py."""
from pathlib import Path
import argparse
import numpy as np
import nibabel as nib
from estimator import validate


def pack(files,out):
    if len(files)!=3:
        raise ValueError("Require axial, coronal, sagittal, in that order")
    images=[]
    mats=[]
    for file in files:
        img=nib.load(file)
        if (len(img.shape)!=3 or img.shape[2]!=1 or img.header.get_xyzt_units()[0]!="mm"
            or int(img.header["sform_code"])!=1):
            raise ValueError("Use a single-slice [column,row,1] image with scanner sform and mm units")
        if int(img.header["qform_code"]) and not np.allclose(img.get_sform(),img.get_qform(),atol=1.e-3):
            raise ValueError("Resolve conflicting qform/sform before use")
        images.append(np.asarray(img.dataobj,dtype=np.float32)[:,:,0].T)
        mats.append(img.get_sform())
    values,geometry=validate(np.stack(images),np.stack(mats))
    out=Path(out)
    if out.suffix!=".npz":raise ValueError("Use a .npz output file")
    out.parent.mkdir(exist_ok=True,parents=True)
    np.savez_compressed(out,images=values,pixel_to_scanner=geometry)
    print(out,values.shape)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("axial",type=Path)
    parser.add_argument("coronal",type=Path)
    parser.add_argument("sagittal",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    pack([args.axial,args.coronal,args.sagittal],args.output)

