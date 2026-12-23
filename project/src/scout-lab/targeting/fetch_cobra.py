"""Fetch five paired high-resolution T1 volumes (research-only, follow dataset terms).
Public source https://github.com/CoBrALab/atlases, CC BY-NC-SA 4.0.
The CoBrALab data belong to the evaluation branch, never the fitted model.
"""
from pathlib import Path
import concurrent.futures as cf
import hashlib
import subprocess
import time
import shutil
import tarfile

HERE=Path(__file__).resolve().parent/"data"/"cobra"
URL="https://cobralab.net/files/brains_t1.tar.bz2"
TOTAL=1598285290
CHUNK=4*1024**2

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def part(i):
    start=i*CHUNK
    end=min(start+CHUNK,TOTAL)-1
    target=HERE/f"block{i:04d}.bz2"
    if target.is_file() and target.stat().st_size==end-start+1:
        return target
    p=target.with_suffix(".tmp")
    h=target.with_suffix(".hdr")
    for attempt in range(7):
        r=subprocess.run(["curl","-fsSL","--connect-timeout","18","--max-time","185","--max-filesize",str(CHUNK),
                          "--range",f"{start}-{end}",URL,"-D",str(h),"-o",str(p)],capture_output=True)
        if (not r.returncode and p.stat().st_size==end-start+1
            and f"bytes {start}-{end}/{TOTAL}" in h.read_text().lower()):
            p.replace(target)
            h.unlink(missing_ok=True)
            return target
        time.sleep(3+attempt*2)
    raise IOError(f"Missing block {i}")

def unpack(archive):
    # Whitelisted members only. Stream through compressed data, validate BZIP2 as we read.
    with tarfile.open(archive,"r|bz2") as stream:
        for entry in stream:
            name=Path(entry.name).name
            if name not in {f"brain{i}_t1.mnc" for i in range(1,6)} or not entry.isfile(): continue
            out=HERE/name
            if out.is_file() and out.stat().st_size==entry.size: continue
            tmp=out.with_suffix(".incomplete")
            with stream.extractfile(entry) as fr,tmp.open("wb") as fw:
                shutil.copyfileobj(fr,fw)
            assert tmp.stat().st_size==entry.size
            tmp.replace(out)
            print(out.name,sha(out),flush=True)

def fetch():
    HERE.mkdir(exist_ok=True,parents=True)
    archive=HERE/"brains_t1.tar.bz2"
    if not archive.is_file():
        n=(TOTAL+CHUNK-1)//CHUNK
        with cf.ThreadPoolExecutor(max_workers=5) as pool:
            tasks=[pool.submit(part,i) for i in range(n)]
            for k,task in enumerate(cf.as_completed(tasks),1):
                task.result()
                if k%12==0 or k==n: print("T1 blocks",k,"/",n,flush=True)
        with archive.with_suffix(".assembling").open("wb") as f:
            for task in tasks:
                f.write(task.result().read_bytes())
        assert archive.with_suffix(".assembling").stat().st_size==TOTAL
        archive.with_suffix(".assembling").replace(archive)
        for task in tasks:
            task.result().unlink(missing_ok=True)
    print(archive.name,sha(archive),flush=True)
    unpack(archive)

if __name__=="__main__":
    fetch()
