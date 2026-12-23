"""Single public real-world GRE scout. No full-volume data enter this program.

The public DICOM planes are mutually orthogonal and axis aligned but their
intersection is not DICOM RAS zero. Shift the coordinate origin to that
intersection, with no image-based centering. Preserve the measured slab width.
"""
from pathlib import Path
import numpy as np,SimpleITK as sitk
from scipy import ndimage as ndi
from . import HERE,OUT,ART
from .collect import read,sha,dump
from .real_fetch import FILES,FOLDER,STAGE,COMMIT
from .infer import verified
from .single import single_source
from . import engine
from geometry import points,write_json,require_rigid,homogeneous,Stack,ROOT,array
from simulate import SCOUT_FRAMES,NAMES
from infer import solve as baseline
from estimator import validate

OBS=HERE/"example"/"prisma3T"
SEAL=STAGE/"committed.json"
RAS=np.diag([-1.,-1.,1.])
def frame(f):
    h=sitk.ReadImage(str(f))
    assert h.GetSize()[2]==1 and h.GetDimension()==3
    d=RAS@array(h.GetDirection()).reshape(3,3)
    np.testing.assert_allclose(d.T@d,np.eye(3),atol=1e-6)
    return h,d,RAS@h.GetOrigin(),array(h.GetSpacing())[:2]
def read_images():
    rows={}
    for s in FILES:
        f=FOLDER/Path(s).name
        h,d,o,pix=frame(f)
        key=2-int(np.abs(d[:,2]).argmax())
        # No resampling from a 3D T1 into these planes, including at boundaries.
        np.testing.assert_allclose(abs(d[:,2]),abs(SCOUT_FRAMES[key,:,2]),atol=1e-5)
        val=lambda tag:h.GetMetaData(tag).strip()
        assert key not in rows and val("0018|0020")=="GR" and val("0018|0023")=="2D"
        slab=float(val("0018|0050"))
        meta=dict(name=NAMES[key],sha256=sha(f),size_xy=h.GetSize()[:2],pixel_mm=pix,
           thickness_mm=slab,field_T=float(val("0018|0087")),TR_ms=float(val("0018|0080")),
           TE_ms=float(val("0018|0081")),flip_deg=float(val("0018|1314")),
           origin_RAS=o,column_row_normal=d)
        rows[key]=(meta,sitk.GetArrayFromImage(h)[0].astype("float32"))
    assert len(rows)==3
    meta=[rows[i][0] for i in range(3)]
    N=array([m["column_row_normal"][:,2] for m in meta])
    b=array([n@m["origin_RAS"] for n,m in zip(N,meta)])
    center=np.linalg.solve(N,b)
    images=[];mats=[];checks=[]
    pitch=1.5
    cols,rr=np.meshgrid(np.arange(161),np.arange(161))
    grid=np.stack([cols,rr,cols*0],axis=-1)
    for i,m in enumerate(meta):
        axes=SCOUT_FRAMES[i]
        F=homogeneous(axes@np.diag([pitch,pitch,m["thickness_mm"]]),axes@[-120.,-120.,0.])
        xyz=points(F,grid.reshape(-1,3))+center
        physical=(xyz-m["origin_RAS"])@m["column_row_normal"]
        assert abs(physical[:,2]).max()<1e-5
        xy=physical[:,:2]/m["pixel_mm"]
        assert xy.min()>=0 and (xy<array(m["size_xy"])-1.).all()
        sig=.5*np.sqrt(np.maximum((pitch/m["pixel_mm"])**2-1.,0.))
        im=ndi.gaussian_filter(rows[i][1],sig[::-1])
        out=ndi.map_coordinates(im,xy[:,::-1].T,order=1,prefilter=False).reshape(161,161)
        images.append(out);mats.append(F)
        checks.append(dict(source_center_xy=xy[80*161+80],range_xy=[xy.min(0),xy.max(0)],
             max_offplane_mm=np.max(abs(physical[:,2])),prefilter_sigma_px=sig))
    imgs,geom=validate(np.stack(images),np.stack(mats))
    return imgs,geom,dict(source="https://github.com/dfsp-spirit/sub-01",commit=COMMIT,
             license="CC0",input="3 real 2D GR scans, no synthetic motion, no intensity tuning",
             DICOM_RAS_from_local_RAS=homogeneous(translation=center),series=meta,regrid=checks)
def predict():
    chosen=verified()
    assert chosen=="R"
    images,geom,info=read_images()
    OBS.mkdir(exist_ok=True,parents=True)
    packet=OBS/"scout.npz"
    if not packet.exists():np.savez_compressed(packet,images=images,pixel_to_scanner=geom)
    old=engine.old.load_scout(packet)
    for a,b in zip(old,(images,geom)):np.testing.assert_array_equal(a,b)
    if SEAL.exists():
        assert check()
        print("Real scout already committed");return
    write_json(OBS/"geometry.json",info)
    original=engine.shared
    plans={}
    for m in ("A","C","C2-T","C2","R12"):
        try:
            if m in ("A","C"):r=baseline(packet,"mni" if m=="A" else "calibrated")
            elif m=="R12":
                # Matched single-source control, used for this supplementary case only.
                engine.common_level.cache_clear()
                engine.shared=single_source
                try:r=engine.solve(packet,"R")
                finally:
                    engine.common_level.cache_clear()
                    engine.shared=original
                r["diagnostics"]["model"]="R12-exploratory"
            else:r=engine.solve(packet,"T" if m=="C2-T" else chosen)
            L=require_rigid(r["scanner_from_atlas"])
            D=info["DICOM_RAS_from_local_RAS"]@L
            r["DICOM_RAS_from_atlas"]=D
            r["simulated_plan_local_RAS"]=Stack.from_plan(read(ROOT/"plans/whole-acpc.json")).transform(L).export()
        except ValueError as ex:r={"error":str(ex)}
        plans[m]=r
        print(m,"coordinate output" if "error" not in r else r["error"],flush=True)
    write_json(OBS/"predictions.json",plans)
    locked=dict(code=sha(__file__),study=sha(HERE/"frozen.json"),data={f:sha(OBS/f) for f in ("scout.npz","geometry.json","predictions.json")})
    dump(SEAL,locked)
    assert check()
def check():
    lock=read(SEAL)
    return (lock["code"]==sha(__file__) and lock["study"]==sha(HERE/"frozen.json")
        and all(sha(OBS/f)==v for f,v in lock["data"].items()))
if __name__=="__main__":predict()
