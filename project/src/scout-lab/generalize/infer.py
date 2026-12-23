"""Offline C2 inference on a physical three-plane packet. No full volume or subject table."""
import argparse
from pathlib import Path
import numpy as np
from geometry import Stack,read_json,write_json,require_rigid,CONVENTIONS
from fetch_data import digest
from . import ROOT,ART,HERE
from .engine import solve

def verified():
    selection=read_json(ART/"selection.json")
    lock=read_json(HERE/"frozen.json")
    needed=("generalize/engine.py","generalize/models/selection.json","generalize/models/training.json",
            "estimator.py","geometry.py","data/atlas/T1w.nii.gz")
    refs={**lock["sources"],**selection["solver"]}
    for name in needed:
        path=ROOT/name
        if name=="data/atlas/T1w.nii.gz":
            sig=read_json(ROOT/"external/frozen.json")["atlas"]
        else:sig=refs[name]
        if digest(path)!=sig:raise ValueError("Wrong component "+name)
    if selection["selected"]!=lock["selected"]:raise ValueError("Wrong variant")
    return lock["selected"]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scout",type=Path,required=True,help="npz with only images and pixel_to_scanner")
    p.add_argument("--plan",type=Path,default=ROOT/"plans/whole-acpc.json")
    p.add_argument("--out",type=Path,default=HERE/"runs"/"c2")
    p.add_argument("--model",choices=("C2","C","A","C2-T"),default="C2")
    a=p.parse_args()
    if a.model in ("C2","C2-T"):
        chosen=verified()
        reg=solve(a.scout,chosen if a.model=="C2" else "T")
    else:
        from infer import solve as original
        reg=original(a.scout,"mni" if a.model=="A" else "calibrated")
    reg.update(coordinates=CONVENTIONS,input_sha256=digest(a.scout),plan_sha256=digest(a.plan))
    batch=Stack.from_plan(read_json(a.plan)).transform(require_rigid(reg["scanner_from_atlas"]))
    np.testing.assert_allclose(reg["atlas_from_scanner"]@reg["scanner_from_atlas"],np.eye(4),atol=2e-6)
    write_json(a.out/"registration.json",reg)
    write_json(a.out/"plan.json",batch.export())
    print("Virtual scan only",reg["diagnostics"]["model"],"center RAS mm",batch.center.round(3),
        "normal",batch.n.round(4),"slices",batch.count,"flags",reg["diagnostics"]["flags"],"output",a.out)
if __name__=="__main__":main()
