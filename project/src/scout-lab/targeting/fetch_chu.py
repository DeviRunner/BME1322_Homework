"""Selected public ZIP members, verified by range and ZIP CRC. No image uploads.

Chu et al., Sci Data 2025, DOI 10.1038/s41597-025-04586-9.
Figshare+ 10.25452/figshare.plus.26075713.v1. 7T only, two figure IDs.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib,io,json,struct,time,zipfile,zlib
from pathlib import Path
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent/"data"/"chu"
FILES={"hippo":(50052801,11940792933),"7T":(47194810,29740421204)}
BLOCK=4*1024**2

def read_remote(key,start,end):
    num,total=FILES[key]
    assert 0<=start<end<=total
    url=f"https://ndownloader.figshare.com/files/{num}"
    for attempt in range(7):
        try:
            r=Request(url,headers={"Range":f"bytes={start}-{end-1}"})
            with urlopen(r,timeout=90) as stream:
                if stream.status!=206 or stream.headers.get('Content-Range')!=f"bytes {start}-{end-1}/{total}":
                    raise ValueError("Unexpected response to byte range")
                data=stream.read(end-start+1)
                if len(data)!=end-start:raise ValueError("Truncated response")
                return data
        except Exception as e:
            if attempt==6:raise
            print(key,start,attempt+1,type(e).__name__,flush=True)
            time.sleep(min(4*(attempt+1),22))

class ArchiveTail(io.BytesIO):
    def __init__(self,raw,size):
        super().__init__(raw)
        self.bias=size-len(raw)
    def seek(self,i,whence=0):
        return super().seek(i if whence else i-self.bias,whence)+self.bias
    def tell(self):return super().tell()+self.bias

def directory(key):
    HERE.mkdir(parents=True,exist_ok=True)
    _,size=FILES[key]
    path=HERE/(key+".dir")
    if not path.exists():path.write_bytes(read_remote(key,size-262144,size))
    with zipfile.ZipFile(ArchiveTail(path.read_bytes(),size)) as z:
        files=[x for x in z.infolist() if not x.is_dir()]
    return files

def get_member(key,item,out,pool):
    target=HERE/out
    if target.exists() and target.stat().st_size==item.file_size:
        if zlib.crc32(target.read_bytes())==item.CRC:return
        raise ValueError("Local file with wrong CRC "+target.name)
    tmp=HERE/"blocks"
    tmp.mkdir(parents=True,exist_ok=True)
    start=item.header_offset
    end=start+item.compress_size+1024
    end=min(end,FILES[key][1])
    def part(i):
        pos=tmp/f"{key}-{i:012d}.part"
        last=min(i+BLOCK,end)
        if not pos.exists() or pos.stat().st_size!=last-i:
            data=read_remote(key,i,last)
            pos.write_bytes(data)
        return pos
    tasks=[pool.submit(part,i) for i in range(start,end,BLOCK)]
    for j,f in enumerate(as_completed(tasks),1):
        f.result()
        if j%28==0:print(out,j,"/",len(tasks),flush=True)
    # For very large members stream inflation instead of allocating the uncompressed zip.
    head=tasks[0].result().read_bytes()
    if not head.startswith(b"PK\x03\x04"):raise ValueError("ZIP local header not found")
    offset=30+sum(struct.unpack_from("<HH",head,26))
    if offset>1024:raise ValueError("Local ZIP header exceeds bounds")
    name=head[30:30+struct.unpack_from("<H",head,26)[0]].decode('utf8')
    if name!=item.filename:raise ValueError("Unexpected member name")
    assert item.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
    unzip=zlib.decompressobj(-15) if item.compress_type else None
    nbytes=0
    crc=0
    remaining=item.compress_size
    work=target.with_suffix(target.suffix+".part")
    sha=hashlib.sha256()
    with work.open("wb") as stream:
        for i,f in enumerate(tasks):
            x=f.result().read_bytes()
            if i==0:x=x[offset:]
            x=x[:remaining]
            remaining-=len(x)
            if unzip:x=unzip.decompress(x)
            nbytes+=len(x)
            if nbytes>item.file_size:raise ValueError("Invalid length")
            crc=zlib.crc32(x,crc)
            sha.update(x)
            stream.write(x)
    assert not remaining and crc==item.CRC and nbytes==item.file_size
    work.replace(target)
    for f in tasks:f.result().unlink(missing_ok=True)
    print(item.filename,"crc",hex(crc),"sha256",sha.hexdigest(),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--which",choices=["dir","hippo","7T"],default="dir")
    p.add_argument("--figure1",action="store_true",help="Also verify the two original T2w alternatives for Fig. 1 in subject 10 (7T only)")
    args=p.parse_args()
    if args.figure1 and args.which!="7T":p.error("Use --figure1 with --which 7T")
    if args.which=="dir":
        for key in FILES:
            rows=directory(key)
            print(key,len(rows))
            for f in rows:
                if ("sub-12" in f.filename or "s12_" in f.filename) and ("func/" not in f.filename):
                    print(f.filename,f.file_size,f.compress_size)
        return
    rows=directory(args.which)
    with ThreadPoolExecutor(max_workers=5) as pool:
        for num in [12,10]:
            if args.which=="hippo":
                for side in ["L","R"]:
                    name=f"sub-{num}-{side}.nii.gz"
                    get_member("hippo",next(v for v in rows if v.filename.endswith("/"+name)),name,pool)
                name=f"t2_s{num}_0.7.nii"
                get_member("hippo",next(v for v in rows if v.filename.endswith("/"+name)),name,pool)
            else:
                targets=[v for v in rows if f"sub-{num}/anat/" in v.filename and ("T1w." in v.filename or v.filename.endswith("T2w.json"))]
                if args.figure1 and num==10:
                    extra=[v for v in rows if f"sub-{num}/anat/" in v.filename and v.filename.endswith("_T2w.nii.gz")]
                    if len(extra)!=2:raise ValueError("BIDS T2w naming mismatch")
                    targets.extend(extra)
                if not targets:raise ValueError("BIDS naming mismatch")
                for v in targets:get_member("7T",v,Path(v.filename).name,pool)
        if args.which=="hippo":
            get_member("hippo",next(v for v in rows if v.filename.endswith("subfield label.txt")),"labels.txt",pool)

if __name__=="__main__":main()
