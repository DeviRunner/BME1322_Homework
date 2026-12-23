"""Agent entry point. Inputs: a three-scout packet and an independent atlas plan."""
import argparse
import numpy as np
from pathlib import Path
from geometry import ROOT, Stack, read_json, write_json, require_rigid, CONVENTIONS
from estimator import load_scout, estimate


def solve(scout, model="mni"):
    images,mats=load_scout(scout)
    T,diagnostics=estimate(images,mats,model)
    P=require_rigid(np.linalg.inv(T))
    return {"simulationOnly":True,"coordinates":CONVENTIONS,
            "atlas_from_scanner":T,"scanner_from_atlas":P,
            "diagnostics":diagnostics}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--scout",type=Path,required=True)
    p.add_argument("--plan",type=Path,default=ROOT/"plans/whole-acpc.json")
    p.add_argument("--out",type=Path,default=ROOT/"results/agent")
    p.add_argument("--model",choices=["mni","calibrated"],default="mni")
    args=p.parse_args()
    result=solve(args.scout,args.model)
    stack=Stack.from_plan(read_json(args.plan)).transform(result["scanner_from_atlas"])
    write_json(args.out/"registration.json",result)
    write_json(args.out/"plan.json",stack.export())
    print("virtual scanner center RAS mm",stack.center.round(3),
          "normal",stack.n.round(4),"slices",stack.count,
          "QC",result["diagnostics"]["flags"])


if __name__=="__main__":
    main()

