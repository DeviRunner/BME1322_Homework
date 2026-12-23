"""Independent scoring. Construct the recorded frame from original voxel boundaries."""
from concurrent.futures import ProcessPoolExecutor
import sys
import csv
import time
from functools import lru_cache
import numpy as np
import nibabel as nib
from geometry import Stack, homogeneous, points
from references import landmarks
from proposal_eval.acquire import DATA, roster
from proposal_eval.box_geometry import support_file,vertices,projected
from position_eval.project import NAMES
from . import ROOT,MAN,HERE,RES,LOCAL,LOCK,GROUPS,VIEWS,N,load,save,verify_files,sha
from .infer import trial

def write(file,rows):
    RES.mkdir(parents=True,exist_ok=True)
    with (RES/(file+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:f'{v:.12g}' if isinstance(v,(float,np.floating)) else v for k,v in row.items()})


def read(file):
    with (RES/(file+'.csv')).open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def frame(im,cohort):
    """Display axes: right/anterior/superior for axial, posterior/superior/right for sagittal."""
    V=im.affine
    orientation=nib.aff2axcodes(V)
    assert np.max(abs(im.get_qform()-im.get_sform()))<1e-3
    if cohort=='NFBS':
        assert orientation==('P','I','R') and im.shape==(256,256,192)
        order=[0,1,2]; sign=np.array([1,-1,1])
    elif cohort=='LHSCPD':
        assert orientation==('R','A','S') and im.shape[:2]==(256,256)
        order=[0,1,2]; sign=np.ones(3)
    else:
        assert cohort=='SNSX' and orientation==('R','A','S') and im.shape==(224,342,342)
        order=[1,2,0]; sign=np.array([-1,1,1])
    dims=np.asarray(im.shape)
    basis=V[:3,order]*sign
    pitch=np.linalg.norm(basis,axis=0)
    whd=pitch*dims[order]
    p=homogeneous(basis/pitch,points(V,(dims-1.)/2.))
    np.testing.assert_allclose(p[:3,:3].T@p[:3,:3],np.eye(3),atol=2e-5)
    np.testing.assert_allclose(whd[:2],{'NFBS':256,'LHSCPD':260,'SNSX':240}[cohort],atol=.015)
    return p,whd,order,sign


@lru_cache(None)
def refs():
    return {r['id']:r for r in load(MAN/'manual_subjects.json')}


def get_ref(r,im):
    V=im.affine
    maskfile=support_file(r)
    mi=nib.load(maskfile)
    assert mi.shape==im.shape
    np.testing.assert_allclose(mi.affine,V,atol=1e-4)
    mask=np.asanyarray(mi.dataobj)>0
    assert mask.any()
    touch=bool(any(np.take(mask,[0,-1],axis=i).any() for i in range(3)))
    vox=np.column_stack(np.nonzero(mask)).astype(np.float64)
    mean=vox.mean(axis=0)
    brain=points(V,mean)
    if r['cohort']=='NFBS':
        a=brain[None]
        names=['Whole-brain mask centroid']
    else:
        rec=refs()[r['id']]
        assert rec['sha']==r['sha'] and rec['cohort']==r['cohort']
        ref=ROOT/rec['reference']
        assert sha(ref)==rec['label_sha']
        a=landmarks(ref)
        assert a.shape==(32,3)
        names=NAMES
    return a,names,brain,vertices(mask),vox,touch


@lru_cache(None)
def seals():
    return {k:v for phase in ('primary','repeat') if (HERE/(phase+'_seal.json')).exists()
            for k,v in load(HERE/(phase+'_seal.json'))['records'].items()}


def planned(r,t):
    key,T,noise=trial(r,t)
    file=LOCAL/(key+'.json')
    assert sha(file)==seals()[key]
    rec=load(file)
    assert rec['image']==r['sha'] and rec['pose']==t and rec['noise_seed']==noise
    assert rec['protocol']==sha(LOCK) and rec['route']=='whole'
    np.testing.assert_allclose(T,rec['scanner_from_native'],atol=1e-12)
    P=np.asarray(rec['scanner_from_plan'])
    Q=np.linalg.solve(T,P)
    # Second implementation of transfer, independent of the matrix saved by the GUI.
    p=load(DATA/'atlas.json')[VIEWS[r['cohort']]]['plan']
    g=Stack.from_plan(p).transform(np.linalg.solve(T,np.asarray(rec['scanner_from_atlas'])))
    np.testing.assert_allclose(Q,homogeneous(np.column_stack([g.u,g.v,g.n]),g.center),atol=1e-6)
    assert rec['wh']==[220,220] and rec['depth']==g.count*g.thickness
    return Q,np.array([*rec['wh'],rec['depth']]),rec


