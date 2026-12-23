"""Replay C with anonymized two-array packets in a self-contained copy of its code.

The replay directory never receives any participant T1, labels, motion matrices,
template fitting IDs or evaluation records. This checks information flow. It is
not intended to be a system-level security sandbox.
"""
import sys
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
from pathlib import Path
import subprocess
import shutil
import random
import argparse
import numpy as np
from fetch import HERE,ids
from audit import OUTPUT,WORK,freeze
from predict import SPLIT,prediction_file,signatures
from fetch_data import digest
from geometry import ROOT,read_json,write_json
from evaluate import save_rows

DRIVER='''from pathlib import Path
import sys
import json
import numpy as np
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from infer import solve
import geometry
assert geometry.ROOT==base and not (base/"data/ds004470").exists()
assert not list(base.rglob("*.fcsv"))
assert sorted(p.name for p in base.rglob("*.nii.gz"))==["T1w.nii.gz","control_mean.nii.gz"]
for path in sorted((base/"packets").glob("*.npz")):
    out=base/"predicted"/(path.stem+".json")
    if out.exists():continue
    try:
        d=solve(path,model="calibrated")
        r={"p":d["scanner_from_atlas"].tolist()}
    except (ValueError,FloatingPointError,np.linalg.LinAlgError) as err:r={"error":str(err)}
    out.write_text(json.dumps(r,allow_nan=False))
'''


def replay(cohort):
    model_id=digest(ROOT/"models/control_mean.nii.gz")
    cases=list(SPLIT["test"] if cohort=="original" else ids())
    random.Random(516173).shuffle(cases)
    root=WORK/"blind-replay"/cohort
    (root/"packets").mkdir(parents=True,exist_ok=True)
    (root/"predicted").mkdir(exist_ok=True)
    for rel in ("geometry.py","estimator.py","infer.py","data/atlas/T1w.nii.gz","models/control_mean.nii.gz"):
        dest=root/rel
        dest.parent.mkdir(exist_ok=True,parents=True)
        if not dest.exists():shutil.copyfile(ROOT/rel,dest)
        if digest(dest)!=digest(ROOT/rel):raise ValueError("Inconsistent solver copy")
    driver=root/"compute.py"
    driver.write_text(DRIVER,encoding="utf8")
    matrices=None
    rows=[]
    expected={}
    for j,s in enumerate(cases):
        rec=read_json(prediction_file(cohort,s))
        assert rec["signatures"]==signatures()
        if rec.get("problem"):
            rows.append({"cohort":cohort,"subject":s,"status":"no input"})
            continue
        source=ROOT/"results/held_out"/s/"pose-1/scouts/scout.npz" if cohort=="original" else WORK/cohort/s/"scout.npz"
        assert digest(source)==rec["packet_sha256"]
        dest=root/"packets"/("%03d.npz"%j)
        with np.load(source,allow_pickle=False) as z:
            assert set(z.files)=={"images","pixel_to_scanner"}
            if matrices is None:matrices=z["pixel_to_scanner"].copy()
            np.testing.assert_array_equal(matrices,z["pixel_to_scanner"])
            # Write fresh NPZ: no original path, filenames or archive metadata.
            np.savez(dest,images=z["images"],pixel_to_scanner=z["pixel_to_scanner"])
        expected[j]=(s,rec["models"]["C"])
    if not expected:raise ValueError("No scouts")
    for old in (root/"predicted").glob("*.json"):
        if old.stem.isdigit() and int(old.stem) in expected:old.unlink()
    subprocess.run([sys.executable,"-I","compute.py"],cwd=root,check=True)
    for j,(s,m) in expected.items():
        answer=read_json(root/"predicted"/("%03d.json"%j))
        if "error" in m:
            assert answer.get("error")==m["error"]
            rows.append({"cohort":cohort,"subject":s,"status":"same input rejection"})
            continue
        diff=np.abs(np.asarray(answer["p"])-np.asarray(m["scanner_from_atlas"]))
        error=float(np.max(diff))
        assert error<1.e-6
        rows.append({"cohort":cohort,"subject":s,"status":"matches","matrix_max_abs_delta":error})
    valid=[r for r in rows if r["status"]=="matches"]
    result={"cohort":cohort,"participants":len(cases),"same_pixel_geometry":True,
        "matched_matrices":len(valid),"same_rejections":sum(r["status"]=="same input rejection" for r in rows),
        "no_input":len(cases)-len(expected),"max_abs_delta":max((r["matrix_max_abs_delta"] for r in valid),default=None),
        "template_sha256":model_id}
    save_rows(OUTPUT/(cohort+"-replay.csv"),rows)
    write_json(OUTPUT/(cohort+"-replay.json"),result)
    print(result,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--cohort",choices=["original","external","both"],default="both")
    a=p.parse_args();freeze()
    for c in (["original","external"] if a.cohort=="both" else [a.cohort]):replay(c)

