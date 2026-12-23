"""Build a portable offline result viewer with two sets of individual slide exports."""
import base64, csv, json, shutil, sys
from pathlib import Path

BASE=Path(__file__).resolve().parent
RESULTS=BASE/"results"
def build():
    D=json.loads((RESULTS/"summary.json").read_text(encoding="utf8"))
    images={}
    for lang in ("zh","en"):
        images[lang]=[dict(stem=p.stem,png=base64.b64encode(p.read_bytes()).decode("ascii"))
                      for p in sorted((BASE/"figures"/lang).glob("*.png"))]
        assert len(images[lang])==7
    assert [x["stem"] for x in images["zh"]]==[x["stem"] for x in images["en"]]
    values={t["key"]:[] for t in D["tests"]}
    with (RESULTS/"paired_differences.csv").open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            values[r["key"]].append(float(r["difference"]))
    for t in D["tests"]:
        assert t["n"]==len(values[t["key"]])
        t["values"]=sorted(values[t["key"]])
    data=dict(images=images,tests=D["tests"],
          csv=base64.b64encode((RESULTS/"tests.csv").read_bytes()).decode("ascii"))
    shell=(BASE/"template.html").read_text(encoding="utf8")
    assert shell.count("__SCOUT_DATA__")==1
    text=shell.replace("__SCOUT_DATA__",json.dumps(data,separators=(",",":")).replace("<","\\u003c"))
    index=BASE/"index.html"
    index.write_text(text,encoding="utf8",newline="\n")
    if "--publish-local" in sys.argv:
        assert BASE.parent.name=="scout-lab"
        dest=BASE.parent.parent/"Atlas-MRI-indirect-ttests.html"
        shutil.copyfile(index,dest)
        print(dest)
    print(index,index.stat().st_size)
if __name__=="__main__":build()
