"""Make an allowlisted reproducibility package. No GUI credentials or native subject T1 volumes."""
from . import *
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
import shutil,subprocess,sys,argparse

PROJECT=ROOT.parent
DEST=PROJECT/"Atlas-MRI-indirect-audit.zip"
CHECK=WORK/"release-check"
PREFIX="Atlas-MRI-indirect"


def files():
    seal=check_seal()
    freeze=load(LOCK)
    names={ROOT/name for name in (*freeze["files"],*load(INPUT)["scouts"],*seal["files"])}
    names.update(PROJECT/"atlas-agent"/k for k in freeze["shared_atlas"])
    names.update(ROOT/k for k in [
        "targeting/__init__.py","scan_agent/__init__.py","scan_agent/requirements.txt",
        "data/atlas/LICENSE.txt","data/atlas/afids.fcsv"])
    for source in ("data/ds004470","external/data"):
        names.update(ROOT/source/k for k in ("README","LICENSE","dataset_description.json"))
    for r in load(ROSTER):
        f=ROOT/r["reference"]
        assert sha(f)==r["label_sha"]
        names.add(f)
    names.update(HERE/k for k in [
        "amendment.json","frozen.json","inputs.json","recover.py","replay.py","recheck.py","diagnostic.py",
        "scans.py","layers.py","layers-template.html","check-layers.cjs",
        "report.py","view.html","report.css","report.js","check-view.cjs","bundle.py","README.md"])
    names.update(OUT/k for k in [
        "sealed.json","supplement.json","scored.json","reference.json","summary.json","people.csv","trials.csv",
        "diagnostic.csv","diagnostic.json","overview.csv","comparisons.csv","gallery.json"])
    names.update((OUT/"views").glob("*.png"))
    names.update(PROJECT/k for k in ["Atlas-MRI-indirect.html","Atlas-MRI-indirect-pineal.png","Atlas-MRI-indirect-pmj.png"])
    assert len([p for p in names if p.name.endswith(".nii.gz")])==1
    assert len([p for p in names if p.name.endswith(".fcsv")])==61
    for p in sorted(names):
        assert p.is_file() and PROJECT.resolve() in p.resolve().parents
        yield p.relative_to(PROJECT).as_posix(),p
    yield "README.md",HERE/"README.md"
    notes=(PROJECT/"atlas-agent/README.md").read_text(encoding="utf8").split("## 数据与许可",1)[1].split("- 离线语音",1)[0]
    yield "atlas-agent/NOTICE.md",("# 图谱与署名\n"+notes).encode("utf8")
    checks=sorted((WORK/"replay").glob("*/check.json"))
    good=[p for p in checks if load(p)["predictions"]==360 and load(p)["seal"]==sha(SEALED)]
    if good:yield "replay-check.json",good[-1]


def build():
    tmp=DEST.with_suffix(".partial")
    with ZipFile(tmp,"w",ZIP_DEFLATED,compresslevel=4) as archive:
        seen=set()
        for name,p in files():
            assert name not in seen and ".." not in name.split("/") and not name.startswith("/")
            seen.add(name)
            arc=PREFIX+"/"+name
            if isinstance(p,bytes):archive.writestr(arc,p)
            else:archive.write(p,arc,compress_type=ZIP_STORED if name.endswith((".png",".gz")) else ZIP_DEFLATED)
    tmp.replace(DEST)
    print("Archive",DEST,len(seen),"files",round(DEST.stat().st_size/1.e6,2),"MB",sha(DEST),flush=True)


def test():
    with ZipFile(DEST) as archive:
        for item in archive.infolist():
            p=(CHECK/item.filename).resolve()
            assert CHECK.resolve() in p.parents and item.filename.startswith(PREFIX+"/")
            p.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(item) as a,p.open("wb") as b:shutil.copyfileobj(a,b)
    lab=CHECK/PREFIX/"scout-lab"
    def run(args):
        subprocess.run([sys.executable,"-B","-X","utf8",*args],cwd=lab,check=True,timeout=200)
    run(["indirect_eval/recheck.py"])
    run(["-m","indirect_eval.replay","--smoke","--workers","3"])
    buf=subprocess.check_output(["node","indirect_eval/prescribe.cjs"],cwd=lab)
    import json
    assert json.loads(buf)==load(PLANS)
    run(["-m","indirect_eval.report"])
    assert sha(lab.parent/"Atlas-MRI-indirect.html")==sha(PROJECT/"Atlas-MRI-indirect.html")
    print("Extracted package validated. Standalone HTML identical.",flush=True)


if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("--check",action="store_true")
    a.add_argument("--test-only",action="store_true")
    args=a.parse_args()
    if not args.test_only:build()
    if args.check or args.test_only:test()
