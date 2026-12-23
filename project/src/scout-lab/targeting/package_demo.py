"""Build a noncommercial teaching kit from an explicit allowlist, and verify every entry."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
import hashlib,json
from geometry import ROOT,read_json
from . import HERE
from .extension import STORE
from .experiment import RUN,OUT
from .extension_fetch import files
from fetch_data import digest

PRJ=ROOT.parent
TARGET=PRJ/"Atlas-MRI-target-lab.zip"
PREFIX="Atlas-MRI/"
def collect():
    keep={}
    def add(path,name=None):
        p=Path(path)
        key=name or p.relative_to(PRJ).as_posix()
        if key in keep:raise ValueError("Duplicate entry "+key)
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(PRJ.resolve()):raise ValueError(p)
        keep[key]=p
    for name in ("Atlas-MRI-target-lab.html","Atlas-MRI-paper-comparison.png","Atlas-MRI-target-findings.md",
                 "启动个体定位.cmd"):
        add(PRJ/name)
    for name in ("anatomy","intent","planning-intent","volume","agent","planner","atlas-data","brain-envelope"):
        add(PRJ/"atlas-agent"/(name+".js"))
    add(PRJ/"atlas-agent/README.md")
    for name in ("README.md","geometry.py","simulate.py","estimator.py","infer.py","template_plan.cjs",
                 "fetch_data.py","protocol.json","train_control.py","references.py","full_model.py","requirements.txt",
                 "run_experiment.py","evaluate.py","translation_only.py","visual-review/landmark-review.csv"):
        add(ROOT/name)
    for d in ("plans","data/atlas","models","targeting/model","targeting/results"):
        for p in (ROOT/d).iterdir():
            if p.is_file() and p.suffix.lower() in {".csv",".gz",".npz",".json",".fcsv",".txt"}:add(p)
    for name in ("README","CHANGES","LICENSE","dataset_description.json"):
        for tag in ("data/ds004470","external/data"):
            add(ROOT/tag/name)
    for p in HERE.iterdir():
        if p.is_file() and p.suffix.lower() in {".py",".cjs",".js",".html",".txt",".md",".json"}:add(p)
    # One public, unmodified BIDS T1; other whole-subject volumes stay outside the kit.
    t1=files("chu-12","predict")[0]
    assert digest(t1)==read_json(HERE/"public_inputs.json")["sha256"]["chu/"+t1.name]
    add(t1)
    d=RUN/"chu-12"/"hippocampus"
    sample="example/chu-12/"
    for p in d.iterdir():
        if p.is_file() and p.suffix in {".npz",".gz",".json"}:add(p,sample+p.name)
    add(HERE/"work/virtual/chu-12/scout.npz",sample+"scout.npz")
    # Archived independently to avoid cache hits when rerunning a fresh experiment.
    for src,kind in ((RUN,"target_v1"),(STORE,"validation_v1")):
        for key,sha in read_json(src/"manifest.json").items():
            assert digest(src/key)==sha
            add(src/key,"records/"+kind+"/"+key)
        for name in (("freeze.json","manifest.json") if src==RUN else ("design.json","manifest.json")):
            add(src/name,"records/"+kind+"/"+name)
    for file in STORE.glob("*/alignment.json"):
        add(file,"records/validation_v1/"+file.relative_to(STORE).as_posix())
    for file in (HERE/"work/replay").glob("*/*/pose-*/result.json"):
        add(file,"records/midline/"+file.relative_to(HERE/"work/replay").as_posix())
    return keep

def run():
    entries=collect()
    pending=TARGET.with_suffix(".zip.pending")
    checks={}
    with ZipFile(pending,"w",compression=ZIP_DEFLATED,compresslevel=5) as z:
        for k,path in sorted(entries.items()):
            checks[k]=digest(path)
            z.write(path,PREFIX+k,compress_type=ZIP_STORED if path.suffix in {".npz",".gz",".png"} else ZIP_DEFLATED)
        with ZipFile(HERE/"data/cobra/labels.zip") as lab:
            raw=lab.read("atlases-master/LICENCE.txt")
        checks["CoBrALab-LICENCE.txt"]=hashlib.sha256(raw).hexdigest()
        z.writestr(PREFIX+"CoBrALab-LICENCE.txt",raw)
        z.writestr(PREFIX+"SHA256SUMS.txt","".join(h+"  "+k+"\n" for k,h in sorted(checks.items())))
    with ZipFile(pending) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(checks)+1
        for k,h in checks.items():
            assert ".." not in Path(k).parts and not Path(k).is_absolute()
            assert hashlib.sha256(z.read(PREFIX+k)).hexdigest()==h
        assert len([k for k in entries if k.startswith("scout-lab/targeting/data/")])==1
        assert not any("/.venv/" in f or "/work/" in f or "__pycache__" in f for f in z.namelist())
    pending.replace(TARGET)
    print(TARGET.name,TARGET.stat().st_size,len(checks),"contents verified",digest(TARGET),flush=True)
if __name__=="__main__":run()
