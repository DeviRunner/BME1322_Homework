"""Rebuild the paired offline viewer and check every rendered coordinate against the scoring tables."""
import csv,json,sys
from itertools import product
from pathlib import Path
import numpy as np
import nibabel as nib
from scipy.spatial import ConvexHull
from geometry import homogeneous,points
from proposal_eval.box_geometry import vertices
from . import HERE,LOCK,LOCAL,RESULTS,load,sha
from .select import source

def read(name):
    with (RESULTS/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def contour(F,hull):
    pts=points(F,hull)[:,:2]
    corners=np.array(list(product([-.5,.5],repeat=3)))@F[:2,:3].T
    xy=(pts[ConvexHull(pts).vertices,None,:]+corners[None,:,:]).reshape(-1,2)
    return xy[ConvexHull(xy).vertices].round(3).tolist()

def main(dest):
    out=load(HERE/'retained/explorer.json')
    points_by_id={(u['person'],int(u['point'])):u for u in read('points')}
    pkeys=[111,150,112,151,110,149,117,153]
    keys={'NFBS':[1,*pkeys],'IXI':pkeys,'SNSX':list(range(1,33))}
    slug=['acquired','gui']
    people=[]
    for idx,row in enumerate(load(LOCK)['subjects'],1):
        k=row['id']
        raw=nib.load(source(row))
        A=raw.affine
        pitch=np.linalg.norm(A[:3,:3],axis=0)
        dims=np.asarray(raw.shape)
        P=homogeneous(A[:3,:3]/pitch,points(A,(dims-1.)/2))
        rec=load(LOCAL/'predictions'/(k+'.json'))
        Q=np.asarray(rec['scanner_from_plan'])
        mask=nib.load(LOCAL/'masks'/(k+'.nii.gz'))
        hull=vertices(np.asarray(mask.dataobj)>0)
        v=load(LOCAL/'regions'/(k+'.json'))
        assert rec['image']==v['image']==sha(source(row))
        locs={100+s['label']:s['xyz'] for s in v['points']}
        xyz=np.array([locs[h] for h in pkeys])
        person=dict(id=f'{idx:03d}',flag=bool(rec['review']),cut=0,loss=0.,sides=[])
        for F,d in [(P,pitch*dims),(Q,np.array([*rec['wh'],rec['depth']]))]:
            K=np.linalg.solve(F,A)
            x=points(K,hull)
            max_bounds=abs(x).max(0)+.5*np.abs(K[:3,:3]).sum(1)
            assert np.all(max_bounds<=d/2+.0001)
            person['sides'].append(dict(whd=d.round(6).tolist(),poly=contour(K,hull),pts=points(np.linalg.inv(F),xyz).round(6).tolist()))
        people.append(person)
    out['IXI']=dict(names=out['NFBS']['names'][1:],people=people,view='sagittal')
    groups={g:len(d['people'])for g,d in out.items()}
    assert groups=={'IXI':40,'NFBS':125,'SNSX':20}
    grids={(r['person'],r['method']):r for r in read('grids')}
    n=0
    for g,d in out.items():
        assert d['view']=='sagittal' and len(keys[g])==len(d['names'])
        for r in d['people']:
            who=g+'-'+r['id']
            for m,a in zip(slug,r['sides'],strict=True):
                grid=grids[who,m]
                if m=='gui':
                    assert int(r['flag'])==int(grid['review']) and int(r['cut'])==int(grid['clipped_xyz'])
                assert len(a['poly'])>8
                np.testing.assert_allclose(a['whd'],[float(grid[s+'_mm'])for s in ('width','height','depth')],atol=1e-6)
                expected=[[float(points_by_id[who,h][m+'_'+j+'_mm'])for j in 'xy']for h in keys[g]]
                np.testing.assert_allclose(np.asarray(a['pts'])[:,:2],expected,atol=1e-6)
                n+=len(expected)
    assert n==4170
    template=(HERE/'explore.template.html').read_text(encoding='utf8')
    html=template.replace('__POINTS__',json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(',',':')))
    assert '__POINTS__' not in html
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_text(html,encoding='utf8')
    print('370 contours / 4170 projected points matched to the tables.')

if __name__=='__main__':
    main(Path(sys.argv[1]) if len(sys.argv)>1 else RESULTS.parent/'acquired_fov/explore.html')
