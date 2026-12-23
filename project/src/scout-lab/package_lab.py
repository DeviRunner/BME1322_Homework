"""Build a self-contained report and a two-participant portable research demonstration."""
import base64
from html.parser import HTMLParser
from pathlib import Path
import posixpath
import json
import re
from zipfile import ZipFile,ZIP_STORED,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parent
PARENT=ROOT.parent
SUBJECTS=["sub-C013","sub-C018"]
PREFIX="Atlas-MRI/"


def add(z,f):
    name=PREFIX+f.relative_to(PARENT).as_posix()
    kind=ZIP_STORED if f.suffix in {".png",".gz"} else ZIP_DEFLATED
    z.write(f,name,compress_type=kind)


def report():
    page=(ROOT/"report.html").read_text(encoding="utf8")
    def picture(m):
        path=ROOT/m.group(1)
        return 'src="data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode("ascii")+'"'
    page=re.sub(r'src="(results/figures/[-a-zA-Z0-9.]+\.png)"',picture,page)
    page=re.sub(r'<a class="action".*?</a>',"<span>离线实验报告</span>",page)
    page=re.sub(r'<p class="fine"><a href="results/.*?</p>',"",page)
    page=re.sub(r'<footer>.*?<p>',"<footer><p>",page,flags=re.S)
    page=re.sub(r'<a href="(?!https://)[^"]+">(.*?)</a>',r"\1",page)
    assert page.count("data:image/png;base64,")==3
    output=PARENT/"Atlas-MRI-scout-report.html"
    output.write_text(page,encoding="utf8")
    print(output.name,output.stat().st_size,"bytes")


class References(HTMLParser):
    def __init__(self,base,files):
        super().__init__()
        self.base=base
        self.files=files

    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k not in {"href","src"} or not v or v.startswith(("https:","data:","#")):continue
            resolved=posixpath.normpath(posixpath.join(self.base,v.split("#")[0]))
            assert resolved in self.files,resolved


def package():
    source=(ROOT/"assets/index.js").read_text(encoding="utf8").strip()
    index=json.loads(source.removeprefix("globalThis.LAB=").removesuffix(";"))
    assert set(SUBJECTS)<=set(index["subjects"])
    index["subjects"]=SUBJECTS
    index["cases"]={s:index["cases"][s] for s in SUBJECTS}
    payload="globalThis.LAB="+json.dumps(index,ensure_ascii=False,separators=(",",":"),allow_nan=False)+";\n"
    out=PARENT/"Atlas-MRI-scout-lab.zip"
    pending=out.with_suffix(".building")
    files={p for p in ROOT.iterdir() if p.is_file() and p.suffix in {".md",".py",".cmd",".txt",".json",".html",".cjs"}}
    for d in ["models","plans","ui","data/atlas","results/figures","results/held_out/evaluation",
              "results/translation_only/evaluation","results/targeted"]:
        files.update(p for p in (ROOT/d).rglob("*") if p.is_file() and p.suffix!=".tmp")
    for name in ["data/metadata/snsx.xml","data/ds004470/LICENSE","data/ds004470/CHANGES",
                 "data/ds004470/README","data/ds004470/dataset_description.json","results/held_out/protocol-lock.json"]:
        files.add(ROOT/name)
    for s in SUBJECTS:
        files.add(ROOT/"data/ds004470"/(s+"_afids.fcsv"))
        files.add(ROOT/"assets/volumes"/(s+".js"))
        for folder in (ROOT/"results/held_out"/s,ROOT/"results/translation_only"/s):
            files.update(p for p in folder.rglob("*") if p.is_file() and p.suffix in {".gz",".npz",".json"})
    agent=PARENT/"atlas-agent"
    files.update(p for p in agent.rglob("*") if p.is_file() and p.suffix in {".html",".md",".css",".txt",".js",".py",".cjs"}
                 and not any(part.startswith(".") for part in p.relative_to(agent).parts))
    with ZipFile(pending,"w",ZIP_DEFLATED,compresslevel=4) as z:
        z.writestr(PREFIX+"scout-lab/assets/index.js",payload)
        z.writestr(PREFIX+"START.txt",
            "Atlas MRI · 三片定位实验\r\n\r\n"
            "请完整解压，保持两个子目录的相对位置。\r\n"
            "1. 打开 scout-lab/index.html，离线比较 C013、C018 两例，复扫实时生成。\r\n"
            "2. 打开 scout-lab/report.html，查看全部 20 人的测试结果和限制。\r\n"
            "3. 打开 atlas-agent/index.html，可用语音或文字规划，再从详情送入三片实验。\r\n"
            "4. 现场生成新摆位或重跑全部数据，请看 scout-lab/README.md。\r\n"
            "本包不含 Python 虚拟环境。仅供课程模拟，不连接设备。\r\n")
        for f in sorted(files):add(z,f)
    with ZipFile(pending) as z:
        assert z.testzip() is None
        names=set(z.namelist())
        assert len(names)==len(z.namelist())
        assert not any(".venv/" in p or p.startswith("/") or ".." in p.split("/") or "/work/" in p for p in names)
        for name in ("scout-lab/index.html","scout-lab/report.html","atlas-agent/index.html"):
            page=PREFIX+name
            validator=References(posixpath.dirname(page),names)
            validator.feed(z.read(page).decode("utf8"))
            validator.close()
    pending.replace(out)
    print(out.name,out.stat().st_size,"bytes",len(names),"files")


if __name__=="__main__":
    report()
    package()

