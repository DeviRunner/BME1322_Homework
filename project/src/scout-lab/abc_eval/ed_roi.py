"""Map Edinburgh manual contours using the authors' T2 sampling grid, with explicit reversal checks."""
import numpy as np,nibabel as nib,itertools
from scipy import ndimage as ndi
from . import MAN,HERE,OUT,WORK,load,save,sha,sign
from .edinburgh import INFO,D
from .ed_panel import path,ed_t2,EFILE,PANEL
from .planning_data import geom
from .stats import csvfile
from geometry import unit,points
CODES={'cg':(1,'Cingulate'),'sfg':(2,'SuperiorFrontal'),'smg':(4,'SupraMarginal')}
QC=MAN/'ed_alignment.json'
FILES=[EFILE,HERE/'ed_roi.py',HERE/'ed_panel.py',INFO,PANEL]
def roi_mask(r,volume,k):return (volume&CODES[k][0])>0
def load_verified(p):
    meta=load(p.with_name(p.name+'.verified.json'))
    assert sha(p)==meta['sha']
    return nib.load(p)
def orientation(n):
    # The authors register T1 to T2 before subtraction and annotation. The derivative
    # header itself is centered differently and reverses L/R. Compare image features
    # at equal raw indices to each of the seven possible axis reversals.
    a,b=[load_verified(p) for p in (path(n),ed_t2(n))]
    assert a.shape==b.shape and a.shape==(256,256,80)
    assert nib.aff2axcodes(b.affine)==('L','A','S')
    def residual(ob):
        v=np.asanyarray(ob.dataobj,dtype=np.float32)
        return np.abs(v-ndi.gaussian_filter(v,(1.6,1.6,.9)))
    u,v=map(residual,(a,b))
    cc=[]
    yy=u[::3,::3,::2].reshape(-1)
    for rev in itertools.product([1,-1],repeat=3):
        t=tuple(slice(None,None,step) for step in rev)
        corr=float(np.corrcoef(yy,v[t][::3,::3,::2].ravel())[0,1])
        cc.append((rev,corr))
    peak=max(s[1] for s in cc[1:])
    if cc[0][1]<=peak or cc[0][1]<.31:raise ValueError(("Check Edinburgh geometry",n,cc))
    return dict(preserved=cc[0][1],next_reversal=peak,grid=b.affine,derivative_header=a.affine,shape=b.shape)
def source(n,k,c):
    stem=f"sub-{n:03d}_T1w_Left{CODES[k][1]}Gyrus-{c}MatterBorder_"
    p=path(n).parent/(stem+'roi.nii')
    if not p.is_file():
        record=next(r for r in load(INFO) if (D/r['name'])==p)
        if record['size']==0:p=p.with_name(stem+'segments.nii')
    return p
def contour(n):
    qc=orientation(n)
    sums={};details=[];labels=np.zeros(qc["shape"],np.uint8)
    for key,(code,_) in CODES.items():
        roi=np.zeros(qc["shape"],bool)
        for color in ('Grey','White'):
            p=source(n,key,color)
            ob=load_verified(p)
            if ob.shape[:3]!=labels.shape:raise ValueError('Unexpected contour dimensions')
            values=np.asanyarray(ob.dataobj)
            if values.ndim==4:
                # Some aggregate _roi.nii entries in the TAR have zero bytes. Restore their
                # positive support from the released original manual 4D segmentations.
                sel=np.max(values,axis=3)>0
            else:sel=values>0
            if sel.sum()<15:raise ValueError(f'Empty border {p.name}')
            roi|=sel
            details.append(dict(task=key,type=color,file=p.name,sha=sha(p),positive=int(sel.sum()),
                        segments=int(values.shape[3]) if values.ndim==4 else None))
            del values
        coords=np.argwhere(roi)
        # Anatomical left is the high-index half of the original LAS T2 volume.
        if np.mean(coords[:,0])<=126:raise ValueError(f"Laterality check {n} {key}")
        labels[roi]|=code
        sums[key]=dict(n=len(coords),mean_index=coords.mean(0),center=points(qc['grid'],coords.mean(0)))
    mask=WORK/'ed_labels'/f"ED{n:02d}.nii.gz";mask.parent.mkdir(exist_ok=True,parents=True)
    if not mask.exists():
        image=nib.Nifti1Image(labels,qc['grid']);image.header.set_xyzt_units('mm')
        image.set_sform(qc['grid'],code=1);image.set_qform(qc['grid'],code=1)
        nib.save(image,mask)
    ob=nib.load(mask)
    np.testing.assert_array_equal(np.asanyarray(ob.dataobj),labels)
    np.testing.assert_allclose(ob.affine,qc['grid'],atol=1.e-4)
    return mask,dict(**qc,inputs=details,labels=sums,difference=sha(path(n)),raw=sha(ed_t2(n)))
def complete(n):
    paths=[ed_t2(n),path(n)]+[source(n,k,c) for k in CODES for c in ('Grey','White')]
    return all(p.exists() and p.with_name(p.name+'.verified.json').is_file() for p in paths)
def cases(available=False):
    checks={}
    for n in range(1,11):
        if available and not complete(n):continue
        mask,q=contour(n)
        name=f'ED{n:02d}';checks[name]=q
        print(name,round(q['preserved'],3),round(q['next_reversal'],3),flush=True)
        yield dict(id=name,scan=name+'_T2',study='ED',field_T=1.5,kind='manual_borders',
                   contrast='T2',tasks=list(CODES),image=geom(ed_t2(n)),mask=geom(mask),mask_to_native=q['grid'],
                   dataset='10.7488/ds/2239')
    save(QC,checks,True)
def reference():
    study=load(EFILE);n=5
    assert study['version']==sha(HERE/'ed_panel.py') and study['source']==sha(path(n)) and study['raw']==sha(ed_t2(n))
    ob=nib.load(ed_t2(n));F=ob.affine;z=study['layer']
    center=np.r_[z,(ob.shape[1]-1.)/2.,(ob.shape[2]-1.)/2.]
    plane=dict(grid_to_native=F,axis=0,index_0=z,position_native=points(F,center),
               normal_native=unit(F[:3,0]),shape=ob.shape,pitch_mm=np.linalg.norm(F[:3,0]))
    return dict(key='ed_sa',doi=study['doi'],figure=study['panel'],accepted=True,used=True,
          independent_case="ED05",volume="ED05_T2",tasks=['cg'],plane=plane,best=dict(score=study['best']['ncc']),
          comparator="same participant, alternative slice >=5 mm away",second_ncc=study['next_5mm']['ncc'],
          gap=study['best']['ncc']-study['next_5mm']['ncc'],role='identified figure subject')
if __name__=='__main__':
    import sys
    for k in sys.argv[1:]:
        p,x=contour(int(k));print(k,x['preserved'],x['next_reversal'],[z['n'] for z in x['labels'].values()])
