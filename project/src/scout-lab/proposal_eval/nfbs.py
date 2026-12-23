"""Read-only import of the 125 T1/mask pairs from the official NFBS download."""
import csv, hashlib, json, re, struct, tarfile, shutil
from pathlib import Path
import numpy as np
import nibabel as nib
BASE=Path(__file__).parent
LOC=BASE/'local'
URL='https://fcp-indi.s3.amazonaws.com/data/Projects/RocklandSample/NFBS_Dataset.tar.gz'
LEN=1751464473
ETAG="5dc8a0b192c44c51d82fc6611f1cf5f1-209"
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def verify(p):
    assert p.stat().st_size==LEN
    h=hashlib.sha256();parts=[]
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8*2**20),b''):
            h.update(b);parts.append(hashlib.md5(b).digest())
    # Integrity check using the publisher's multipart S3 ETag.
    full=hashlib.md5(b''.join(parts)).hexdigest()+'-'+str(len(parts))
    print('download:',full,h.hexdigest(),flush=True)
    assert full==ETAG
    return h.hexdigest()

def prepare():
    p=LOC/'download/NFBS_Dataset.tar.gz'
    if not p.exists():
        import urllib.request
        p.parent.mkdir(exist_ok=True,parents=True)
        urllib.request.urlretrieve(URL,p)
    check=verify(p)
    out=LOC/'nfbs'
    output={}
    with tarfile.open(p,mode='r|gz') as tar:
        for entry in tar:
            if not entry.isfile():continue
            m=re.fullmatch(r'sub-(A[0-9]+)_ses-NFB[0-9]+_T1w(_brainmask)?\.nii\.gz',Path(entry.name).name)
            if not m:continue
            sid=m[1];kind='mask' if m[2] else 't1'
            dest=out/kind/(sid+'.nii.gz')
            assert kind not in output.setdefault(sid,{})
            dest.parent.mkdir(exist_ok=True,parents=True)
            if not dest.exists() or dest.stat().st_size!=entry.size:
                with tar.extractfile(entry) as src, dest.open('wb') as f:shutil.copyfileobj(src,f)
            assert dest.stat().st_size==entry.size
            output[sid][kind]={'name':entry.name,'sha256':sha(dest)}
    print('participants',len(output),flush=True)
    assert len(output)==125
    development=json.loads((BASE.parent/'abc_eval/manifests/images.json').read_text(encoding='utf8'))
    known_ids={r['id'] for r in development}
    known_files={r['sha'] for r in development}
    keys=set()
    for sid,r in sorted(output.items()):
        assert set(r)=={'t1','mask'} and sid not in known_ids and r['t1']['sha256'] not in known_files|keys
        keys.add(r['t1']['sha256'])
        a,b=[nib.load(out/k/(sid+'.nii.gz')) for k in ('t1','mask')]
        assert a.shape==b.shape and len(a.shape)==3 and np.allclose(a.affine,b.affine,atol=1e-4)
        r['shape']=list(a.shape);r['world']=a.affine.tolist()
        r['resolution']=np.linalg.norm(a.affine[:3,:3],axis=0).tolist()
    d=dict(url=URL,size=LEN,sha256=check,etag=ETAG,checked_images=len(known_files),dataset='NFBS',subjects=output)
    (BASE/'data').mkdir(exist_ok=True)
    (BASE/'data/nfbs.json').write_text(json.dumps(d,indent=1,sort_keys=True),encoding='utf8')
    print('125 matched independent T1/mask pairs, native grids and development hashes checked.')
if __name__=='__main__':prepare()
