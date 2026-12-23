"""Fixed public study images. Original ZIP member CRC and Zenodo MD5 checks."""
import argparse,hashlib,tarfile,io,zlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .papers import P
from . import DATA,MAN,save,load,sha
from .ixi import download_batch
from generalize.collect import get
from targeting import fetch_chu as fzip
UNC=DATA/"UNC"
THA=DATA/"THA"
def unc(i,c="T1",ses="2"):return UNC/(f"UNC{i:02d}_s{ses}_{c}.nii.gz")
def chen(steps,workers):
    fzip.HERE=UNC
    fzip.FILES["chen"]=(41605158,4532847420)
    UNC.mkdir(exist_ok=True,parents=True)
    index=UNC/"chen.dir"
    if not index.exists() and (P/"pair/pair.dir").exists():index.write_bytes((P/"pair/pair.dir").read_bytes())
    table={r.filename:r for r in fzip.directory("chen") if r.filename.startswith("dataset/")}
    entries={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for modality in steps:
            for n in range(1,11):
                for s in (("1","2") if modality in ("T1","mask") else ("2",)):
                    k=f"sub-{n:02d}"
                    stem=f"{k}/ses-{s}/anat/"
                    if modality=="mask":entry="dataset/Aligned/"+stem+"aseg.nii.gz"
                    elif modality=="aligned3":entry="dataset/Aligned/"+f"{k}/ses-1/anat/{k}_ses-1_T1w_defaced_registered.nii.gz"
                    else:entry="dataset/Nifti/"+stem+f"{k}_ses-{s}_{modality}w_defaced.nii.gz"
                    obj=table[entry];dst=unc(n,modality,s)
                    fzip.get_member("chen",obj,dst.name,pool)
                    entries[dst.name]=dict(filename=entry,crc32=obj.CRC,bytes=obj.file_size,sha=sha(dst))
    save(MAN/("unc-"+"-".join(steps)+".json"),entries,True)
def thal(i):return THA/f"THA{i:02d}"
def subject_tha(row):
    i=int(row['key'].split(".")[0][4:])
    save_to=thal(i)
    complete=save_to/"members.json"
    if complete.exists():
        assert all(sha(save_to/t)==h for t,h in load(complete).items())
        return
    save_to.mkdir(exist_ok=True,parents=True)
    total=row["size"]
    parts=[]
    for j in range(0,total,4*1024**2):
        name=save_to/(str(j)+".part")
        end=min(total,j+4*1024**2)
        if not name.exists() or name.stat().st_size!=end-j:
            data=get([row['links']['self'],"https://zenodo.org/records/5044472/files/"+row['key']],j,end,total,ntry=8)[0]
            name.write_bytes(data)
        parts.append(name)
    raw=b"".join(p.read_bytes() for p in parts)
    assert len(raw)==total and hashlib.md5(raw).hexdigest()==row['checksum'].split(':')[1]
    logs={}
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as t:
        for e in t:
            if not e.isfile() or not e.name.endswith(".nii.gz") or Path(e.name).name.startswith("."):continue
            p=Path(e.name)
            if p.is_absolute() or '..' in p.parts or not (0<e.size<160000000):raise ValueError("Unsafe path")
            rel=Path("rois")/p.name if any("rois" in v for v in p.parts) else Path(p.name)
            f=save_to/rel
            if rel.as_posix() in logs:raise ValueError("Duplicate target")
            f.parent.mkdir(exist_ok=True,parents=True)
            f.write_bytes(t.extractfile(e).read())
            logs[rel.as_posix()]=sha(f)
    if len(logs)<5:raise ValueError("Incomplete archive")
    save(complete,logs)
    print(i,len(logs),[p for p in logs if not p.startswith("rois/")][:2],flush=True)
    for p in parts:p.unlink()
def thalamus(workers):
    meta=load(P/"thala/5044472.json")
    files=sorted(meta["files"],key=lambda f:f["key"])
    assert len(files)==9
    download_batch(subject_tha,files,workers)
    save(MAN/"thalamus.json",{f"THA{i:02d}":load(thal(i)/"members.json") for i in range(1,10)},True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("dataset",choices=["UNC","THA"])
    p.add_argument("--steps",nargs="+",default=["T1","mask"],choices=["T1","mask","T2","aligned3"])
    p.add_argument("--workers",type=int,default=3)
    a=p.parse_args()
    if a.dataset=="UNC":chen(a.steps,a.workers)
    else:thalamus(a.workers)
