"""Public CC0 example, pinned to one Git tree and verified binary blobs."""
import hashlib,json,re,argparse
from pathlib import Path
from . import DATA,WORK
from .collect import get,read,dump,sha
FOLDER=DATA/"prisma"
STAGE=WORK/"prisma"
COMMIT="165428dea0eae88536063894af68686bea686c1c"
REPO="dfsp-spirit/sub-01"
FILES=["raw/sub-01/0001_MR%06d.dcm"%n for n in (1,2,3)]
T1S=["raw/sub-01/0002_MR000004.dcm","bids/sub-01/anat/sub-01_T1w.nii.gz"]
def fetch(ref=False):
    f=FOLDER/"public-tree.json"
    if not f.is_file():dump(f,json.loads(get(f"https://api.github.com/repos/{REPO}/git/trees/{COMMIT}?recursive=1")[0]))
    d=read(f)
    assert not d["truncated"] and d["sha"]==COMMIT
    table={s["path"]:s for s in d["tree"]}
    if ref:assert (STAGE/"committed.json").is_file()
    for key in T1S if ref else FILES:
        out=FOLDER/Path(key).name
        blob=table[key]
        if not out.exists():
            url=f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{key}"
            raw=get([url,f"https://raw.githubusercontent.com/{REPO}/HEAD/{key}"],ntry=5)[0]
        else:raw=out.read_bytes()
        assert len(raw)==blob["size"]
        header=b"blob "+str(len(raw)).encode()+b"\x00"
        if hashlib.sha1(header+raw).hexdigest()!=blob["sha"]:raise ValueError("Source changed")
        if not out.exists():out.write_bytes(raw)
        print(out.name,len(raw),sha(out),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--reference",action="store_true")
    fetch(p.parse_args().reference)
