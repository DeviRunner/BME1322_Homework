"""Combine frozen sagittal plans and independent full-volume proxies only at scoring."""
import csv,sys
import nibabel as nib
import numpy as np
from geometry import homogeneous,points,Stack
from proposal_eval.box_geometry import vertices,projected
from acquired_eval.nfbs_regions import ROIS
from . import ROOT, HERE, LOCAL, LOCK, sha, load, save, verify_files
from .select import source

def write(name,rows):
    with (HERE/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def compare(r,index):
    key=r['id']
    pid='IXI-%03d'%index
    ref=load(LOCAL/'regions'/(key+'.json'))
    mask_path=LOCAL/'masks'/(key+'.nii.gz')
    mask_meta=load(mask_path.with_suffix('.json'))
    reg=load(LOCAL/'predictions'/(key+'.json'))
    im=nib.load(source(r))
    assert reg['protocol']==ref['protocol']==sha(LOCK)
    assert sha(source(r))==reg['image']==ref['image']==mask_meta['image']
    assert sha(mask_path)==ref['mask']==mask_meta['mask']
    assert reg['wh']==[220,220] and reg['depth']==153 and reg['route']=='whole'
    plan=load(ROOT/'proposal_eval/data/atlas.json')['sagittal']['plan']
    stack=Stack.from_plan(plan).transform(np.array(reg['scanner_from_atlas']))
    assert stack.thickness*stack.count==reg['depth']
    Q=np.array(reg['scanner_from_plan'])
    np.testing.assert_allclose(Q,homogeneous(np.column_stack([stack.u,stack.v,stack.n]),stack.center),atol=1e-6)
    # The first two saved axes are already posterior and superior. The third
    # axis points right. This is a physical frame, not a guessed scanner log.
    A=im.affine
    assert nib.aff2axcodes(A)==('P','S','R') and im.header.get_xyzt_units()[0]=='mm'
    np.testing.assert_allclose(im.get_qform(),im.get_sform(),atol=1e-3)
    pitch=np.linalg.norm(A[:3,:3],axis=0)
    dims=np.array(im.shape)
    whd=pitch*dims
    np.testing.assert_allclose(whd[:2],240,atol=.02)
    centre=points(A,(dims-1.)/2)
    P=homogeneous(A[:3,:3]/pitch,centre)
    for F in [P,Q]:
        np.testing.assert_allclose(F[:3,:3].T@F[:3,:3],np.eye(3),atol=2.e-5)
    mi=nib.load(mask_path)
    np.testing.assert_allclose(mi.affine,A,atol=1e-4)
    support=np.asarray(mi.dataobj)>0
    hull=vertices(support)
    refpts=ref['points']
    assert {s['name']:s['label'] for s in refpts}==ROIS
    xyz=np.array([s['xyz'] for s in refpts])
    xyz_a=points(np.linalg.inv(P),xyz)
    xyz_b=points(np.linalg.inv(Q),xyz)
    np.testing.assert_allclose(xyz_a,(points(np.linalg.inv(A),xyz)-(dims-1)/2.)*pitch,atol=1e-6)
    np.testing.assert_allclose(xyz_b,(xyz-stack.center)@np.column_stack([stack.u,stack.v,stack.n]),atol=2e-6)
    with np.load(LOCAL/'regions'/(key+'.npz'),allow_pickle=False) as z:
        labels=z['segmentation']
        for u in refpts:
            vox=np.argwhere(labels==u['label'])
            assert len(vox)==u['voxels']
            np.testing.assert_allclose(points(np.array(ref['affine']),vox.mean(0)+ref['start']),u['xyz'],atol=1e-6)
    g=[];p=[];checks=[]
    for m,F,L,loc in [('acquired',P,whd,xyz_a),('gui',Q,np.array([*reg['wh'],reg['depth']]),xyz_b)]:
        limits=projected(hull,np.linalg.solve(F,A),np.eye(3),voxel=True)
        margin=np.minimum(L/2+limits[0],L/2-limits[1])
        g.append(dict(cohort='IXI',person=pid,view='sagittal',method=m,width_mm=L[0],height_mm=L[1],
                 depth_mm=L[2],review=int(reg['review']) if m=='gui' else '',clipped_xyz=int(np.any(margin<-.0001))))
        checks.append(dict(person=pid,method=m,review=g[-1]['review'],min_margin_xy_mm=margin[:2].min(),
            min_margin_z_mm=margin[2],targets_in_stack=int((np.abs(loc)<=L/2+1e-6).all(axis=1).sum()),
            mask_ml=mask_meta['ml'],mask_edge=int(mask_meta['edge']),grid_origin_offset_mm=np.linalg.norm(centre),
            region_crop=ref['size'],min_edge=min(s['edge'] for s in refpts),
            max_flip_delta_mm=max(s['flip_delta_mm'] for s in refpts),min_inside=min(s['inside_brain'] for s in refpts)))
    mirror=[]
    for u,a,b in zip(refpts,xyz_a,xyz_b):
        z=dict(cohort='IXI',person=pid,point=100+u['label'],name=u['name'],acquired_x_mm=a[0],
               acquired_y_mm=a[1],gui_x_mm=b[0],gui_y_mm=b[1])
        p.append(z)
        d=dict(person=pid,point=z['point'],name=z['name'],size_voxels=u['voxels'],flip_delta_mm=u['flip_delta_mm'],
            mask_fraction=u['inside_brain'],a_z_mm=a[2],g_z_mm=b[2])
        for j,M in [('a',P),('g',Q)]:
            for c in ('raw','flip'):
                x,y,_=points(np.linalg.inv(M),np.asarray(u[c+'_xyz']))
                d.update({j+'_'+c+'_x_mm':x,j+'_'+c+'_y_mm':y})
        mirror.append(d)
    return g,p,checks,mirror

if __name__=='__main__':
    spec=load(LOCK)
    verify_files(spec['files'])
    items=spec['subjects']
    if '--check' in sys.argv:
        print('Frame tests for the first locked participant')
        compare(items[0],1)
        print('PASS independent grid and stack transforms, eight automatically scored regions')
    else:
        assert len(items)==40
        for kind,ext,sourcecode in [('predictions','.json','infer.py'),('masks','.nii.json','masks.py'),('regions','.json','regions.py')]:
            f=load(HERE/(kind+'.json'))
            assert f['protocol']==sha(LOCK) and f['code']==sha(HERE/sourcecode)
            assert {e['id']:sha(LOCAL/kind/(e['id']+ext)) for e in items}==f['records']
        assert load(HERE/'download.json')['sha256']=={r['id']:sha(source(r)) for r in items}
        data=[compare(r,i) for i,r in enumerate(items,1)]
        checks=[]
        for name,rows,n in zip(['grids','points','qc','mirror'],zip(*data),[80,320,80,320]):
            d=[u for z in rows for u in z]
            assert len(d)==n
            write(name,d)
            checks.append(HERE/(name+'.csv'))
        save(HERE/'scores.json',dict(protocol=sha(LOCK),code=sha(__file__),outputs={f.name:sha(f) for f in checks}),True)
        print('40 participants, 320 matching pairs, masks, depth checks, and independent single-pass centroids exported.')
