"""Edinburgh_NIH10 (CC BY 4.0). Seek through public TAR headers. Retrieve only structural data and labels."""
import io,tarfile,argparse,hashlib,re,zlib
from concurrent.futures import ThreadPoolExecutor
from . import DATA,WORK,HERE,MAN,load,save,sha
from .papers import P,fetch
from generalize.collect import get

D=DATA/'ED'
INFO=MAN/'edinburgh_index.json'
def meta():
    d=P/'sulci'
    api="https://datashare.ed.ac.uk/server/api/core/"
    pid="72ab8ce0-689f-4b4a-84a3-f885eaad8b1b"
    p=api+"items/"+pid
    import json
    info=json.loads(fetch(d/'edinburgh.json',p))
    assert any("Attribution 4.0" in a["value"] for k,z in info["metadata"].items() if "rights" in k for a in z)
    bd=json.loads(fetch(d/'ed-bundles.json',p+"/bundles?size=40"))
    bid=next(o['uuid'] for o in bd['_embedded']['bundles'] if o['name']=='ORIGINAL')
    crt=json.loads(fetch(d/'ed-streams.json',api+"bundles/"+bid+"/bitstreams?size=100"))
    g=crt['_embedded']['bitstreams'][0]
    assert g['name']=='Edinburgh_NIH10.tar'
    return g['_links']['content']['href'],g['sizeBytes'],g['checkSum']['value']
def grab(start,n):
    url,total,checksum=meta()
    data,etag,_=get([url],start,start+n,total,ntry=6)
    assert etag==checksum and len(data)==n
    return data
class Access(io.RawIOBase):
    def __init__(self):
        self.pos=0;self.size=meta()[1];self.data=b'';self.base=0
        self.calls=0;self.cache=WORK/'ed_offsets'
        self.cache.mkdir(parents=True,exist_ok=True)
    def tell(self):return self.pos
    def seekable(self):return True
    def readable(self):return True
    def seek(self,offset,whence=0):
        self.pos=(0,self.pos,self.size)[whence]+offset
        return self.pos
    def read(self,n):
        n=min(self.size-self.pos,n)
        if n<1:return b''
        if n>2000000:raise ValueError('Suspiciously long header')
        if not self.base<=self.pos<=self.base+len(self.data)-n:
            self.base=self.pos
            path=self.cache/str(self.base)
            size=min(max(98304,n),self.size-self.base)
            if not path.exists() or path.stat().st_size!=size:
                self.calls+=1
                if self.calls>550:raise RuntimeError("Index request limit")
                path.write_bytes(grab(self.base,size))
            self.data=path.read_bytes()
        offset=self.pos-self.base;self.pos+=n
        return self.data[offset:offset+n]
def index():
    if INFO.exists():print(len(load(INFO)));return
    x=Access();rows=[];D.mkdir(exist_ok=True,parents=True)
    with tarfile.open(fileobj=x,mode='r:') as stream:
        for m in stream:
            if m.isfile():
                if not m.name.startswith("Edinburgh_NIH10/") or '..' in m.name.split('/'):raise ValueError('unexpected name')
                name=m.name.split("/",1)[-1]
                rows.append(dict(name=name,size=m.size,offset=m.offset_data))
                if name=="README.txt":(D/'README.txt').write_bytes(stream.extractfile(m).read())
                if len(rows)<9 or len(rows)%20==0:
                    print(len(rows),name,m.size,round(100*m.offset/x.size,2),flush=True)
                    save(WORK/'ed_progress.json',rows)
    save(INFO,rows,True)
    print(len(rows),"items",x.calls,"additional header reads",flush=True)
def extract(row):
    name=row['name'];p=D/name
    if not p.resolve().is_relative_to(D.resolve()) or not 0<row['size']<400000000:raise ValueError(name)
    p.parent.mkdir(exist_ok=True,parents=True)
    receipt=p.with_name(p.name+'.verified.json')
    if p.exists() and receipt.exists():
        assert sha(p)==load(receipt)['sha']
        return
    raw=bytearray()
    for j in range(0,row['size'],4*1024**2):
        n=min(row['size']-j,4*1024**2)
        chunk=p.with_name(p.name+str(j)+'.part')
        if not chunk.exists() or chunk.stat().st_size!=n:chunk.write_bytes(grab(row['offset']+j,n))
        raw.extend(chunk.read_bytes())
    assert len(raw)==row['size']
    if name.endswith('.nii.gz'):
        z=zlib.decompressobj(16+zlib.MAX_WBITS)
        out=z.decompress(raw,230000000)
        assert z.eof and out[344:347]==b'n+1'
    p.write_bytes(raw)
    save(receipt,dict(member=row,archive=meta()[2],sha=sha(p)),True)
    for j in range(0,row['size'],4*1024**2):p.with_name(p.name+str(j)+'.part').unlink()
def select(pattern,n=1,partial=False):
    source=INFO if (INFO.exists() or not partial) else WORK/'ed_progress.json'
    rows=load(source)
    mapping={r['name']:r for r in rows}
    candidates=[]
    for r in rows:
        if not re.fullmatch(pattern,r['name']):continue
        if not r['size'] and r['name'].endswith('_roi.nii'):
            substitute=r['name'].replace('_roi.nii','_segments.nii')
            if substitute not in mapping and partial:continue
            r=mapping[substitute]
            print('Use source contours',substitute,flush=True)
        candidates.append(r)
    print(len(candidates),'items',sum(x['size'] for x in candidates),flush=True)
    assert candidates and sum(x['size'] for x in candidates)<1800000000
    if n==1:
        import time,urllib.error
        for j,f in enumerate(candidates):
            for trial in range(4):
                try:
                    extract(f)
                    break
                except (TimeoutError,ConnectionError,urllib.error.URLError) as e:
                    if trial==3:raise
                    if isinstance(e,urllib.error.HTTPError) and e.code not in (429,502,503,504):raise
                    print("Waiting for server",type(e).__name__,f['name'],flush=True)
                    time.sleep(75*(trial+1))
            if j%8==7:print(j+1,flush=True)
        return
    with ThreadPoolExecutor(n) as pool:
        for k,_ in enumerate(pool.map(extract,candidates)):
            if (k+1)%10==0:print(k+1,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pattern');p.add_argument('--structural', action="store_true")
    p.add_argument('--partial',action='store_true')
    a=p.parse_args()
    if a.structural:
        select(r"(?:sub-\d{3}/anat/sub-\d{3}_T2w\.nii\.gz|derivatives/sub-\d{3}/anat/sub-\d{3}_T1w(?:CoregT2wDifference|_Left(?:Cingulate|SupraMarginal|SuperiorFrontal)Gyrus-(?:Grey|White)MatterBorder_roi)\.nii)",partial=a.partial)
    elif a.pattern:select(a.pattern)
    else:index()
