"""Assemble explicit artifacts only, then verify and recompute in a temporary directory."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,json,zipfile,re
import subprocess,sys
from xml.etree import ElementTree

HERE=Path(__file__).resolve().parent

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def pack():
    paths=[HERE/s for s in ("README.md","index.html","analyze.py","snapshot.py","check.py",
                            "draw.py","viewer.py","template.html","test-view.cjs","package.py")]
    for pat in ("inputs/*.csv","inputs/*.json","results/*.csv","results/summary.json","results/audit.json",
                "figures/*/*.svg","figures/*/*.png"):
        paths.extend(sorted(HERE.glob(pat)))
    assert len(paths)==len(set(paths))==50
    for file in paths:
        if file.suffix==".svg":
            root=ElementTree.parse(file).getroot()
            assert root.attrib["viewBox"]=="0 0 1152 648"
        if file.suffix==".png":
            data=file.read_bytes()
            assert [int.from_bytes(data[i:i+4],"big") for i in (16,20)]==[2880,1620]
    for file in re.findall(r"\]\(([^)]+)\)",(HERE/"README.md").read_text(encoding="utf8")):
        if not file.startswith("https://"):assert HERE/file in paths,file
    main=HERE.parent.parent if HERE.parent.name=="scout-lab" else HERE.parent
    if HERE.parent.name=="scout-lab":
        assert digest(main/"Atlas-MRI-indirect-ttests.html")==digest(HERE/"index.html")
    result=main/"Atlas-MRI-indirect-ttests.zip"
    tmpdir=HERE/"work"
    tmpdir.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=tmpdir) as temp:
        temp=Path(temp)
        zipfile_path=temp/"output.zip"
        prefix="indirect_stats/"
        with zipfile.ZipFile(zipfile_path,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=7) as zipout:
            for p in paths:zipout.write(p,prefix+p.relative_to(HERE).as_posix())
        with zipfile.ZipFile(zipfile_path) as zin:
            assert zin.testzip() is None
            assert len(zin.infolist())==len(paths)
            zin.extractall(temp)
        root=temp/"indirect_stats"
        for p in paths:assert digest(root/p.relative_to(HERE))==digest(p)
        for cmd in ("analyze.py","check.py","viewer.py"):
            subprocess.run([sys.executable,"-X","utf8","-B",cmd],cwd=root,stdout=subprocess.PIPE,check=True)
        for p in paths:assert digest(root/p.relative_to(HERE))==digest(p),p
        audit=json.loads((root/"results/portable-check.json").read_text(encoding="utf8"))
        assert audit["valid_tests"]==74 and audit["contrasts"]==76
        zipfile_path.replace(result)
    print("ZIP check passed. All",len(paths),"files verified after offline replay.")
    print(result,result.stat().st_size,digest(result))

if __name__=="__main__":pack()
