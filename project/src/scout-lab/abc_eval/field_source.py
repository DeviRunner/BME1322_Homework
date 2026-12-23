"""Read CRC-checked NIfTI members from the paired LUMC v3 ZIP; never load embedded code."""
from .leiden import DIR,MD5,SIZE,Z,INDEX
from . import DATA,MAN,WORK,ROOT,load,save,sha
import hashlib,nibabel as nib,numpy as np
import io,zipfile,os,re

EXTRACT=DIR/'structural'
SOURCE=MAN/'field_images.json'
CATALOG=MAN/'field_subjects.json'
SETUPS=('lf','lr','hr')
CONTRAST=('T1','T2','FLAIR')
ORIGINS=('header','grid')

class LocalRangeView(io.RawIOBase):
    """Read downloaded chunks without triggering any additional network access."""
    def __init__(self):self.pos=0
    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,offset,whence=0):
        self.pos=(0,self.pos,SIZE)[whence]+offset
        return self.pos
    def read(self,n=-1):
        n=SIZE-self.pos if n==-1 else min(n,SIZE-self.pos)
        block=bytearray()
        while n>0:
            size=8*1024**2
            i=self.pos//size*size;j=min(i+size,SIZE-1500000)
            if self.pos>=SIZE-1500000:i,j=SIZE-1500000,SIZE
            path=DIR/f'{i}-{j}.part'
            with path.open('rb') as f:
                f.seek(self.pos-i)
                data=f.read(min(n,j-self.pos))
            if not data:raise FileNotFoundError(path)
            block.extend(data);n-=len(data);self.pos+=len(data)
        return bytes(block)

def cohort():
    index=load(INDEX)
    targets={}
    for row in index:
        if '/Data/' not in row['name']:continue
        name=row['name'].split('/Data/')[-1]
        if '/anat/' in name and name.endswith('.nii.gz'):
            assert name not in targets
            targets[name]=row
    ids=sorted({s.split('/')[1] for s in targets if s.startswith('3T data/')})
    assert len(ids)==11
    allrows=[]
    for pid in ids:
        assert re.fullmatch('sub-[0-9]{4}',pid)
        user="LUMC"+pid[-4:]
        for seq in SETUPS:
            for mod in CONTRAST:
                prefix=(f'64mT data/{pid}/ses-01/anat/{pid}_ses-01_run-1_' if seq=='lf' else
                      f'3T data/{pid}/anat/{pid}_acq-'+('highres' if seq=='hr' else 'lowres')+'_')
                member=targets[prefix+dict(T1='T1w',T2='T2w',FLAIR='FLAIR')[mod]+'.nii.gz']
                allrows.append(dict(id=user,protocol=seq,contrast=mod,member=member,field_T=.064 if seq=='lf' else 3.,
                                    source=user+'_'+seq+'_'+mod))
    assert len(allrows)==99
    return allrows
def path(row):return EXTRACT/(row['source']+'.nii.gz')
def recorded_fingerprints():
    data=load(MAN/'images.json')
    seen=set(r['id'] for r in data)|set(load(MAN/'subjects.json')['historical_protected'])
    digests=set(r['sha'] for r in data)
    for r in load(MAN/'intended_plan_inputs.json'):
        seen.add(r['id'])
        p=ROOT/r['image']['path']
        if 'sha' in r['image']:digests.add(r['image']['sha'])
        elif p.is_file():digests.add(sha(p))
    digests|={v['sha'] for v in load(ROOT/'generalize/cohort.json')['records']}
    for x in ['targeting/public_inputs.json','targeting/extension_predict_sources.json','external/results/split-audit.json']:
        u=load(ROOT/x)
        digests|=set(u.get('sha256',u.get('sha256_by_subject',u)).values())
    return seen,digests
def details(p):
    ob=nib.load(p)
    assert ob.header.get_xyzt_units()[0] in ('mm','unknown')
    assert len(ob.shape)==3 and np.isfinite(ob.affine).all()
    assert np.min(ob.header.get_zooms())>.09 and np.max(ob.header.get_zooms())<20
    mid=ob.affine@np.r_[(np.asarray(ob.shape)-1.)/2.,1.]
    return dict(sha=sha(p),voxel_size_mm=np.linalg.norm(ob.affine[:3,:3],axis=0),
       header_unit=ob.header.get_xyzt_units()[0],shape=list(ob.shape),affine=ob.affine,
       sform=int(ob.header['sform_code']),qform=int(ob.header['qform_code']),orientation=''.join(nib.aff2axcodes(ob.affine)),
       header_midpoint=mid[:3],header_offset_mm=float(np.linalg.norm(mid[:3])),
       forms_max_abs=float(np.max(np.abs(ob.get_sform()-ob.get_qform()))))
def prep(complete=False):
    if complete:
        with Z.open('rb') as stream:assert hashlib.file_digest(stream,'md5').hexdigest()==MD5
    rows=load(CATALOG)
    saved=[]
    EXTRACT.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(Z if Z.exists() else LocalRangeView()) as z:
        for u in rows:
            p=path(u);r=u['member']
            item=z.getinfo(r['name'])
            assert (item.CRC,item.file_size)==(r['crc'],r['size'])
            if complete or not p.exists():
                try:data=z.read(item)
                except FileNotFoundError:
                    if complete:raise
                    continue
                assert len(data)==r['size'] and data[:2]==b'\x1f\x8b'
                if not p.exists():
                    q=p.with_suffix('.tmp');q.write_bytes(data);q.replace(p)
                assert sha(p)==hashlib.sha256(data).hexdigest()
            detail=details(p)
            save(p.with_suffix('.sha.json'),detail,True)
            saved.append(dict(**u,**detail))
    old,known=recorded_fingerprints()
    assert not {r['id'] for r in saved}&old
    assert not {r['sha'] for r in saved}&known
    assert len(set(r['sha'] for r in saved))==len(saved)
    if complete:
        assert len(saved)==99
        save(SOURCE,saved,True)
    print('Verified',len(saved),'separate volumes. Already tested identities or files',0,flush=True)
    return saved
def config(r,origin):
    F=np.array(r['affine'],dtype=float)
    correction=np.eye(4)
    if origin=='grid':correction[:3,3]=-np.array(r['header_midpoint'])
    elif origin!='header':raise ValueError(origin)
    return correction@F,correction
def load_image(row):
    f=path(row)
    assert sha(f)==row['sha']
    ob=nib.load(f)
    np.testing.assert_allclose(ob.affine,row['affine'],atol=1e-6)
    v=np.asanyarray(ob.dataobj,dtype=np.float32)
    if np.any(~np.isfinite(v)) or not v.max()>0:raise ValueError(row['source'])
    return v
