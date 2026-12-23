"""Read only public IXI archive headers and selected open research T1 data.
All inputs stay here; training never sends images to a remote service."""
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
import json,hashlib,re,time,tarfile,zlib,gzip,os,struct,sys,argparse
from pathlib import Path
from . import DATA,HERE

IXI="https://biomedic.doc.ic.ac.uk/brain-development/downloads/IXI/"
TAR=IXI+"IXI-T1.tar"
SIZE=4840816640
S3=("https://s3.us-east-1.amazonaws.com/openneuro.org/ds000030/","https://s3.amazonaws.com/openneuro.org/ds000030/")
SITES=["Guys","HH","IOP"]
CAT=DATA/"ixi-index.json"
INDEX=HERE/"cohort.json"
def dump(path,obj):
    path.parent.mkdir(exist_ok=True,parents=True)
    w=path.with_name(path.name+".pending")
    w.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf8")
    w.replace(path)
def read(p):return json.loads(p.read_text(encoding="utf8"))
def sha(f):
    with open(f,"rb") as h:return hashlib.file_digest(h,'sha256').hexdigest()
def get(urls,start=None,stop=None,total=None,ntry=7,limit=25000000):
    if isinstance(urls,str):urls=(urls,)
    header={"Accept-Encoding":"identity"}
    if start is not None:header["Range"]=f"bytes={start}-{stop-1}"
    for attempt in range(ntry):
        try:
            url=urls[attempt%len(urls)]
            with urlopen(Request(url,headers=header),timeout=55) as r:
                etag=r.headers.get("ETag","").strip('"')
                if start is not None:
                    if r.status!=206:raise ValueError("Server did not return partial data")
                    span=r.headers.get("Content-Range","")
                    if not span.startswith(f"bytes {start}-{stop-1}/"):raise ValueError("Range mismatch "+span[:80])
                    size=int(span.rsplit("/",1)[1])
                    if total is not None and size!=total:raise ValueError("Archive has changed")
                    data=r.read(stop-start+1)
                    if len(data)!=stop-start:raise IOError("Short read")
                else:
                    if r.status!=200:raise ValueError("Unexpected status "+str(r.status))
                    data=r.read(limit+1);size=len(data)
                    if not data or size>limit:raise ValueError("Size limit")
                return data,etag,size
        except Exception as e:
            if attempt==ntry-1:raise
            if attempt in (2,5):print('retry',url.split('/')[-1],start,type(e).__name__,str(e)[:92],flush=True)
            time.sleep(min(.45*2**attempt,6))
def meta(tag):
    DATA.mkdir(exist_ok=True,parents=True)
    for name in (["IXI.xls"] if tag=="ixi" else ["participants.tsv","dataset_description.json","README","CHANGES"]):
        path=DATA/name
        if path.exists():continue
        sources=IXI+name if tag=="ixi" else [u+name for u in S3]
        raw,etag,size=get(sources,limit=2000000)
        if tag=="ixi":assert size==210432 and raw.startswith(b"\xd0\xcf\x11\xe0")
        if tag=="ucla" and re.fullmatch("[a-f0-9]{32}",etag):
            assert hashlib.md5(raw).hexdigest()==etag
        path.write_bytes(raw)
        print(name,len(raw),flush=True)
def index(stop=36):
    meta("ixi")
    items=read(CAT) if CAT.is_file() else []
    cnt=Counter(i["site"] for i in items)
    pos=items[-1]["next"] if items else 0
    while min(cnt[k] for k in SITES)<stop and pos<SIZE:
        b,etag,_=get(TAR,pos,pos+512,SIZE,ntry=12)
        if b==bytes(512):break
        h=tarfile.TarInfo.frombuf(b,'utf8','strict')
        match=re.fullmatch(r"(IXI\d+)-(Guys|HH|IOP)-(.+)-T1\.nii\.gz",Path(h.name).name)
        end=pos+512+512*((h.size+511)//512)
        if not match or not h.isfile() or not 100000<h.size<60000000:raise ValueError((pos,h.name,h.size))
        item=dict(id=match[1],site=match[2],name=h.name,offset=pos+512,size=h.size,next=end,etag=etag)
        if items and items[0]["etag"]!=etag:raise RuntimeError("IXI archive has changed")
        items.append(item);pos=end;cnt[match[2]]+=1
        dump(CAT,items)
        if len(items)%10==0:print("IXI headers",len(items),dict(cnt),flush=True)
    print("indexed",len(items),dict(cnt),flush=True)
def location(row):
    return DATA/"T1"/(row['id']+".nii.gz")
def acquire(row):
    ix=row['site'] in SITES
    target=location(row)
    target.parent.mkdir(parents=True,exist_ok=True)
    key=row['id']
    proof=target.with_suffix(".sha.json")
    if proof.exists() and target.is_file():
        if sha(target)!=read(proof)["sha"]:raise ValueError("Cached file changed "+key)
        return
    start=row.get("offset",0)
    if ix:
        urls=[TAR];total=SIZE;size=row["size"];etag=row["etag"]
    else:
        urls=[x+row["name"] for x in S3]
        _,etag,total=get(urls,0,512)
        size=total
    assert 100000<size<60000000
    parts=[]
    for rel in range(0,size,4*1024*1024):
        n=min(size-rel,4*1024*1024)
        part=target.parent/(key+f".{rel}.part")
        if not part.is_file() or part.stat().st_size!=n:
            b,e,_=get(urls,start+rel,start+rel+n,total,ntry=10)
            if etag!=e:raise ValueError("ETag mismatch at "+key)
            part.write_bytes(b)
        parts.append(part)
    blob=b"".join(p.read_bytes() for p in parts)
    assert len(blob)==size and blob.startswith(b"\x1f\x8b")
    if not ix and re.fullmatch("[0-9a-f]{32}",etag):assert hashlib.md5(blob).hexdigest()==etag
    # Inflating the full member validates gzip CRC and uncompressed length.
    info=zlib.decompressobj(16+zlib.MAX_WBITS)
    arr=info.decompress(blob,220000000)
    assert info.eof and not info.unused_data and len(arr)>=352 and arr[344:347]==b"n+1"
    del arr
    stage=target.with_suffix(".pending")
    stage.write_bytes(blob);stage.replace(target)
    dump(proof,dict(sha=sha(target),bytes=len(blob),etag=etag,name=row["name"],gzip_crc=hex(int.from_bytes(blob[-8:-4],"little"))))
    for p in parts:p.unlink(missing_ok=True)
    print('verified',row['site'],key,size,flush=True)
def download(group,workers):
    files=read(HERE/("selection_"+group+".json"))
    assert len({r["id"] for r in files})==len(files)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs={pool.submit(acquire,r):r['id'] for r in files}
        errors=[]
        for job in as_completed(jobs):
            try:job.result()
            except Exception as e:print('failed',jobs[job],e,flush=True);errors.append(jobs[job])
    if errors:raise ValueError("Re-run for "+str(errors))
    print(group,len(files),"complete")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("what",choices=["index","ucla-meta","ixi","ucla"])
    p.add_argument("--count",default=36,type=int)
    p.add_argument("--workers",default=4,type=int)
    args=p.parse_args()
    if args.what=="index":index(args.count)
    elif args.what=="ucla-meta":meta("ucla")
    else:download(args.what,args.workers)
