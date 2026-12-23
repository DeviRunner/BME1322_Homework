"""Freeze C2, generate test predictions without labels, and seal the full set."""
import argparse
from . import ROOT,ART,HERE,WORK
from .collect import read,sha,dump
from .cohort import participants,scout
from .predict import predict,fingerprint

TEST=WORK/"test"
LOCK=HERE/"frozen.json"
DONE=TEST/"committed.json"
EXT=ROOT/"external"
TGT=ROOT/"targeting"

def previous():
    f=read(EXT/"frozen.json")
    chk=dict(f['source'])
    chk.update({"models/control_mean.nii.gz":f["model"],"data/atlas/T1w.nii.gz":f["atlas"],
                "data/atlas/afids.fcsv":f["reference_anchors"]})
    extra=read(TGT/"work/target_v1/freeze.json")
    for k,h in chk.items():
        if sha(ROOT/k)!=h:raise RuntimeError("Old benchmark has changed: "+k)
    for k,h in extra.items():
        if sha(ROOT.parent/k)!=h:raise RuntimeError("Old planner has changed: "+k)
    return f
def design():
    f=previous()
    pick=read(ART/"selection.json")
    fit=read(ART/"training.json")
    assert pick["protocol"]==sha(HERE/"protocol.json") and pick["solver"]==fingerprint()
    assert fit['cohort']==sha(HERE/"cohort.json") and f["model"]==fit["original"]
    assert all(sha(HERE/k)==v for k,v in fit['code'].items())
    assert all(sha(ART/(k+".nii.gz"))==v for k,v in fit["artifacts"].items())
    assert pick['validation']==sha(WORK/'validation/committed.json')
    assert all(sha(WORK/k)==h for k,h in read(WORK/'validation/committed.json').items())
    fs=[HERE/(s+".py") for s in ("__init__","cohort","fit","develop","engine","predict","collect","sampling","teacher","study","evaluation")]
    fs+=[HERE/(s+".json") for s in ("cohort","protocol","selection_ixi","selection_ucla")]
    fs+=[ART/"training.json",ART/"selection.json"]+list(ART.glob("*.nii.gz"))
    fs+=[ROOT/s for s in ("fetch_data.py","data/atlas/brain.nii.gz","external/frozen.json",
         "targeting/work/target_v1/freeze.json","targeting/work/validation_v1/design.json","targeting/extension_score.py",
         "targeting/compact.py","targeting/score_roi.py","targeting/reference_roi.py","targeting/extension_score_sources.json")]
    sources={s.relative_to(ROOT).as_posix():sha(s) for s in sorted(fs)}
    return dict(version="C2.1",selected=pick["selected"],sources=sources,original=f['model'],
                cohorts={"LHSCPD":40,"SNSX":20,"IXI_UCLA":26,"Chu":18,"CoBrA_exploratory":5},
                endpoints="Generalize/protocol.json. CoBrA secondary exploratory, five subjects, no effect on selection or default.")
def freeze():
    lock=design()
    if not LOCK.exists():
        assert not DONE.exists() and not list((WORK/"alignment/test").glob("*.json"))
        dump(LOCK,lock)
    if read(LOCK)!=lock:raise RuntimeError("Frozen model, code or inputs mismatch")
    return lock
def packets():
    # Keep the primary unit as a participant. Only IXI/UCLA receive two extra poses.
    for k in read(EXT/"frozen.json")["external_ids"]:
        yield "LHSCPD",k,1,EXT/"work/external"/k/"scout.npz"
    for k in read(ROOT/"protocol.json")["held_out"]:
        yield "SNSX",k,1,ROOT/"results/held_out"/k/"pose-1/scouts/scout.npz"
    for r in participants(split="test"):
        for j in (1,0,2):
            yield r["site"],r['id'],j,scout(r,j)
    for k in read(TGT/"work/validation_v1/design.json")["sampling"]["cases"]:
        yield "Chu",k,1,TGT/"work/validation_v1"/k/"scout.npz"
    for j in range(1,6):
        k="cobra-"+str(j)
        yield "CoBrA",k,1,TGT/"work/virtual"/k/"scout.npz"
def stored(site,k,j):return TEST/site/k/(str(j)+".json")
def verify():
    assert LOCK.is_file() and DONE.is_file()
    lock=freeze()
    d=read(DONE)
    assert d["freeze"]==sha(LOCK)
    files=d["files"]
    assert len(files)==161
    for site,k,j,p in packets():
        f=stored(site,k,j)
        assert files[f.relative_to(WORK).as_posix()]==sha(f)
        z=read(f)
        assert z["input_sha"]==sha(p) and set(z["models"])=={"C","T",lock["selected"]}
        assert z["signature"]==fingerprint()
    return lock
def run(workers):
    lock=freeze()
    print("Locked",lock["selected"],sha(LOCK),flush=True)
    if DONE.exists():
        verify()
        print("All predictions already committed")
        return
    models=sorted({"C","T",lock["selected"]})
    queue=[(p,stored(s,k,j),models) for s,k,j,p in packets()]
    assert len(queue)==161 and len({f.parent for _,f,_ in queue})==109
    manifest=predict(queue,workers)
    assert lock==freeze()
    dump(DONE,dict(freeze=sha(LOCK),files=manifest))
    verify()
    print("All 161 scout packets committed",sha(DONE),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--workers",type=int,default=2)
    ns=p.parse_args()
    run(ns.workers)
