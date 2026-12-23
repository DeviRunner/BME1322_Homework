"""Allowlist the local non-commercial course kit, preserving every previous archive."""
import hashlib
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
from pathlib import Path
from . import HERE,WORK,ROOT,DATA,ART,OUT
from .collect import sha,read
from .report import DEST
from .verify import local_checks
from targeting.package_demo import collect as legacy
from targeting import HERE as TGT

PROJECT=ROOT.parent
ZIP=PROJECT/"Atlas-MRI-C2.zip"
TOP="Atlas-MRI-C2/"
INTRO="""# Atlas MRI · C2

直接打开 Atlas-MRI-C2.html。它包含配对实验结果、86 人的切片对照和一个真实 3T 定位案例。

如需重算，阅读 [多中心说明](scout-lab/generalize/README.md) 中的环境安装步骤，再运行“启动个体定位.cmd”。选择“实采三片 · Prisma 3T”或 Chu 12 号进行交互仿真。旧案例保留在 Atlas-MRI-target-lab.html。

所有模型都只做课程研究仿真，不能用于指挥扫描仪。首轮三片只有 Prisma 例为实采，所有后续切片均由结构 T1 模拟。演示包仅供非商业教学，影像及模型来源和许可见 [项目署名](scout-lab/generalize/README.md) 和 [原目标实验](scout-lab/targeting/README.md)。保留各个来源的原始许可。
"""
def pack():
    local_checks()
    old=legacy()
    def add(p):
        p=Path(p)
        assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(PROJECT.resolve())
        k=p.relative_to(PROJECT).as_posix()
        if k in old:assert old[k]==p
        else:old[k]=p
    add(DEST)
    for k in ("README.md","frozen.json"):add(ROOT/"external"/k)
    for p in HERE.iterdir():
        if p.is_file() and p.suffix.lower() in {".py",".md",".html",".css",".js",".txt"}:add(p)
    for k in ("cohort.json","protocol.json","frozen.json"):add(HERE/k)
    for folder in (ART,OUT,HERE/"example/prisma3T"):
        for x in folder.iterdir():
            if x.is_file() and x.suffix in {".gz",".npz",".json",".png",".csv"}:add(x)
    t1=DATA/"prisma/sub-01_T1w.nii.gz"
    assert sha(t1)==read(OUT/"real_scout.json")["check"]["native_T1_sha256"]
    add(t1)
    checks={}
    pending=ZIP.with_suffix(".zip.pending")
    with ZipFile(pending,"w",compression=ZIP_DEFLATED,compresslevel=4) as z:
        for k,p in sorted(old.items()):
            assert not any(x in k for x in ("/.venv/","/work/","__pycache__","selection_ucla","selection_ixi",".dcm","participants.tsv"))
            assert ".." not in Path(k).parts and not Path(k).is_absolute()
            checks[k]=sha(p)
            z.write(p,TOP+k,compress_type=ZIP_STORED if p.suffix in {".gz",".png",".npz"} else ZIP_DEFLATED)
        with ZipFile(TGT/"data/cobra/labels.zip") as x:lic=x.read("atlases-master/LICENCE.txt")
        for name,raw in (("README.md",INTRO.encode("utf-8")),("CoBrALab-LICENCE.txt",lic)):
            checks[name]=hashlib.sha256(raw).hexdigest()
            z.writestr(TOP+name,raw)
        z.writestr(TOP+"SHA256SUMS.txt","".join(h+"  "+k+"\n" for k,h in sorted(checks.items())))
    with ZipFile(pending) as z:
        assert len(z.namelist())==len(set(z.namelist()))==len(checks)+1
        for k,h in checks.items():
            assert h==hashlib.sha256(z.read(TOP+k)).hexdigest()
        assert len([k for k in old if k.startswith("scout-lab/generalize/data/")])==1
    pending.replace(ZIP)
    print("Verified portable teaching archive",ZIP.name,len(checks),ZIP.stat().st_size,sha(ZIP))
if __name__=="__main__":pack()
