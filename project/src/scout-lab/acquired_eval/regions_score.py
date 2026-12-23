"""Exploratory paired location analysis with independent, frozen NFBS segmentations."""
import sys
import numpy as np
import nibabel as nib
from geometry import points
from . import ROOT,HERE,LOCK,load,sha
from .nfbs_regions import CONFIG,DIR,ROIS
from .project import frame,planned,write
from .analyze import dispersion
from position_eval.stats import comparison,bootstrap_samples
from position_eval.relations import split_variation


def regional_points():
    seal=load(HERE/'regions_seal.json')
    assert seal['config']==sha(CONFIG) and load(CONFIG)['design']==sha(LOCK)
    assert load(CONFIG)['source']==sha(HERE/'nfbs_regions.py')
    rows=[x for x in load(LOCK)['participants'] if x['cohort']=='NFBS']
    assert len(rows)==len(seal['records'])==125
    details=[]
    arrays={name:[[],[],[]] for name in ('xyz','raw_xyz','flip_xyz')}
    for i,r in enumerate(rows,1):
        token=r['sha'][:20]
        f=DIR/(token+'.json')
        assert sha(f)==seal['records'][token]
        d=load(f)
        assert d['image']==r['sha'] and d['protocol']==sha(CONFIG)
        assert d['mask_hash']==sha(DIR/(token+'.npz'))
        assert [p['name'] for p in d['points']]==list(ROIS)
        assert [p['label'] for p in d['points']]==list(ROIS.values())
        im=nib.load(ROOT/r['source'])
        V,w,_,_=frame(im,'NFBS')
        P,h,rec=planned(r,0)
        for src,(xx,yy,ww) in arrays.items():
            a=np.array([p[src] for p in d['points']])
            xx.append(points(np.linalg.inv(V),a))
            yy.append(points(np.linalg.inv(P),a))
            ww.append(w[:2])
        # Direct, independent voxel-coordinate calculation on the native PIR grid.
        a=np.array([p['xyz'] for p in d['points']])
        vox=points(np.linalg.inv(im.affine),a)
        x=arrays['xyz'][0][-1]
        y=arrays['xyz'][1][-1]
        np.testing.assert_allclose((vox[:,:2]-127.5)*[1.,-1.],x[:,:2],atol=1e-6)
        for j,p in enumerate(d['points']):
            details.append(dict(person=f'NFBS-{i:03d}',region=p['name'],label=p['label'],size=p['voxels'],
              crop=d['size'],edge_voxels=p['edge'],inside_fraction=p['inside_brain'],flip_shift_mm=p['flip_delta_mm'],
              acquired_x_mm=x[j,0],acquired_y_mm=x[j,1],acquired_z_mm=x[j,2],
              gui_x_mm=y[j,0],gui_y_mm=y[j,1],gui_z_mm=y[j,2],
              in_gui_stack=int(np.all(np.abs(y[j])<=h/2)),gui_warning=int(rec['review'])))
    write('nfbs_internal_points',details)
    return arrays,details


def main():
    arrays,details=regional_points()
    rows=[]
    counts=bootstrap_samples(125,66521)
    for src,items in arrays.items():
        x,y,wh=[np.asarray(a) for a in items]
        assert x.shape==y.shape==(125,8,3) and wh.shape==(125,2)
        for name,ix in [('All',list(range(8)))]+[(name,[j]) for j,name in enumerate(ROIS)]:
            a=x[:,ix,:2]
            b=y[:,ix,:2]
            diff=comparison(b,a,counts,False)
            orig=dispersion(a)
            gui=dispersion(b)
            rows.append(dict(input=src,region=name,n=125,n_targets=len(ix),
                  acquired_mm=orig,gui_mm=gui,change_mm=gui-orig,relative_pct=100*(gui/orig-1),
                  low_mm=diff['low_pp'],high_mm=diff['high_pp'],
                  acquired_pp=dispersion(a*100./wh[:,None,:]),
                  matched_pp=dispersion(b*100./wh[:,None,:]),gui_pp=dispersion(b*100./220.),
                  centre_removed_acq=split_variation(a)[2] if name=='All' else '',
                  centre_removed_gui=split_variation(b)[2] if name=='All' else ''))
    write('nfbs_internal',rows)
    qc={key:np.array([r[key] for r in details]) for key in
        ['flip_shift_mm','inside_fraction','edge_voxels','in_gui_stack','size']}
    print('QC',[(k,np.round(np.percentile(v,[0,50,95,100]),4).tolist()) for k,v in qc.items()])
    for r in rows:
        if r['input']=='xyz' or r['region']=='All':
            print(r['input'],r['region'],[round(r[k],3) for k in ['acquired_mm','gui_mm','relative_pct','low_mm','high_mm']])

if __name__=='__main__':
    main()
