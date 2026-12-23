"""Acquire public scoring material from the publishers and the annotation archive."""
from pathlib import Path
from urllib.request import urlopen
import hashlib,zipfile,io,argparse
from . import HERE
from geometry import read_json
from fetch_data import digest

ROOT=HERE/"data"
def retrieve(url,path,limit,expected):
    if path.is_file() and digest(path)==expected:return
    with urlopen(url,timeout=180) as response:
        data=response.read(limit+1)
    if len(data)>limit or hashlib.sha256(data).hexdigest()!=expected:
        raise ValueError("Unexpected response for "+path.name+"; verify published version")
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix(path.suffix+".pending")
    tmp.write_bytes(data)
    tmp.replace(path)

def run():
    inputs=read_json(HERE/"public_inputs.json")
    for name,url in inputs["figure_links"].items():
        out=ROOT/"figures"/name
        retrieve(url,out,9000000,inputs["sha256"]["figures/"+name])
        out.with_suffix(".source").write_text(url,encoding="utf8")
        print("Verified",out.name)
    dest=ROOT/"cobra"/"labels.zip"
    if not dest.exists():
        # Pinned archive; top-level names differ from GitHub's branch ZIP.
        url="https://codeload.github.com/CoBrALab/atlases/zip/"+inputs['cobra_version']
        with urlopen(url,timeout=160) as response:
            payload=response.read(48000000)
        bundle=zipfile.ZipFile(io.BytesIO(payload))
        assert bundle.comment.decode()==inputs["cobra_version"]
        dest.parent.mkdir(exist_ok=True,parents=True)
        with zipfile.ZipFile(dest,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for info in bundle.infolist():
                path=info.filename.split("/",1)[-1]
                if not path or info.is_dir():continue
                if ".." in Path(path).parts or Path(path).is_absolute():raise ValueError("Unsafe path")
                z.writestr("atlases-master/"+path,bundle.read(info))
            z.comment=bundle.comment
    with zipfile.ZipFile(dest) as z:
        assert z.comment.decode()==inputs["cobra_version"]
        for name,signature in inputs["label_files"].items():
            if hashlib.sha256(z.read(name)).hexdigest()!=signature:raise ValueError("Wrong annotation for "+name)
        print("Verified",len(inputs["label_files"]),"CoBrALab label maps")

if __name__=="__main__":run()
