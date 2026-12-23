"""Retrieve public native-space SNSX scans, AFIDs and the matching atlas. No authentication."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import os
import shutil
import subprocess
import time
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data"
MIRRORS = ["https://s3.us-east-1.amazonaws.com/openneuro.org/", "https://s3.amazonaws.com/openneuro.org/"]
TEMPLATE = "https://templateflow.s3.amazonaws.com/tpl-MNI152NLin6Asym/tpl-MNI152NLin6Asym_res-01_"
AFID = "https://raw.githubusercontent.com/afids/tpl-MNI152NLin6Asym/3fe7da44a7ce069a08ec4066723ef7e6b816583c/tpl-MNI152NLin6Asym_res-01_desc-groundtruth_afids.fcsv"
CHUNK = 4 * 1024 * 1024


def digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def get(url, path, interval=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("curl"):
        cmd = ["curl", "-fsSL", "--connect-timeout", "18", "--max-time", "240",
               "--speed-limit", "4000", "--speed-time", "27"]
        if interval:
            cmd += ["--range", "%d-%d" % interval]
        cp = subprocess.run(cmd+[url, "-o", str(path)], capture_output=True, timeout=255)
        if cp.returncode:
            raise IOError(cp.stderr.decode(errors="replace")[:165])
    else:
        header = {"Range": "bytes=%d-%d" % interval} if interval else {}
        with urlopen(Request(url, headers=header), timeout=90) as r, path.open("wb") as f:
            shutil.copyfileobj(r, f)
    if interval and path.stat().st_size != interval[1]-interval[0]+1:
        raise IOError("Incorrect byte range")


def part(path, urls, interval=None, tries=6):
    if interval and path.exists() and path.stat().st_size == interval[1]-interval[0]+1:
        return
    for i in range(tries):
        try:
            dest = path.with_name(path.name+".download")
            if not interval:
                get(urls[i % len(urls)],dest)
            else:
                start,end=interval
                total=end-start+1
                received=dest.stat().st_size if dest.exists() else 0
                if received>total:
                    dest.unlink()
                    received=0
                while received<total:
                    # Smaller requests also allow resuming after a proxy timeout.
                    span=min(total-received,1536*1024)
                    piece=dest.with_suffix(".transfer")
                    get(urls[i % len(urls)],piece,(start+received,start+received+span-1))
                    with dest.open("ab") as stream:
                        stream.write(piece.read_bytes())
                    piece.unlink()
                    received+=span
            dest.replace(path)
            return
        except (OSError, subprocess.TimeoutExpired) as e:
            if i == tries-1:
                raise
            print("retry", path.name, str(e)[:90], flush=True)
            time.sleep(min(i+1,5))


def manifest():
    xml = CACHE/"metadata/snsx.xml"
    if not xml.is_file():
        part(xml, [url[:-1]+"?list-type=2&prefix=ds004470/&max-keys=1000" for url in MIRRORS])
    rows = ET.parse(xml).getroot().findall("{*}Contents")
    items = []
    for e in rows:
        key=e.findtext("{*}Key")
        if not (key.endswith("_T1w.nii.gz") or key.endswith("_desc-groundtruth_afids.fcsv")
                or key.split("/")[-1] in {"LICENSE","README","CHANGES"} or key=="ds004470/dataset_description.json"):
            continue
        name=key.split("/")[-1]
        if name.startswith("sub-"):
            name=name.split("_")[0] + ("_T1w.nii.gz" if key.endswith(".gz") else "_afids.fcsv")
        items.append(dict(name=name,key=key,md5=e.findtext("{*}ETag").strip('"'),size=int(e.findtext("{*}Size"))))
    assert len([x for x in items if x["name"].endswith("gz")])==32
    return items


def file_ok(path, size, md5):
    return path.is_file() and path.stat().st_size == size and digest(path,"md5")==md5


def acquire(item, pool):
    dest=CACHE/"ds004470"/item["name"]
    size=item["size"]
    if file_ok(dest,size,item["md5"]):
        return dest
    urls=[url+item["key"] for url in MIRRORS]
    work=dest.with_suffix(".partial")
    parts=[]
    if size<CHUNK:
        part(work,urls)
    else:
        tasks=[]
        for start in range(0,size,CHUNK):
            p=dest.with_suffix(f".part{start//CHUNK}")
            parts.append(p)
            tasks.append(pool.submit(part,p,urls,(start,min(size,start+CHUNK)-1)))
        for f in tasks:
            f.result()
        with work.open("wb") as out:
            for p in parts:
                with p.open("rb") as f:
                    shutil.copyfileobj(f,out)
    if not file_ok(work,size,item["md5"]):
        for p in parts:
            p.unlink(missing_ok=True)
        raise ValueError("Unexpected S3 ETag for "+dest.name+"; rerun with clean ranges")
    work.replace(dest)
    for p in parts:
        p.unlink(missing_ok=True)
    print("verified",dest.name,size,flush=True)
    return dest


def atlas():
    path=CACHE/"atlas"
    for name,url,sha in [
        ("T1w.nii.gz",TEMPLATE+"T1w.nii.gz","f675946c0a077e0682885c3d6085f10acb0dd22b2274a6cbbf04969c08a77258"),
        ("brain.nii.gz",TEMPLATE+"desc-brain_mask.nii.gz","6d540075dac093fa5070a929dc5ea52795d54cc9ab57fe1272086dc70314b428"),
        ("afids.fcsv",AFID,"03ff4f63a1cd123a67e4a270e6ffda8651409a268022b9d0085bee53d72bb94c")
    ]:
        f=path/name
        if not f.exists():
            part(f,[url])
        if sha and digest(f)!=sha:
            raise ValueError("Wrong template version for "+name)
        print("atlas",name,digest(f))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=32)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--subjects",nargs="+")
    args=parser.parse_args()
    atlas()
    items=manifest()
    ids=sorted(j["name"].split("_")[0] for j in items if j["name"].endswith("gz"))
    selected=set(args.subjects or ids[:args.limit])
    if not selected.issubset(ids):
        raise ValueError("Check subject IDs, e.g. sub-C001")
    data=[m for m in items if not m["name"].startswith("sub-") or m["name"].split("_")[0] in selected]
    data.sort(key=lambda x:x["name"])
    failed=[]
    with ThreadPoolExecutor(max_workers=args.workers) as parts, ThreadPoolExecutor(max_workers=3) as files:
        futures={files.submit(acquire,m,parts):m["name"] for m in data}
        for f in as_completed(futures):
            try:
                f.result()
            except Exception as e:
                print("ERROR",futures[f],str(e)[:190])
                failed.append(futures[f])
    if failed:
        raise RuntimeError("Re-run to resume "+repr(failed))
    print("Finished",len(selected),"subjects.")


if __name__=="__main__":
    main()

