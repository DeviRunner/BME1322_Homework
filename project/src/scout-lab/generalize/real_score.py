"""Secondary check of the real scout, only after the scout-only predictions are sealed."""
from dataclasses import replace
from pathlib import Path
import numpy as np,nibabel as nib
import SimpleITK as sitk
from geometry import points,compare,require_rigid,array,write_json,Stack
from simulate import Scanner
from . import OUT,ROOT
from .collect import read,sha
from .real_fetch import T1S,FILES,FOLDER,STAGE
from .real_predict import OBS,frame,check,SEAL
from .teacher import fit_frame
from .gallery import PLAN,LAYER,FOLDER as GAL
from targeting.graphics import gray,uri
VOL=FOLDER/Path(T1S[1]).name
DCM=FOLDER/Path(T1S[0]).name

def verify_frame(img,v):
    # Same DICOM Study + Frame of Reference, checked without publishing identifiers.
    planes=[frame(FOLDER/Path(k).name)[0] for k in FILES]
    h,d,o,p=frame(DCM)
    for tag in ("0020|0052","0020|000d"):
        assert all(t.HasMetaDataKey(tag) and t.GetMetaData(tag).strip() for t in planes+[h])
        assert len({t.GetMetaData(tag).strip() for t in planes+[h]})==1
    idx=np.indices(h.GetSize()[:2]).reshape(2,-1)
    ras=o[:,None]+d[:,:2]@(p[:,None]*idx)
    q=points(np.linalg.inv(img.affine),ras.T)
    ijk=np.rint(q).astype(int)
    delta=float(abs(ijk-q).max())
    assert delta<.01 and (ijk>=0).all() and (ijk<array(v.shape)).all()
    a=sitk.GetArrayFromImage(h)[0].T.ravel()
    b=v[tuple(ijk.T)]
    cc=np.corrcoef(a,b)[0,1]
    assert cc>.9999
    return dict(same_study=True,same_frame=True,max_voxel_delta=delta,single_T1_plane_correlation=cc,
                native_T1_sha256=sha(VOL),slice_sha256=sha(DCM),shape=v.shape)
def run():
    assert check()
    header=read(OBS/"geometry.json")
    predictions=read(OBS/"predictions.json")
    im=nib.load(VOL)
    assert im.header.get_xyzt_units()[0]=="mm"
    v=np.asanyarray(im.dataobj,dtype=np.float32)
    checks=verify_frame(im,v)
    # Independent 3D-to-3D MNI registration, no scout initialization or motion correction.
    M,info=fit_frame(v,im.affine,False)
    assert info["kind"]=="full3D_MI_mni"
    review=info["alt_deg"]>8 or info["alt_mm"]>8 or info["start_deg"]>10 or info["start_mm"]>10
    D=require_rigid(header["DICOM_RAS_from_local_RAS"])
    ref=np.linalg.inv(D)@M
    with np.load(OBS/"scout.npz",allow_pickle=False) as packet:
        images=packet["images"];mats=packet["pixel_to_scanner"]
    plans={}
    rows={}
    for key,q in predictions.items():
        if "error" in q:
            rows[key]={"error":q["error"]};continue
        move=require_rigid(q["scanner_from_atlas"])
        np.testing.assert_allclose(D@move,q["DICOM_RAS_from_atlas"],atol=1.e-6)
        s=PLAN.transform(move)
        row=compare(s,PLAN.transform(ref))
        row.update(flags=q["diagnostics"]["flags"],local_center=s.center,n=s.n,
                   joint=bool(row["angle_deg"]<=5 and row["normal_offset_mm"]<=3))
        rows[key]=row
        if key in ("C","C2"):plans[key]=s
    plans["Ref"]=PLAN.transform(ref)
    report=dict(model_predictions_sha256=sha(SEAL),reference="Same-session 3D T1, rigid MNI Mattes MI. Not human ground truth.",
                check=checks,reference_qc=info,reference_flag=bool(review),DICOM_RAS_from_local_RAS=D,
                DICOM_RAS_from_atlas_3D=M,results=rows)
    write_json(OUT/"real_scout.json",report)
    scanner=Scanner(v,np.linalg.inv(D)@im.affine)
    stacks={}
    views=[]
    for key,s in plans.items():
        vol,A=scanner.scan(s,pixel_mm=1.)
        stacks[key]=dict(n=s.n,u=s.u,v=s.v,center=s.center)
        views.append(vol[:,:,np.array(LAYER)-1].transpose(2,1,0))
        if key!="Ref":
            scanner.export_scan(STAGE/key,s,1.)
            write_json(OBS/(key+"_plan.json"),s.export())
    displays=gray(np.stack(views),percentiles=(.4,99.8))
    for i,key in enumerate(plans):stacks[key]["scans"]=[uri(x,quality=92) for x in displays[i]]
    gallery=dict(id="Prisma-01",site="Real",stacks=stacks,scouts=[uri(x,quality=93) for x in gray(images)],mats=mats)
    write_json(GAL/"real.json",gallery)
    print("Real DICOM check",checks["max_voxel_delta"],checks["single_T1_plane_correlation"],info)
    for key,r in rows.items():
        print(key,[(t,round(r[t],3)) for t in ("angle_deg","normal_offset_mm","center_mm") if t in r],r.get("flags",r.get("error")))
if __name__=="__main__":run()