def coverage(hull,vox,local_from_ijk,whd,full):
    limits=projected(hull,local_from_ijk,np.eye(3),voxel=True)
    m=np.minimum(whd/2+limits[0],whd/2-limits[1])
    edges=(m < -1.e-4)
    fraction_2d,fraction_3d='',''
    if full:
        if np.any(edges):
            # Count lost tissue by voxel centre, separate from the strict half-voxel edge measure.
            outside=np.zeros(len(vox),dtype=bool)
            for j in range(3):
                if edges[j]:
                    outside|=abs(vox@local_from_ijk[j,:3]+local_from_ijk[j,3])>whd[j]/2+1.e-6
                if j==1:
                    fraction_2d=100.*outside.mean()
            fraction_3d=100.*outside.mean()
        else:
            fraction_2d=fraction_3d=0.
    return dict(min_inplane_margin_mm=m[:2].min(),depth_margin_mm=m[2],
                clipped_xy=int(edges[:2].any()),clipped_depth=int(edges[2]),clipped_xyz=int(edges.any()),
                lost_centres_xy_pct=fraction_2d,lost_centres_xyz_pct=fraction_3d)


def measure(item):
    r,pid,repeats=item
    raw=ROOT/r['source']
    assert sha(raw)==r['sha']
    im=nib.load(raw)
    V=im.affine
    cohort=r['cohort']
    a,names,brain,hull,vox,touch=get_ref(r,im)
    native,dims,order,sign=frame(im,cohort)
    where=points(np.linalg.inv(V),a)
    direct=(where[:,order]+.5)/np.asarray(im.shape)[order]-.5
    direct*=sign
    key=dict(cohort=cohort,person=pid,view=VIEWS[cohort],partition=r['role'])
    grid=dict(**key,shape='x'.join(map(str,im.shape)),axes=''.join(nib.aff2axcodes(V)),w_mm=dims[0],
        h_mm=dims[1],depth_mm=dims[2],cx=native[0,3],cy=native[1,3],cz=native[2,3],
        nx=native[0,2],ny=native[1,2],nz=native[2,2],origin_in_grid=int(np.all(
        (np.linalg.inv(V)[:3,3]>=-.5)&(np.linalg.inv(V)[:3,3]<=np.array(im.shape)-.5))),
        touches_source_edge=int(touch),support='manually_corrected_mask' if cohort=='NFBS' else 'automated_mask')
    rows,meta=[],[]
    for t in range(4 if repeats else 1):
        q,whd,rec=planned(r,t)
        sets=[('gui',q,whd)]
        if t==0:
            sets=[('acquired',native,dims),*sets,('matched_size',q,np.r_[dims[:2],whd[2]])]
        for m,P,size in sets:
            to_local=np.linalg.inv(P)
            xyz=points(to_local,a)
            uv=50+xyz[:,:2]*[100.,-100.]/size[:2]
            if m=='acquired':
                np.testing.assert_allclose(xyz/size,direct,atol=1e-8)
            else:
                hand=(points(np.asarray(rec['scanner_from_native']),a)-np.array(rec['scanner_from_plan'])[:3,3])@np.array(rec['scanner_from_plan'])[:3,:3]
                np.testing.assert_allclose(xyz,hand,atol=1.e-5)
            ctr=points(to_local,brain)
            support=coverage(hull,vox,to_local@V,size,t==0)
            if m=='acquired':
                assert support['clipped_xyz']==0
            case=dict(**key,method=m,pose=t)
            meta.append(dict(**case,width_mm=size[0],height_mm=size[1],depth_mm=size[2],
                     review='' if m=='acquired' else int(rec['review']),
                     flags='' if m=='acquired' else '|'.join(rec['flags']),
                     brain_x=ctr[0],brain_y=ctr[1],brain_z=ctr[2],**support))
            for j,name in enumerate(names):
                x,y,z=xyz[j]; u,v=uv[j]
                rows.append(dict(**case,point=j+1,name=name,x_mm=x,y_mm=y,z_mm=z,
                    u_pct=u,v_pct=v,in_frame=int(0<=u<=100 and 0<=v<=100),
                    in_stack=int(0<=u<=100 and 0<=v<=100 and abs(z)<=size[2]/2)))
    return grid,rows,meta


def main(repeats=True):
    p=load(LOCK)
    verify_files(p['files'])
    for phase in (['primary','repeat'] if repeats else ['primary']):
        s=load(HERE/(phase+'_seal.json'))
        assert s['protocol']==sha(LOCK) and len(s['records'])==sum(N.values())*(1 if phase=='primary' else 3)
    roles={r['id']:r for r in roster()}
    tasks=[]
    for g in GROUPS:
        for i,r in enumerate([r for r in p['participants'] if r['cohort']==g],1):
            assert roles[r['id']]['sha']==r['sha']
            tasks.append((r,g+f'-{i:03d}',repeats))
    grids,rows,meta=[],[],[]
    st=time.time()
    with ProcessPoolExecutor(4) as pool:
        for i,(grid,x,y) in enumerate(pool.map(measure,tasks),1):
            grids.append(grid)
            rows.extend(x)
            meta.extend(y)
            if i%25==0 or i==len(tasks):
                print('projected',i,'/',len(tasks),round(time.time()-st,1),'s',flush=True)
    assert len(grids)==185 and len(rows)==(125+60*32)*(6 if repeats else 3)
    assert len(meta)==len(grids)*(6 if repeats else 3)
    for filename,data in [('acquisition_grids',grids),('positions',rows),('placements',meta)]:
        write(filename,data)
    print('Scored',len(rows),'point records',len(meta),'placement records')

if __name__=='__main__':
    main('--primary' not in sys.argv)
