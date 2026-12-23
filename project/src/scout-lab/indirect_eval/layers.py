"""Local-only viewer for the saved NIfTI volumes, separate from the demo and the portable summary."""
from . import *
from concurrent.futures import ProcessPoolExecutor
from scan_agent.scanner import gray
import nibabel as nib
import numpy as np
import json
from PIL import Image

SPRITES=OUT/"layers"


def render(row):
    name=row["uid"]
    file=OUT/"nifti"/(name+".nii.gz")
    assert sha(file)==row["sha"]
    nii=nib.load(file)
    assert list(nii.shape)==row["shape"] and nii.shape[2]==19
    vol=np.asanyarray(nii.dataobj)
    top=float(np.percentile(vol[::2,::2,::2],99.8))
    pixels=gray(vol,1.02*top,.018*top,.92)
    np.testing.assert_array_equal(pixels[:,:,9].T,np.asarray(Image.open(OUT/"views"/(name+"-actual.png"))))
    frames=np.ascontiguousarray(pixels.transpose(1,2,0).reshape(nii.shape[1],-1))
    strip=SPRITES/(name+".png")
    Image.fromarray(frames).save(strip,compress_level=2)
    np.testing.assert_array_equal(frames,np.asarray(Image.open(strip)))
    return name


if __name__=="__main__":
    check_seal()
    gallery=load(OUT/"gallery.json")
    SPRITES.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(5) as pool:
        assert len(set(pool.map(render,gallery)))==360
    html=(HERE/"layers-template.html").read_text(encoding="utf8")
    encoded=json.dumps(gallery,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("</","<\\/")
    (OUT/"layers.html").write_text(html.replace("__VOLUMES__",encoded),encoding="utf8",newline="\n")
    print("Verified",len(gallery)*19,"display frames in",len(gallery),"NIfTI volumes")
