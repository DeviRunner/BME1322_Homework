"""A single new research-only scan. No reference labels or article images in the loop."""
import io
import argparse
from pathlib import Path
import numpy as np
from geometry import ROOT,Stack,read_json,write_json
from simulate import Scanner,seed_for,perturbation,native_file,save_nifti
from infer import solve
from . import HERE,agent
from .scanner import observe
from .sources import SUBJECTS,scanner,scan_path
from .extension_fetch import VALIDATION,files
from .rank import rerank

# New sources are offered only for the evaluation partition. No participant
# metadata, names or full scans are sent to the registration routine.
G=ROOT/"generalize"
C2_READY=all((G/p).is_file() for p in ("frozen.json","models/selection.json","models/training.json","models/balanced.nii.gz"))
EXTRA={}
REAL_SAMPLE=G/"example/prisma3T"
if C2_READY and all((REAL_SAMPLE/name).is_file() for name in ("scout.npz","geometry.json")) and (G/"results/real_scout.json").is_file():
    EXTRA["prisma-01"]=("Prisma3T",G/"data/prisma/sub-01_T1w.nii.gz")
if C2_READY and (G/"cohort.json").is_file():
    for r in read_json(G/"cohort.json")["records"]:
        if r["split"]=="test":EXTRA[r["id"]]=(r["site"],G/"data"/"T1"/(r["id"]+".nii.gz"))
if C2_READY and (ROOT/"external/frozen.json").is_file():
    for k in read_json(ROOT/"external/frozen.json")["external_ids"]:
        EXTRA[k]=("LHSCPD",ROOT/"external/data/images"/(k+".nii.gz"))
INITIAL=("calibrated","mni","c2") if C2_READY else ("calibrated","mni")
def default_model():
    stats=G/"results/summary.json"
    if C2_READY and stats.is_file():
        from fetch_data import digest
        s=read_json(stats)
        if s["preferred"]=="C2" and s["freeze"]==digest(G/"frozen.json"):return "c2"
    return "calibrated"

def input_volume(s):
    if s in EXTRA:return EXTRA[s][1]
    if s in SUBJECTS:return scan_path(s)
    if s in VALIDATION:return files(s,"predict")[0]
    return native_file(s)

