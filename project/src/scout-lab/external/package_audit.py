"""Assemble the report, reproducibility scripts and de-identified numerical evidence only."""
from hashlib import sha256
import json
from zipfile import ZipFile, ZIP_DEFLATED
from report import BASE, OUT, REPORT, build, Check

ROOT=BASE.parent
DEST=ROOT.parent/"Atlas-MRI-C-audit.zip"

def package():
    files={}
    def add(p,name=None):
        assert p.is_file() and p.suffix not in (".gz",".npz",".npy",".fcsv",".pyc",".log")
        arcn=name if name is not None else "scout-lab/"+p.relative_to(ROOT).as_posix()
        assert arcn not in files and ".." not in arcn.split("/") and not arcn.startswith("/")
        files[arcn]=p.read_bytes()
    assert REPORT.read_text(encoding="utf-8")==build()
    add(REPORT,REPORT.name)
    for p in sorted(BASE.glob("*.py")):add(p)
    for p in sorted((ROOT/"plans").glob("whole*.json")):add(p)
    for p in sorted(OUT.iterdir()):
        if p.is_file() and p.suffix in (".json",".csv"):add(p)
    pinned=json.loads((BASE/"frozen.json").read_text(encoding="utf-8"))
    for name,h in pinned["source"].items():
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
    for name in sorted(set(pinned["source"])|{"requirements.txt","evaluate.py","fetch_data.py","data/atlas/LICENSE.txt",
                 "data/metadata/snsx.xml","external/README.md","external/.gitignore","external/frozen.json",
                 "external/protocol.json","external/data/ds004471.xml","results/held_out/evaluation/paired.csv",
                 "results/held_out/evaluation/summary.json"}):
        if not name.startswith("plans/"):add(ROOT/name)
    for d in (ROOT/"data/ds004470",BASE/"data"):
        for key in ("CHANGES","LICENSE","README","dataset_description.json"):add(d/key)
    initial=json.loads((OUT/"prediction-lock.json").read_text(encoding="utf-8"))
    assert len(initial)==100
    for rel,key in initial.items():
        assert rel.startswith("predictions/") and rel.endswith(".json")
        f=OUT/rel
        assert sha256(f.read_bytes()).hexdigest()==key
        add(f,"recorded/"+rel)
    hashes="".join(sha256(b).hexdigest()+"  "+name+"\n" for name,b in sorted(files.items()))
    files["SHA256SUMS.txt"]=hashes.encode("ascii")
    with ZipFile(DEST,"w",compression=ZIP_DEFLATED,compresslevel=9) as z:
        for name,data in files.items():z.writestr(name,data)
    with ZipFile(DEST) as z:
        assert z.testzip() is None and set(z.namelist())==set(files)
        for n,x in files.items():assert z.read(n)==x
        check=Check()
        check.feed(z.read(REPORT.name).decode("utf-8"))
        check.close()
        assert not check.stack and check.tally["tr"]==57
    print(DEST.name,DEST.stat().st_size,"bytes",len(files),"files",len(initial),"verified records")

if __name__=="__main__":package()
