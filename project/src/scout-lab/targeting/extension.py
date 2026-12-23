"""Fixed out-of-example test of bilateral hippocampal targeting. Does not read any T2 or label.
The two original article cases are included only for technical checks and never in the 18.
"""
from pathlib import Path
import numpy as np
from . import HERE,agent
from .scanner import observe
from .extension_fetch import VALIDATION,ORDERED,EXAMPLES,files
from .experiment import freeze,OUT,RUN
from simulate import Scanner,perturbation,seed_for
from geometry import ROOT,write_json,read_json
from fetch_data import digest
from infer import solve

STORE=HERE/"work"/"validation_v1"
MODELS={"C":"calibrated","A":"mni"}
PROTOCOL=dict(id="v1",cases=list(VALIDATION),controls=list(EXAMPLES),primary="C",
  task="Bilateral hippocampus, identical frozen plan as the Chu title. No per-person tuning.",
  input="7T non-ND T1w 070iso, first run for 07. Fixed trial 1 per participant. Also run A.",
  comparison="base = 3 scouts, strict = same 3 checked locally, local = 3 + 9. Fixed FOV and count.",
  reference="Post-lock non-ND 04x04x10 T2w rigidly related to T1 using the existing MI registration, "
            "labels in physical T2 space, exclude ERC code 5. Repeat using raw header and inverse (T1 to T2) estimate.",
  primary_outcome="Signed local-minus-base change in mean left/right centroid error per participant (mm). "
                  "Report median change, bootstrap CI by participant, exact 2-sided sign test. Count failures separately.",
  secondary="Absolute center errors, A and C, strict update rate, fixed stack and 9-mm slab coverage. "
            "Include a rerank-only control using the identical region score on the rigid template. "
            "Report both helpful and harmful outcomes and quality flags without case selection.",
  external_validity="New participants in the same acquisition cohort, not an independent site.")
def lock():
    assert (RUN/"freeze.json").exists()
    ref={"frozen_primary":freeze(),"files":{n:digest(HERE/n) for n in ("extension.py","extension_fetch.py","coalign.py","compact.py","score_roi.py","extension_score.py")},
         "sampling":PROTOCOL}
    path=STORE/"design.json"
    if not path.exists():write_json(path,ref)
    if read_json(path)!=ref:raise ValueError("Evaluation version has changed. Create a new cohort version.")
    return digest(path)

def predict(sub,model,machine,first,plan,signature):
    folder=STORE/sub
    path=folder/(model+".json")
    if path.exists():
        p=read_json(path)
        assert p["design"]==signature and p["source_sha"]==digest(files(sub,"predict")[0])
        return
    rec={"design":signature,"subject":sub,"model":model,"source_sha":digest(files(sub,"predict")[0]),
         "scout_sha":digest(folder/"scout.npz")}
    try:
        reg=solve(folder/"scout.npz",MODELS[model])
        for field in ("scanner_from_atlas","atlas_from_scanner"):reg[field]=np.round(reg[field],9)
        req=agent.ask(reg["scanner_from_atlas"],plan)
        obs=observe(machine,req,seed_for(sub,1,5075))
        pred=agent.prediction(reg,plan,first,obs)
        rec.update(pred,request=req.export())
        np.savez_compressed(folder/(model+"_observed.npz"),signal=obs.signal)
        if model=="C" and sub in EXAMPLES:
            before=read_json(RUN/sub/"hippocampus/prediction.json")
            for k in ("base","local","strict"):
                np.testing.assert_allclose(pred[k]["plan"]["centerRAS"],before[k]["plan"]["centerRAS"],atol=1e-6)
                assert pred[k]["plan"]["preview"]==before[k]["plan"]["preview"]
    except ValueError as e:rec.update(error=str(e))
    write_json(path,rec)
    print(sub,model,rec.get("error","done"),flush=True)

def commit():
    signature=lock()
    paths={}
    sources=read_json(HERE/"extension_predict_sources.json")
    for sub in ORDERED:
        for model in MODELS:
            path=STORE/sub/(model+".json")
            obj=read_json(path)
            assert obj["design"]==signature and obj["source_sha"]==sources[files(sub,"predict")[0].name]
            assert obj["scout_sha"]==digest(STORE/sub/"scout.npz")
            paths[path.relative_to(STORE).as_posix()]=digest(path)
    marker=STORE/"manifest.json"
    if not marker.exists():write_json(marker,paths)
    assert paths==read_json(marker)
    return paths

def run():
    signature=lock()
    plan=read_json(OUT/"template_plans.json")["hippocampus"]
    print("Locked",signature,flush=True)
    pending=[]
    for sub in ORDERED:
        source=files(sub,"predict")[0]
        if not source.is_file():
            pending.append(sub)
            continue
        folder=STORE/sub
        if all((folder/(m+".json")).exists() for m in MODELS):continue
        folder.mkdir(exist_ok=True,parents=True)
        machine=Scanner.from_file(source,perturbation(sub,1))
        packet=machine.scout(seed_for(sub,1))
        first=folder/"scout.npz"
        if not first.exists():np.savez_compressed(first,**packet)
        with np.load(first,allow_pickle=False) as scout:
            assert set(scout.files)==set(packet)=={"pixel_to_scanner","images"}
            for name in packet:np.testing.assert_array_equal(scout[name],packet[name])
            for m in MODELS:predict(sub,m,machine,scout,plan,signature)
        del machine
    if pending:print("Waiting for",len(pending),"T1 images; rerun after download to finish. Reference scoring disabled.")
    else:print("Committed",len(commit()),"predictions.")
if __name__=="__main__":run()
