"""Reproducible independent paired-field stress dataset. Source v3 as deposited, MIT licence."""
import io,json,zipfile,hashlib,urllib.request,urllib.error,re,time
from http.client import IncompleteRead
from . import DATA,WORK,MAN,save,load,sha
from generalize.collect import get
DIR=DATA/'LEIDEN'
META=DIR/'meta.json'
Z=DIR/'paired-v3.zip'
INDEX=DIR/'members.json'
SIZE=1306200424
MD5='6ef65d57134168c7a3df329d09390df3'
def info():
    if not META.exists():
        with urllib.request.urlopen('https://zenodo.org/api/records/15862148',timeout=35) as rsp:
            save(META,json.load(rsp),True)
    d=load(META)
    f=d['files'][0]
    assert f['checksum']=='md5:'+MD5 and f['size']==SIZE and d['metadata']['license']['id']=='mit-license'
    return [f['links']['self'],"https://zenodo.org/records/15862148/files/"+urllib.parse.quote(f['key'])]
def part(start,end):
    p=DIR/f'{start}-{end}.part'
    if not p.exists() or p.stat().st_size!=end-start:
        value,etag,_=get(info(),start,end,SIZE,ntry=5)
        assert len(value)==end-start
        p.write_bytes(value)
    return p
def index():
    import collections
    if not INDEX.exists():
        content=part(SIZE-1500000,SIZE).read_bytes() if not Z.exists() else None
        with zipfile.ZipFile(Z if Z.exists() else io.BytesIO(content)) as archive:
            allrows=[dict(name=i.filename,size=i.file_size,crc=i.CRC) for i in archive.infolist() if not i.is_dir()]
            save(INDEX,allrows,True)
    rows=load(INDEX)
    print(len(rows),collections.Counter(x['name'].split('.')[-1] for x in rows).most_common(7))
    print(*[i['name'].split('/')[-1] for i in rows if i['name'].lower().endswith(('.docx','.pdf','.tsv','.xlsx','.txt','.md'))][:17],sep='\n')
    print(*[r['name'][-105:] for r in rows[:8]],sep='\n')
def linear_download():
    # stream contiguous blocks, commit each 8 MiB and honour the provider's retry interval
    step=8*1024**2
    end=SIZE-1500000
    intervals=[(start,min(start+step,end)) for start in range(0,end,step)]+[(end,SIZE)]
    names=[DIR/f'{i}-{j}.part' for i,j in intervals]
    def exists(q):
        i,j=intervals[q]
        return names[q].is_file() and names[q].stat().st_size==j-i
    consecutive=0
    while True:
        missing=[i for i in range(len(names)) if not exists(i)]
        if not missing:return names
        h=missing[0];tail=h
        while tail+1 in missing and tail<h+7:tail+=1
        start,stop=intervals[h][0],intervals[tail][1]
        try:
            url=info()[1]
            request=urllib.request.Request(url,headers={'Range':f'bytes={start}-{stop-1}','Accept-Encoding':'identity'})
            with urllib.request.urlopen(request,timeout=200) as stream:
                expected=f'bytes {start}-{stop-1}/{SIZE}'
                if stream.status!=206 or stream.headers.get('Content-Range')!=expected:
                    raise ValueError((stream.status,stream.headers.get('Content-Range'),expected))
                for k in range(h,tail+1):
                    i,j=intervals[k]
                    block=stream.read(j-i)
                    if len(block)!=j-i:raise ConnectionError('incomplete chunk')
                    names[k].write_bytes(block)
                    consecutive=0
                    if (k+1)%5==0 or k==tail:print('verified size',k+1,'/',len(names),flush=True)
            time.sleep(3)
        except (TimeoutError,ConnectionError,urllib.error.URLError,IncompleteRead) as err:
            consecutive+=1
            if consecutive>6:raise
            if isinstance(err,urllib.error.HTTPError) and err.code not in (429,502,503,504,500):raise
            delay=min(1200,80*2**(consecutive-1))
            retry=getattr(err,'headers',{}).get('Retry-After','')
            if retry.isdigit():delay=max(delay,int(retry)+2)
            print(type(err).__name__,str(err)[:78],f'waiting {delay}s',flush=True)
            time.sleep(delay)
def download():
    if Z.exists():
        assert hashlib.md5(Z.read_bytes()).hexdigest()==MD5
        return
    info()
    chunks=linear_download()
    h=hashlib.md5();t=DIR/'full.tmp'
    with t.open('wb') as out:
        for p in chunks:
            data=p.read_bytes();h.update(data);out.write(data)
    assert t.stat().st_size==SIZE and h.hexdigest()==MD5
    with zipfile.ZipFile(t) as s:assert s.testzip() is None
    t.replace(Z)
    for p in chunks:p.unlink()
    print('Source archive MD5 and member CRCs verified.')
if __name__=='__main__':
    import sys
    index()
    if '--download' in sys.argv:download()
