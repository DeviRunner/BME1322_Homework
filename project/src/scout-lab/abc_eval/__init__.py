"""Independent A/B/C registration and planning benchmarks, research simulation only."""
from pathlib import Path
import hashlib,json,datetime
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
DATA=HERE/"data"
WORK=HERE/"work"
OUT=HERE/"results"
MODELS=HERE/"models"
MAN=HERE/"manifests"
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def read(p):return Path(p).read_text(encoding="utf-8-sig")
def load(p):return json.loads(read(p))
def save(p,v,lock=False):
    p=Path(p)
    def encoder(x):
        if hasattr(x,"tolist"):return x.tolist()
        if isinstance(x,Path):return x.as_posix()
        raise TypeError(type(x))
    text=json.dumps(v,indent=2,ensure_ascii=False,default=encoder,allow_nan=False)+"\n"
    if lock and p.exists():
        if load(p)!=json.loads(text):raise RuntimeError("Locked data differ: "+str(p))
        return
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_name(p.name+".tmp")
    tmp.write_text(text,encoding="utf-8",newline="\n")
    tmp.replace(p)
def sign(paths):return {Path(p).relative_to(ROOT).as_posix():sha(p) for p in paths}
def verify_files(manifest):
    for k,h in manifest.items():
        if sha(ROOT/k)!=h:raise RuntimeError("Hash mismatch: "+k)
