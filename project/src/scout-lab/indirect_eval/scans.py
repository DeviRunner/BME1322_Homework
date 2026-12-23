"""Post-seal virtual acquisitions. No callback to the registration or planning code.

Create all 360 full NIfTI stacks plus the observed and reference images for the report.
The second image is an explicitly labelled post-score counterfactual, never an input.
"""
from . import *
from .diagnostic import read_csv
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor
from geometry import Stack,array
from simulate import Scanner,save_nifti
from scan_agent.scanner import gray
from PIL import Image
import numpy as np
import nibabel as nib
from functools import lru_cache
import argparse

VIEWS=OUT/"views"
VOLUMES=OUT/"nifti"


@lru_cache(None)
def data():
    return load(OUT/"reference.json")["observations"],load(PLANS)


def one_person(row):
    assert sha(ROOT/row["source"])==row["sha"]
    raw=nib.load(ROOT/row["source"])
    v=np.asanyarray(raw.dataobj,dtype=np.float32)
    references,plans=data()
    results=[]
    for t in TRIALS:
        ident=packet_name(row,t)
        r=references[ident]
        M=array(r["motion"])
        exam=Scanner(v,M@raw.affine)
        predictions=load(WORK/"predictions/B"/(ident+".json"))
        with np.load(PACKETS/(ident+".npz"),allow_pickle=False) as file:
            sc=gray(file["images"],1.1,.032)
            Image.fromarray(np.hstack(sc)).save(VIEWS/(ident+"-scouts.png"),compress_level=3)
        for name in TARGETS:
            item=predictions["targets"][name]
            axes=array(item["axes"])
            prescribed=Stack(array(item["estimate"]),*axes,array(item["fov"]),item["count"],item["thickness"],
                             item["preview"],"midline",plans[name]["plan"]["target"])
            pitch=max(.42,float(max(prescribed.fov))/320.)
            truth=array(r["manual_native"][name])@M[:3,:3].T+M[:3,3]
            label=ident+"-"+name
            path=VOLUMES/(label+".nii.gz")
            shape,grid=prescribed.pixel_grid(pitch)
            if not path.exists():
                volume,matrix=exam.scan(prescribed,pitch)
                assert shape==volume.shape
                np.testing.assert_allclose(matrix,grid)
                save_nifti(path,volume,matrix)
            nii=nib.load(path)
            np.testing.assert_allclose(grid,nii.affine,atol=1.e-5)
            assert nii.shape==shape
            volume=np.asanyarray(nii.dataobj)
            assert np.isfinite(volume).all()
            mid=prescribed.preview-1
            ref,aff=exam.scan(replace(prescribed,center=truth,count=1,preview=1),pitch)
            np.testing.assert_allclose((aff@np.r_[(np.array(ref.shape)-1)/2,1])[:3],truth,atol=1.e-6)
            signal=float(np.percentile(volume[::2,::2,::2],99.8))
            ref_max=float(np.percentile(ref,99.8))
            # Same contrast as the Agent display. The reference view has a
            # separate display scale when signals differ between distant locations.
            for suffix,x,mx in [("actual",volume[:,:,mid].T,signal),("reference",ref[:,:,0].T,ref_max)]:
                im=gray(x,1.02*mx,.018*mx,.92)
                Image.fromarray(im).save(VIEWS/(label+"-"+suffix+".png"),compress_level=3)
            delta=truth-prescribed.center
            uvn=axes@delta
            xi=np.linalg.solve(nii.affine,np.r_[truth,1])[:3]
            np.testing.assert_allclose((xi[:2]+.5)/np.array(shape[:2]),.5+uvn[:2]*[1,-1]/prescribed.fov,atol=1.e-5)
            np.testing.assert_allclose(xi[2]-mid,uvn[2],atol=1.e-5)
            results.append(dict(id=row["id"],cohort=row["cohort"],trial=t,target=name,packet=ident,uid=label,
                tre=float(np.linalg.norm(delta)),du=float(uvn[0]),dv=float(uvn[1]),dn=float(uvn[2]),
                fov=prescribed.fov,status=item["evidence"]["status"],shift=item["evidence"]["shiftMM"],
                review=predictions["review"],signal=signal>0,reference_signal=ref_max>0,
                shape=shape,sha=sha(path)))
    return results


def run(workers):
    check_seal()
    verify_files(load(OUT/"scored.json")["files"])
    VIEWS.mkdir(exist_ok=True);VOLUMES.mkdir(exist_ok=True)
    results=[]
    with ProcessPoolExecutor(workers) as pool:
        for i,rows in enumerate(pool.map(one_person,load(ROSTER)),1):
            results.extend(rows)
            if i%10==0:print(i,"participants,",len(results),"stacks reconstructed and affine verified",flush=True)
    check={(r["packet"],r["target"]):r for r in read_csv("trials.csv") if r["method"]=="agent"}
    assert len(results)==len(check)==360
    for r in results:
        original=check[r["packet"],r["target"]]
        assert abs(r["tre"]-float(original["tre"]))<1.e-6
        assert abs(abs(r["dn"])-float(original["offset"]))<1.e-6
    save(OUT/"gallery.json",results,True)
    print("Zero signal stacks",sum(not r["signal"] for r in results),
          "zero signal post-score reference views",sum(not r["reference_signal"] for r in results))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=4)
    run(parser.parse_args().workers)