KNOWN=SUBJECTS+VALIDATION+tuple(read_json(ROOT/"protocol.json")["held_out"])+tuple(EXTRA)
ALLOWED=tuple(s for s in KNOWN if input_volume(s).is_file())
def simulate(text,subject="chu-12",mode="title",choice="",follow=True,initial="calibrated",output=None,display=False):
    if subject not in ALLOWED:raise ValueError("不支持该被试。")
    if type(follow) is not bool:raise ValueError("无效的补扫参数。")
    if initial not in INITIAL:raise ValueError("不支持该模型。")
    intent=agent.prompt(text,mode,choice)
    if "plan" not in intent:raise ValueError(" ".join(intent["hints"]))
    p=intent["plan"]
    key=(p.get("target") or {}).get("key","whole")
    real=subject=="prisma-01"
    if real:
        # The localizer here is the recorded acquisition. Open the subject T1
        # only after registration to simulate the subsequent acquisition.
        from fetch_data import digest
        from estimator import load_scout
        meta=read_json(REAL_SAMPLE/"geometry.json")
        images,mats=load_scout(REAL_SAMPLE/"scout.npz")
        first=dict(images=images,pixel_to_scanner=mats)
    else:
        simulated=scanner(subject) if subject in SUBJECTS else Scanner.from_file(input_volume(subject),perturbation(subject,1))
        first=simulated.scout(seed_for(subject,1))
    with io.BytesIO() as raw:
        np.savez(raw,**first)
        raw.seek(0)
        if initial=="c2":
            from generalize.engine import solve as solve_c2
            from generalize.infer import verified
            reg=solve_c2(raw,verified())
        else:reg=solve(raw,model=initial)
    # Archive and live runs use the same 9-decimal RAS interface as geometry.write_json.
    # Unrounded matrices can change a voxel crossing at a mask edge and a near-tied layer.
    for k in ("atlas_from_scanner","scanner_from_atlas"):
        reg[k]=np.round(reg[k],9)
    if real:
        ref=read_json(G/"results/real_scout.json")
        if digest(input_volume(subject))!=ref["check"]["native_T1_sha256"]:
            raise ValueError("实机定位像与后续仿真 T1 版本不匹配。")
        local_from_dicom=np.linalg.inv(meta["DICOM_RAS_from_local_RAS"])
        simulated=Scanner.from_file(input_volume(subject),local_from_dicom)
        reg["DICOM_RAS_from_local_RAS"]=meta["DICOM_RAS_from_local_RAS"]
        reg["DICOM_RAS_from_atlas"]=np.linalg.inv(local_from_dicom)@reg["scanner_from_atlas"]
    data=None
    msg=""
    if follow:
        try:
            request=agent.ask(reg["scanner_from_atlas"],p)
            if request is not None:
                data=observe(simulated,request,seed_for(subject,1,5075))
        except ValueError as e:
            if str(e)=="diffuse_target":
                msg="目标跨度超出稀疏定位范围，保留三片结果。"
            elif str(e) in {"Outside the acquired subject","No contrast in follow-up images"}:
                msg="补扫图像不可用，保留原有结果并标记复核。"
            else:raise
    template=Stack.from_plan(p)
    pitch=.5 if max(template.fov)<=172 and template.count<=130 else 1.
    pred=agent.prediction(reg,p,first,data,pitch=pitch)
    if (p.get("target") or {}).get("hasMask"):
        pred["rerank"]={"plan":rerank(p,reg,pred["base"]["plan"]),"observations":3,
                        "flags":pred["base"]["flags"],"uses_volume":"base_T1.nii.gz"}
    pred.update(intent=intent,subject=subject,warning=msg,simulation_only=True)
    if data:pred["request"]=data.request.export()
    if output:
        output=Path(output)
        output.mkdir(exist_ok=True,parents=True)
        write_json(output/"result.json",pred)
        if "rerank" in pred:write_json(output/"rerank_plan.json",pred["rerank"]["plan"])
        np.savez_compressed(output/"scout.npz",**first)
        if data:np.savez_compressed(output/"local.npz",signal=data.signal)
    if display:
        from . import tiles
        label=(p.get("target") or {}).get("name") or "全脑"
        short={"calibrated":"C","mni":"A","c2":"C2"}[initial]
        info=dict(subject=subject,key="custom-"+short,dynamic=True,label=short+" · "+label,
            initial=short,realScout=real,
            prompt=intent["selection"]["prompt"],first=tiles.scout_tiles(first["images"]),
            quality=reg["diagnostics"],series={},strict=pred.get("strict",{}).get("evidence"),
            rerank=pred.get("rerank",{}).get("plan",{}).get("preview"),
            mid=bool(data and data.request.kind=="midline"),
            localizer=tiles.observation_tiles(data.signal) if data else [],warning=msg)
    for branch in ("base","strict","local"):
        if branch not in pred:continue
        result=pred[branch]
        plan=agent.stack_from_export(result["plan"])
        vol,mat=simulated.scan(plan,pitch)
        if output:
            save_nifti(output/(branch+"_T1.nii.gz"),vol,mat)
            write_json(output/(branch+"_plan.json"),result["plan"])
        if display:
            matches=result.get("evidence",{}).get("parts",[])
            info["series"][branch]={"plan":result["plan"],"parts":matches,
              "flags":result["flags"]+([msg] if msg else []),
              "T1":tiles.display_wave(plan,vol,mat,p,reg["scanner_from_atlas"],matches)}
    if display:return info
    return pred

def main():
    import time
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text",nargs="?",default="A paired dataset of multi-modal MRI at 3 Tesla and 7 Tesla with manual hippocampal subfield segmentations")
    parser.add_argument("--subject",choices=ALLOWED,default="chu-12")
    parser.add_argument("--mode",choices=("title","command"),default="title")
    parser.add_argument("--choice",default="")
    parser.add_argument("--three-only",action="store_true")
    parser.add_argument("--initial",choices=INITIAL,default="calibrated")
    parser.add_argument("--out",type=Path,default=HERE/"runs"/time.strftime("%Y%m%d_%H%M%S"))
    opt=parser.parse_args()
    if opt.out.exists() and any(opt.out.iterdir()):parser.error("Choose a new output directory")
    result=simulate(opt.text,opt.subject,opt.mode,opt.choice,not opt.three_only,opt.initial,opt.out)
    print("input",result["intent"]["selection"]["prompt"])
    if result["warning"]:print(result["warning"])
    for k in ("base","rerank","strict","local"):
        if k not in result:continue
        p=result[k]["plan"]
        print(k,"localizer images",result[k]["observations"],"center",np.round(p["centerRAS"],2),
              "preview",p["preview"],"/",p["count"],"QC",result[k]["flags"])
    print("Saved to",opt.out)
if __name__=="__main__":main()
