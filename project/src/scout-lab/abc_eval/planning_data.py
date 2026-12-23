"""Planning test roster and physical mapping of released reference data. Never called by a planning model."""
from collections import Counter
import numpy as np,nibabel as nib
from scipy import ndimage as ndi
from . import DATA,MAN,ROOT,WORK,OUT,load,save,sha,sign
from .stats import csvfile
from .transforms import world_from_aligned,unc
from .plan_fetch import thal
from .panels import INDEX
from geometry import points,unit

ROSTER=MAN/'plan_subjects.json'
LABELS={'caudate':(11,50),'putamen':(12,51),'thalamus':(10,49),'hippocampus':(17,53),'cerebellum':(7,8)}
def geom(p):
    ob=nib.load(p)
    if ob.header.get_xyzt_units()[0]!='mm' or len(ob.shape)!=3:raise ValueError(p)
    if not np.isfinite(ob.affine).all():raise ValueError(p)
    return dict(path=p.relative_to(ROOT).as_posix(),sha=sha(p),shape=ob.shape,affine=ob.affine,
                zooms=np.linalg.norm(ob.affine[:3,:3],axis=0))
def pair_geometry(i):
    tx=world_from_aligned(i,'1')
    native=nib.load(unc(i,'T1','1'));aligned=nib.load(unc(i,'aligned3','2'))
    d=np.linalg.solve(native.affine,tx@aligned.affine)
    v=np.asanyarray(native.dataobj,dtype=np.float32)
    u=np.asanyarray(aligned.dataobj,dtype=np.float32)[::6,::6,::6]
    x=ndi.affine_transform(v,d[:3,:3]*6,d[:3,3],output_shape=u.shape,order=1)
    ncc=float(np.corrcoef(x.ravel(),u.ravel())[0,1])
    assert ncc>.995
    return ncc
def uncs():
    files=load(MAN/'unc-T1-mask.json')
    for i in range(1,11):
        name=f'UNC{i:02d}'
        for s,field in (('1',3),('2',7)):
            p=unc(i,"T1",s);ref=unc(i,'mask',s)
            u=geom(p);m=geom(ref)
            assert u['sha']==files[p.name]['sha'] and m['sha']==files[ref.name]['sha']
            assert m['shape']==nib.load(unc(i)).shape
            np.testing.assert_allclose(m['affine'],nib.load(unc(i)).affine,atol=.001)
            T=world_from_aligned(i,s)
            yield dict(id=name,scan=name+f'_{field}T',field_T=field,study='UNC',kind='released_aseg',
                     contrast='T1',tasks=list(LABELS),image=u,mask=m,mask_to_native=T@m['affine'],
                     check_ncc=pair_geometry(i) if s=='1' else 1.,dataset='10.6084/m9.figshare.23706033.v2')
def thas():
    for i in range(1,10):
        name=f'THA{i:02d}'
        base=thal(i)
        u=geom(base/'WMnMPRAGE_bias_corr.nii.gz');m=geom(base/'rois/1-THALAMUS.nii.gz')
        files=load(MAN/'thalamus.json')[name]
        assert u['sha']==files["WMnMPRAGE_bias_corr.nii.gz"] and m['sha']==files["rois/1-THALAMUS.nii.gz"]
        assert u['shape']==m['shape']
        np.testing.assert_allclose(u['affine'],m['affine'],atol=.02)
        yield dict(id=name,scan=name+'_7T',field_T=7,study='THA',kind='manual_thalamus',contrast='WMn',
                   tasks=['thal_cor','thal_ax'],image=u,mask=m,mask_to_native=m['affine'],dataset='10.5281/zenodo.5044472')
