"""Fetch a fixed validation cohort from the *same* study, separate from all development.
T1 for inference. Original T2 and expert labels for evaluation after prediction freeze.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from .fetch_chu import directory,get_member,HERE as CHU
from . import HERE
from geometry import write_json,read_json
from fetch_data import digest

EXAMPLES=("chu-10","chu-12")
VALIDATION=tuple(f"chu-{n:02}" for n in range(1,21) if f"chu-{n:02}" not in EXAMPLES)
ORDERED=VALIDATION+EXAMPLES
def names(sub,phase):
    number=sub[-2:]
    if phase=="predict":
        run="_run-1" if number=="07" else ""
        yield "7T",f"sub-{number}_acq-t1wmprage070iso{run}_T1w.nii.gz"
    elif phase=="score":
        yield "7T",f"sub-{number}_acq-t2wspace04x04x10_T2w.nii.gz"
        for side in "LR":yield "hippo",f"sub-{number}-{side}.nii.gz"
    else:raise ValueError(phase)
def files(sub,phase):
    return [CHU/f for _,f in names(sub,phase)]

def fetch(phase):
    index=HERE/f"extension_{phase}_sources.json"
    entries={}
    for archive in (["7T"] if phase=="predict" else ["7T","hippo"]):
        entries[archive]=directory(archive)
    hashes={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for sub in ORDERED:
            for k,name in names(sub,phase):
                vals=[v for v in entries[k] if v.filename.endswith("/"+name) and not "/._" in v.filename]
                if len(vals)!=1:raise ValueError("Ambiguous file "+name)
                get_member(k,vals[0],name,pool)
                hashes[name]=digest(CHU/name)
            print("Verified",sub,phase,flush=True)
    if index.exists():
        assert hashes==read_json(index)
    else:write_json(index,hashes)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('phase',choices=['predict','score'])
    phase=p.parse_args().phase
    if phase=="score":
        if not (HERE/"work/validation_v1/manifest.json").is_file():
            raise ValueError("Finish independent T1 predictions before retrieving the remaining references")
    fetch(phase)
