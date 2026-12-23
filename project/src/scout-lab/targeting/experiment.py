"""Separate prediction-only run. All plan parameters are written before scoring."""
import json, argparse
import numpy as np
from pathlib import Path
from geometry import ROOT,array,write_json,read_json,Stack
from simulate import seed_for,save_nifti
from fetch_data import digest
from . import HERE,agent,regions
from .scanner import observe
from .sources import SUBJECTS,scanner,initialize,scout_file,WORK
from .agent import prompt,prediction,stack_from_export

RUN=HERE/"work"/"target_v1"
OUT=HERE/"results"
STUDIES=read_json(HERE/"studies.json")
NAMES=["hippocampus","cerebellum","thalamus","amygdala","pallidum"]
def templates():
    records={}
    jobs={}
    for study in STUDIES:
        record=prompt(study["title"])
        if study.get("clarified"):
            if "plan" in record:raise ValueError("Title-only test should abstain")
            reply=prompt(study["clarified"],"command")
            record["clarification"]=reply
        else:
            reply=record
        if study.get("target"):
            key=study["target"]
            assert reply["plan"]["target"]["key"]==key
            if key in jobs:assert reply["plan"]==jobs[key]
            jobs[key]=reply["plan"]
        records[study["id"]]=record
    for key,name in [("amygdala","双侧杏仁核"),("pallidum","双侧苍白球")]:
        job=prompt(name+"的形态如何？")
        assert job["plan"]["target"]["key"]==key
        jobs[key]=job["plan"]
        records[key]=job
    assert set(jobs)==set(NAMES)
    write_json(OUT/"intents.json",records)
    write_json(OUT/"template_plans.json",jobs)
    return jobs

def freeze():
    files=[HERE/x for x in ("regions.py","agent.py","intent.cjs","sources.py","observe.py","scanner.py",
         "studies.json","experiment.py","results/template_plans.json","results/intents.json")]
    files+=[ROOT/x for x in ("template_plan.cjs","geometry.py","simulate.py","infer.py","estimator.py",
                              "models/control_mean.nii.gz")]
    files+=[ROOT.parent/"atlas-agent"/(x+".js") for x in
            ("anatomy","volume","intent","planning-intent","planner","agent","atlas-data","brain-envelope")]
    d={p.relative_to(ROOT.parent).as_posix():digest(p) for p in files}
    path=RUN/"freeze.json"
    if path.exists() and read_json(path)!=d: raise ValueError("Use a new run directory for changed inputs")
    if not path.exists():write_json(path,d)
    return digest(path)

def run_job(machine,reg,first,sub,key,plan,lock):
    folder=RUN/sub/key
    path=folder/"prediction.json"
    if path.exists():
        assert read_json(path)["lock"]==lock
        return
    if "error" in reg:write_json(path,{"error":reg["error"],"lock":lock});return
    req=agent.ask(array(reg["scanner_from_atlas"]),plan)
    packet=observe(machine,req,seed_for(sub,1,5075))
    pred=prediction(reg,plan,first,packet)
    pred.update(lock=lock,task=key,id=sub,request=req.export(),initial_packet_sha=digest(scout_file(sub)))
    write_json(path,pred)
    # Only now may the virtual scanner see the completed prescription.
    np.savez_compressed(folder/"observed.npz",signal=packet.signal)
    for mode in ("base","local"):
        stack=stack_from_export(pred[mode]["plan"])
        vol,mat=machine.scan(stack,.5)
        save_nifti(folder/(mode+"_T1.nii.gz"),vol,mat)
        write_json(folder/(mode+"_plan.json"),pred[mode]["plan"])
    a=pred["local"]["evidence"]
    print(sub,key,"ncc",[(round(f.get("ncc_before",0),2),round(f.get("ncc_candidate",0),2),f['flags']) for f in a['parts']],flush=True)

def tasks(sub):
    return NAMES if sub.startswith("cobra") else ["hippocampus"]

def run():
    jobs=templates()
    lock=freeze()
    print("ROI predictions locked",lock,flush=True)
    for sub in SUBJECTS:
        if all((RUN/sub/key/"prediction.json").exists() for key in tasks(sub)):continue
        machine=scanner(sub)
        reg=initialize(sub,machine)
        with np.load(scout_file(sub),allow_pickle=False) as first:
            for key in tasks(sub):run_job(machine,reg,first,sub,key,jobs[key],lock)
        del machine
    manifest={str(p.relative_to(RUN).as_posix()):digest(p) for p in sorted(RUN.glob("*/*/prediction.json"))}
    assert len(manifest)==sum(len(tasks(s)) for s in SUBJECTS)
    write_json(RUN/"manifest.json",manifest)
    print("Saved",len(manifest),"predictions before reference scoring.")

if __name__=="__main__":run()
