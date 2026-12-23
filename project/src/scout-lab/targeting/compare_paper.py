"""Compare already prescribed layers with corresponding published image windows.

We use nearest physical plane at the reference window center. Never search the
agent stack for the most visually similar slice. NCC is descriptive because
the virtual scan and the reference reuse the same MRI source.
"""
import numpy as np
import nibabel as nib
from scipy import ndimage as ndi
from geometry import points,array,angle,read_json,write_json
from simulate import perturbation,Scanner,save_nifti
from . import coalign
from .agent import stack_from_export
from .experiment import RUN,OUT
from .panels import RECT,ncc,patch
from .reference_roi import reference,ref_geometry
from .tullo import paper
from .score_midline import write_rows
from fetch_data import digest

MODES=("base","local")
def rescan(sub):
    # Acquire the frozen planes on the corresponding T2, with the released T2
    # frame related to T1 solely via post-prescription image registration.
    f=RUN/sub/"hippocampus"
    before=digest(f/"prediction.json")
    assert read_json(RUN/"manifest.json")[f"{sub}/hippocampus/prediction.json"]==before
    v=nib.load(coalign.volume(sub))
    machine=Scanner(np.asanyarray(v.dataobj),coalign.frame(sub)@v.affine)
    for mode in MODES:
        s=stack_from_export(read_json(f/(mode+"_plan.json")))
        out=f/(mode+"_T2.nii.gz")
        img,A=machine.scan(s,.4)
        save_nifti(out,img,A)
        write_json(f/(mode+"_T2_plan.json"),s.export(.4))
    assert digest(f/"prediction.json")==before

def normalized_correlation(a,b,valid):
    if valid.sum()<250 or np.std(b[valid])<1e-6:return None
    return ncc(a[valid],b[valid])

def qcpanel(sub,key,panel,grid,reference_image,ref_normal,raw_ncc,series,keep,posterior=False):
    path=RUN/sub/key
    table=[];arrays={"paper":reference_image}
    center=grid.mean(axis=(0,1))
    pred=read_json(path/"prediction.json")
    for mode in MODES:
        stack=stack_from_export(pred[mode]["plan"])
        source=nib.load(path/(mode+"_"+series+".nii.gz"))
        vox=points(np.linalg.inv(source.affine),grid)
        depth=(grid-stack.center)@stack.n
        pos=(center-stack.center)@stack.n
        spacing=stack.thickness+stack.gap
        offsets=(np.arange(stack.count)-(stack.count-1)*.5)*spacing
        nearest=int(np.argmin(abs(offsets-pos)))
        preview=stack.preview-1
        ok=(vox[:,:,0]>=0)&(vox[:,:,1]>=0)&(vox[:,:,0]<source.shape[0]-1)&(vox[:,:,1]<source.shape[1]-1)
        x=np.asanyarray(source.dataobj)
        row={"paper":"Chu 2025" if key=="hippocampus" else "Tullo 2018",
             "sub":sub,"panel":panel,"mode":mode,"source_ncc":raw_ncc,
             "angle_deg":angle(ref_normal,stack.n,True),"planned_count":stack.count,
             "in_plane_crop_pct":100*float(ok.mean()),
             "stack_support_pct":100*float((ok&(abs(depth)<=(offsets[-1]+stack.thickness/2))).mean()),
             "center_in_stack":bool(abs(pos)<=offsets[-1]+stack.thickness/2)}
        for level,idx in [("nearest",nearest),("preview",preview)]:
            # Orthogonal projection on one already saved layer. A matched display
            # window can flip axes and crop but cannot rotate or shift the plan.
            v=ndi.map_coordinates(x[:,:,idx],np.moveaxis(vox[:,:,:2],-1,0),order=1,prefilter=False)
            row.update({f"{level}_number":idx+1,
                        f"{level}_center_distance_mm":abs(offsets[idx]-pos),
                        f"{level}_rms_distance_mm":np.sqrt(np.mean((depth-offsets[idx])**2)),
                        f"{level}_same_slab_pct":100*float((ok&(abs(depth-offsets[idx])<=stack.thickness/2)).mean()),
                        f"{level}_ncc":normalized_correlation(reference_image,v,ok&keep)})
            arrays[mode+"_"+level]=v
        table.append(row)
    folder=OUT/"windows"
    folder.mkdir(exist_ok=True,parents=True)
    np.savez_compressed(folder/(sub+"_"+panel+".npz"),**arrays)
    return table

def chu():
    sub="chu-12"
    rec=read_json(OUT/"panel_correspondences.json")[sub]
    frame=coalign.frame(sub)@nib.load(coalign.volume(sub)).affine
    rows=[]
    for key in RECT[sub]:
        r=rec[key]
        assert r["ncc"]>.96 and r["ncc"]-r["other_person_ncc"]>.10
        ref=patch(sub,key)
        h,w=ref.shape
        y,x=np.mgrid[:h,:w]
        ratio=r["pixel_ratio"]
        xyz=np.stack([(x-(w-1)/2)*(-1 if r["flipped"] else 1)/ratio,
                     -(y-(h-1)/2)/ratio,np.zeros_like(x)],axis=-1)+r["source_voxel"]
        valid=((x>=66)|(y>=66))&(x>7)&(y>7)&(x<w-8)&(y<h-8)
        rows.extend(qcpanel(sub,"hippocampus",key,points(frame,xyz),ref,frame[:3,2],r["ncc"],"T2",valid))
    return rows

def tullo():
    rows=read_json(OUT/"tullo_correspondences.json")
    # Require consistent agreement across the three paper views.
    candidates=sorted((min(v["ncc"] for v in a.values()),sub) for sub,a in rows.items())
    score,sub=candidates[-1]
    assert score>.95 and candidates[-2][0]<.85
    raw,mask=paper("axial")
    r=rows[sub]["axial"]
    # Central thalamic window centered in the lower half of the published T1 axial.
    # Fixed published panel coordinates, before consulting any planned image.
    y,x=np.mgrid[189:291,127:275]
    origin=array(r["center_refined"])
    u,v=r["pixels_per_mm"]
    grid=origin+np.stack([(x-raw.shape[1]/2)*r["sign"]/u,-(y-raw.shape[0]/2)/v,np.zeros_like(x)],axis=-1)
    M=perturbation(sub,1)
    return qcpanel(sub,"thalamus","3ax",points(M,grid),raw[y,x],M[:3,2],r["ncc"],"T1",np.ones_like(x,dtype=bool))

def run():
    for sub in ["chu-12","chu-10"]:rescan(sub)
    table=chu()+tullo()
    write_rows(OUT/"article_windows.csv",table)
    write_json(OUT/"article_windows.json",table)
    for r in table:
        if r["mode"]=="local":
            print(r["sub"],r["panel"],"angle",round(r["angle_deg"],2),
                  "near",r["nearest_number"],round(r["nearest_ncc"],3),
                  "preview",r["preview_number"],round(r["preview_ncc"],3),
                  "d",round(r["preview_center_distance_mm"],2),
                  "inside",round(r["stack_support_pct"],1))

if __name__=="__main__":run()
