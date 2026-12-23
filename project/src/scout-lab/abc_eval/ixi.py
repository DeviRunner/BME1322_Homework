"""Only fetch tar member headers and the chosen NIfTI files; no archive extraction."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from collections import Counter
import argparse,tarfile,re,zlib,hashlib
from . import ROOT,DATA,MAN,HERE,save,load,sha
from generalize.collect import get,IXI
SITES=("Guys","HH","IOP")
TAR={"T1":4840816640,"T2":3853445120,"PD":4068966400}
def url(contrast):return IXI+"IXI-"+contrast+".tar"
def index_path(c):return DATA/("ixi-"+c+"-index.json")
def cat(c):return load(index_path(c))
def index(c,stop):
    f=index_path(c)
    entries=cat(c) if f.exists() else (load(ROOT/"generalize/data/ixi-index.json") if c=="T1" else [])
    position=entries[-1]["next"] if entries else 0
    if entries and not f.exists():save(f,entries)
    while position<TAR[c] and len(entries)<stop:
        raw,etag,_=get(url(c),position,position+512,TAR[c],ntry=11)
        if raw==bytes(512):break
        member=tarfile.TarInfo.frombuf(raw,"utf8","strict")
        name=Path(member.name).name
        match=re.fullmatch(r"(IXI\d+)-(Guys|HH|IOP)-(.+)-"+c+r"\.nii\.gz",name)
        if not match or not member.isfile() or not (150000<member.size<55000000):raise ValueError((position,name))
        if entries:assert entries[0]["etag"]==etag
        pos=position+512
        position=pos+((member.size+511)//512)*512
        entries.append(dict(id=match[1],site=match[2],name=name,offset=pos,size=member.size,next=position,etag=etag))
        save(f,entries)
        if len(entries)%25==0:print(c,len(entries),entries[-1]["id"],Counter(r["site"] for r in entries),flush=True)
    print("Indexed",c,len(entries),entries[-1]["id"],flush=True)
def file(i,c):
    return DATA/"ixi"/c/(i+".nii.gz")
def fetch_ixi(t):
    c,i=t
    a=[e for e in cat(c) if e["id"]==i]
    assert len(a)==1,(c,i)
    e=a[0]
    out=file(i,c)
    return download(out,url(c),e["offset"],e["size"],TAR[c],e["etag"])
def download(out,urls,offset,size,total,etag):
    out.parent.mkdir(parents=True,exist_ok=True)
    f=out.with_suffix(".sha.json")
    if out.is_file() and f.exists():
        v=load(f)
        assert sha(out)==v["sha"] and size==v["size"] and etag==v["etag"]
        return
    parts=[]
    step=4*1024**2
    for start in range(0,size,step):
        s=min(size-start,step)
        tmp=out.with_name(out.name+"."+str(start)+".part")
        if not tmp.is_file() or tmp.stat().st_size!=s:
            blob,ver,_=get(urls,offset+start,offset+start+s,total,ntry=10)
            if etag!=ver:raise ValueError("Different ETag")
            tmp.write_bytes(blob)
        parts.append(tmp)
    full=b"".join(f.read_bytes() for f in parts)
    assert len(full)==size
    if total==size and re.fullmatch("[a-f0-9]{32}",etag):assert hashlib.md5(full).hexdigest()==etag
    z=zlib.decompressobj(16+zlib.MAX_WBITS)
    un=z.decompress(full,250000000)
    assert z.eof and not z.unused_data and un[344:347]==b"n+1"
    del un
    tmp=out.with_suffix(".partial")
    tmp.write_bytes(full);tmp.replace(out)
    save(f,dict(sha=sha(out),size=size,etag=etag,offset=offset,archive_size=total,origin=urls))
    # Remove only our validated download fragments.
    for q in parts:q.unlink()
def download_batch(func,items,workers):
    failed=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks={pool.submit(func,item):item for item in items}
        for i,f in enumerate(as_completed(tasks),1):
            if f.exception():
                print("Failed",tasks[f],str(f.exception())[:170],flush=True)
                failed.append(tasks[f])
            if i%8==0 or i==len(tasks):print(i,"of",len(tasks),"processed",len(failed),"failed",flush=True)
    if failed:raise RuntimeError(str(failed)[:280])
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("op",choices=["index","fetch"])
    p.add_argument("--contrast",nargs="+",choices=list(TAR),default=list(TAR))
    p.add_argument("--count",type=int,default=445)
    p.add_argument("--split",nargs="+",default=["train","valid","reg"])
    p.add_argument("--workers",type=int,default=4)
    args=p.parse_args()
    if args.op=="index":
        with ThreadPoolExecutor(3) as pool:
            futures=[pool.submit(index,c,args.count) for c in args.contrast]
            for f in futures:f.result()
    else:
        group=load(MAN/"subjects.json")["inputs"]
        tasks=[(u["contrast"],u["id"]) for u in group if u["origin"]=="ixi" and u["split"] in args.split and u["contrast"] in args.contrast]
        download_batch(fetch_ixi,tasks,args.workers)
