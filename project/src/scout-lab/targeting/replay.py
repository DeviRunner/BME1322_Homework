"""Retrospective replay of the already archived, three-image registrations.
Only the virtual scanner gets the moved full image. Scoring is a separate command.
"""
import argparse
from pathlib import Path
import numpy as np
from geometry import ROOT,read_json,write_json,require_rigid
from simulate import native_file, Scanner,seed_for
from fetch_data import digest
from . import midline
from .scanner import observe

HERE=Path(__file__).resolve().parent
STORE=HERE/"work"/"replay"
EXT=ROOT/"external"
SITES={"snsx":read_json(ROOT/"protocol.json")["held_out"],
       "lhsc":sorted(f.stem for f in (EXT/"results/predictions/external").glob("sub-*.json"))}
def inputs(s,trial=1):
    if s.startswith("sub-C"):
        folder=ROOT/"results/held_out"/s/f"pose-{trial}"
        info=read_json(folder/"simulator/truth.json")
        return (native_file(s),require_rigid(info["scanner_from_native"]),
            {key:read_json(folder/key/"registration.json") for key in ("A","C")},folder/"scouts/scout.npz")
    assert trial==1
    rec=read_json(EXT/f"results/predictions/external/{s}.json")
    return (EXT/"data/images"/(s+".nii.gz"),require_rigid(rec["geometry"]["scanner_from_native"]),
            {k:rec["models"][k] for k in ("A","C")},EXT/"work/external"/s/"scout.npz")

def freeze():
    files=["midline.py","scanner.py","observe.py","learn.py","development_cc.json",
           "model/patches.npz","model/train.json","replay.py"]
    info={p:digest(HERE/p) for p in files}
    file=HERE/"model/midline_freeze.json"
    if file.exists() and info!=read_json(file):
        raise RuntimeError("Frozen follow-up has changed. Use a new versioned work directory.")
    if not file.exists():write_json(file,info)
    return digest(file)

def replay(site,s,trial=1):
    lock=freeze()
    folder=STORE/site/s/f"pose-{trial}"
    path=folder/"result.json"
    if path.exists():
        assert read_json(path)["lock"]==lock
        return
    im,motion,registrations,_=inputs(s,trial)
    record=dict(id=s,site=site,trial=trial,lock=lock,models={})
    device=None
    for k,reg in registrations.items():
        if "error" in reg:
            record["models"][k]=dict(error=reg["error"])
            continue
        if device is None:device=Scanner.from_file(im,motion)
        pose=require_rigid(reg["scanner_from_atlas"])
        req=midline.request(pose)
        try:
            packet=observe(device,req,seed_for(s,trial,31477))
            findings=midline.detect(pose,packet)
        except ValueError as error:
            record["models"][k]=dict(error=str(error),before=pose)
            continue
        output=dict(before=pose,input_qc=reg["diagnostics"]["flags"],landmarks=findings,
                    request=req.export(),updates={})
        for basis in ("acpc","callosal"):
            mat,flags=midline.adjust(pose,findings,basis)
            output["updates"][basis]=dict(matrix=mat,flags=flags)
        record["models"][k]=output
        if trial==1 and k=="C":
            folder.mkdir(exist_ok=True,parents=True)
            np.savez_compressed(folder/"sagittal.npz",signal=packet.signal)
    write_json(path,record)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--repeat",action="store_true")
    args=p.parse_args()
    print("locked",freeze())
    for site,subjects in SITES.items():
        for i,s in enumerate(subjects,1):
            replay(site,s)
            if i%5==0: print(site,i,flush=True)
    if args.repeat:
        for i,s in enumerate(SITES["snsx"],1):
            for t in (0,2):replay("snsx",s,t)
            if i%5==0:print("repeated",i,flush=True)
