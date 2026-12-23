"""Build the file:// viewer. No web server or calls to a remote service.

Registration results and scout previews are small and loaded at startup.
The renderer loads just one verified compressed source volume on demand.
"""
import argparse
import base64
import json
from pathlib import Path
import numpy as np
import nibabel as nib
from geometry import ROOT, read_json, relative_rotation, array, points
from simulate import native_file, SCOUT_FRAMES
from fetch_data import file_ok, manifest
from run_experiment import CONFIG, protocol_signature

BASE=ROOT/"results"/"held_out"
ASSETS=ROOT/"assets"


def encode(data):
    return base64.b64encode(data).decode("ascii")


def write_index(target,record):
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text('globalThis.LAB='+json.dumps(record,ensure_ascii=False,allow_nan=False,
                                      separators=(",",":"))+";\n",encoding="utf-8")


def viewer_index(base=BASE,output=ASSETS,subjects=None):
    scores=read_json(base/"evaluation/summary.json")
    detail=read_json(base/"evaluation/detail.json")
    if scores["missing"] or scores["tested"]!=CONFIG["held_out"] or scores["protocol"]!=CONFIG:
        raise ValueError("Regenerate a complete evaluation before publishing")
    if read_json(base/"protocol-lock.json")!=protocol_signature():
        raise ValueError("Different protocol version")
    subjects=list(dict.fromkeys(subjects or scores["tested"]))
    if not subjects or not set(subjects)<=set(scores["tested"]):
        raise ValueError("Unknown subjects")
    out=output/"volumes"
    out.mkdir(parents=True,exist_ok=True)
    index={"scores":scores,"subjects":subjects,"cases":{},"plans":{}}
    sensitivity=base.parent/"translation_only"
    report=sensitivity/"evaluation/summary.json"
    if report.exists():
        index["translation"]=read_json(report)
    meta={r["name"]:r for r in manifest()}
    for key in (CONFIG["primary_plan"],*CONFIG["secondary_plans"]):
        plan=read_json(ROOT/"plans"/(key+".json"))
        index["plans"][plan["basis"]]=plan
    for subject in subjects:
        src=native_file(subject)
        if not file_ok(src,meta[src.name]["size"],meta[src.name]["md5"]):
            raise ValueError("Wrong input data "+str(src))
        img=nib.load(src)
        if (img.get_data_dtype()!=np.dtype("<i2") or img.dataobj.slope!=1
                or img.dataobj.inter!=0 or img.dataobj.offset!=352):
            raise ValueError("Unsupported NIfTI format")
        # This display window is shared by all resliced images of a participant.
        # It never enters either registration path.
        window=round(float(np.percentile(np.asarray(img.dataobj)[::3,::3,::3],99.1)))
        item={"shape":img.shape,"window":window,"poses":[],"md5":meta[src.name]["md5"]}
        rows=sorted([row for row in detail if row["subject"]==subject],key=lambda r:r["trial"])
        if [r["trial"] for r in rows]!=[0,1,2]:
            raise ValueError("Incomplete poses")
        if "translation" in index:
            only=sensitivity/subject
            if read_json(only/"complete.json")["frozen"]!=protocol_signature():
                raise ValueError("Wrong protocol in translation-only experiment")
            move=array(read_json(only/"simulator/truth.json")["scanner_from_native"])
            np.testing.assert_allclose(move[:3,:3],np.eye(3))
            np.testing.assert_allclose(move[:3,3],array(rows[1]["scanner_from_native"])[:3,3])
            predictions={k:read_json(only/k/"registration.json") for k in ("A","B","C")}
            poses={k:v["scanner_from_atlas"] for k,v in predictions.items()}
            poses["manual"]=(move@array(rows[0]["scanner_from_atlas"]["manual"])).tolist()
            poses["identity"]=np.eye(4).tolist()
            rows.append({"subject":subject,"trial":"translation-only","scanner_from_native":move.tolist(),
                         "scanner_from_atlas":poses,
                         "landmarks":{k:points(move,v).tolist() for k,v in rows[0]["landmarks"].items()},
                         "quality":{k:v["diagnostics"] for k,v in predictions.items()}})
        for row in rows:
            t=row["trial"]
            folder=sensitivity/subject if t=="translation-only" else base/subject/f"pose-{t}"
            M=array(row["scanner_from_native"])
            with np.load(folder/"scouts/scout.npz",allow_pickle=False) as bundle:
                images=bundle["images"]
                mats=bundle["pixel_to_scanner"]
            assert images.shape==(3,161,161)
            np.testing.assert_allclose(mats[:,:3,:3],SCOUT_FRAMES@np.diag([1.5,1.5,5.]))
            np.testing.assert_allclose(mats@[80,80,0,1],np.tile([0,0,0,1],(3,1)))
            row["voxelFromScanner"]=np.linalg.inv(M@img.affine).tolist()
            row["motion"]=relative_rotation(M,np.eye(4))
            row["shift"]=float(np.linalg.norm(M[:3,3]))
            row["scouts"]=[encode(np.rint(np.clip(plane*230.,0,255)).astype("u1").tobytes())
                             for plane in images]
            item["poses"].append(row)
        index["cases"][subject]=item
        dest=out/(subject+".js")
        # No lossy conversion. The inner payload is byte-for-byte the original .nii.gz.
        head='globalThis.receiveVolume("'+subject+'","'+item["md5"]+'","'
        tail='");\n'
        length=len(head)+len(tail)+4*((src.stat().st_size+2)//3)
        if dest.is_file() and dest.stat().st_size==length:
            with dest.open("rb") as stream:
                if stream.read(len(head))==head.encode("ascii"):
                    print(subject,"cached",flush=True)
                    continue
        temp=dest.with_suffix(".tmp")
        temp.write_bytes(head.encode("ascii")+base64.b64encode(src.read_bytes())+tail.encode("ascii"))
        temp.replace(dest)
        print(subject,"ready",flush=True)
    write_index(output/"index.js",index)
    return index


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--subjects",nargs="+")
    p.add_argument("--output",type=Path,default=ASSETS)
    args=p.parse_args()
    viewer_index(output=args.output,subjects=args.subjects)