def hes():
    for i in range(1,41):
        sid=f"ses-{i:02d}"
        d=DATA/'ds005115/sub-01'/sid/'anat'
        p=next(d.glob('*T1w.nii.gz'));q=next(d.glob('*T2w.nii.gz'))
        x=geom(p);y=geom(q)
        for path,g in ((p,x),(q,y)):
            assert g['sha']==load(path.with_suffix('.sha.json'))['sha']
            assert load(path.with_name(path.name[:-7]+'.json'))['MagneticFieldStrength']==3
            ob=nib.load(path)
            np.testing.assert_allclose(ob.get_qform(),ob.get_sform(),atol=.001)
            assert int(ob.header['sform_code'])==1
        assert y['shape'][:2]==(448,448) and abs(y['zooms'][2]-2.)<.001
        yield dict(id='HE01',scan=f'HE01_s{i:02d}',session=i,field_T=3,study='HE',kind='acquired_slab',
                   contrast='T1',tasks=['hippo_real'],image=x,acquired=y,dataset='10.18112/openneuro.ds005115.v1.2.0')
def real_plane(r):
    g=r['acquired'];F=np.asarray(g['affine']);size=np.array(g['shape'])
    n=unit(F[:3,2]);p=points(F,(size-1.)/2.)
    return dict(position_native=p,normal_native=n,grid_to_native=F,axis=2,index_0=float((size[2]-1.)/2.),
              pitch_mm=float(g['zooms'][2]),shape=size)
def label_volume(r):
    p=ROOT/r['mask']['path']
    assert sha(p)==r['mask']['sha']
    return np.asanyarray(nib.load(p).dataobj)
def roi(r,volume,k):
    if r['study']=='UNC':
        codes=LABELS[k]
        m=volume==codes[0]
        for a in codes[1:]:m|=volume==a
    elif r['study']=='THA':
        m=volume>.5
    elif r['study']=='ED':
        from .ed_roi import roi_mask
        m=roi_mask(r,volume,k)
    else:raise ValueError(k)
    coords=np.argwhere(m)
    if len(coords)<50:raise ValueError('Missing target '+r['scan']+' '+k)
    return points(np.array(r['mask_to_native']),coords)
def audit(rows):
    placed=load(MAN/'images.json')
    hist=set(load(MAN/'subjects.json')['historical_protected'])
    pids={z['id'] for z in placed}
    known={z['sha'] for z in placed}
    known|=set(load(ROOT/'targeting/public_inputs.json')['sha256'].values())
    known|=set(load(ROOT/'targeting/extension_predict_sources.json').values())
    tasks={};inputs=[];other=[]
    for r in rows:
        assert r['id'] not in pids and r['id'] not in hist
        assert r['id'] not in tasks or tasks[r['id']]==r['study']
        tasks[r['id']]=r['study'];inputs.append(r['image']['sha'])
        if 'acquired' in r:other.append(r['acquired']['sha'])
        if 'mask' in r:other.append(r['mask']['sha'])
    assert len(set(inputs))==len(inputs) and not (known&set(inputs+other))
    assert len(set(r['scan'] for r in rows))==len(rows)
    return dict(people=len(tasks),scans=len(rows),subjects_per_study=Counter(tasks.values()),
            image_hash_collisions=0,participant_key_overlap=0,compared_source_images=len(placed),
            caution="Independent releases and matching keys and hashes checked. Re-identification of pseudonymized people across unrelated studies is neither attempted nor guaranteed.")
def build(ed=False,available=False):
    if ROSTER.exists():raise RuntimeError("Roster already fixed")
    rows=[*uncs(),*thas(),*hes()]
    if ed:
        from .ed_roi import cases
        rows.extend(cases(available=available))
    rep=audit(rows);print(rep,flush=True)
    print("3T -> 7T image verification",min(t.get('check_ncc',1.) for t in rows))
    refs=load(INDEX)['panels']
    for k,u in refs.items():
        if u['used']:
            r=next(r for r in rows if r['scan']==u['volume'])
            assert set(u['tasks'])<=set(r['tasks'])
    save(ROSTER,dict(rows=rows,audit=rep),True)
    csvfile(OUT/'planning'/'cohort.csv',[dict(id=t['id'],scan=t['scan'],study=t['study'],field_T=t['field_T'],contrast=t['contrast'],
      tasks='|'.join(t['tasks']),reference=t['kind'],image=t['image']['path'],image_sha=t['image']['sha'],
      ref_image=t.get('mask',t.get('acquired'))['path'],doi=t['dataset']) for t in rows])
if __name__=='__main__':
    import sys
    build('--ed' in sys.argv,'--available' in sys.argv)
