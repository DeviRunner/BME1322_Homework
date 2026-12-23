"""Exact brain-mask bounds for historical/GUI frames and future reader checks.

The reader file does not import these data. The offline scorer uses only mask hull
vertices in native voxel coordinates, the affine and three half-widths.
"""
import base64
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import nibabel as nib
from proposal_eval.box_geometry import support_file,vertices,projected
from . import ROOT,LOCAL,LOCK,HERE,load,sha,save,GROUPS
from .manual import roster
from .project import read,write,frame,planned

CACHE=LOCAL/'scoring_support.json'

def measure(c):
    r=c['row']
    im=nib.load(ROOT/r['source'])
    mask=nib.load(support_file(r))
    np.testing.assert_allclose(mask.affine,im.affine,atol=1.e-4)
    hull=vertices(np.asanyarray(mask.dataobj)>0)
    encoded=base64.b64encode(hull.astype('<u2').tobytes()).decode('ascii')
    np.testing.assert_array_equal(np.frombuffer(base64.b64decode(encoded),dtype='<u2').reshape(-1,3),hull)
    P,w,_,_=frame(im,r['cohort'])
    Q,h,_=planned(r,0)
    a=dict(affine=im.affine[:3].tolist(),vertices=encoded)
    res=[]
    for name,F,s in [('acquired',P,w),('gui',Q,h),('gui_native_volume',Q,w)]:
        U=np.linalg.solve(F,im.affine)
        low,high=projected(hull,U,np.eye(3))
        val=np.ravel(np.column_stack((s/2+low,s/2-high)))
        assert np.isfinite(val).all()
        res.append(dict(cohort=r['cohort'],person=c['person'],method=name,
                 xneg_mm=val[0],xpos_mm=val[1],yneg_mm=val[2],ypos_mm=val[3],
                 zneg_mm=val[4],zpos_mm=val[5],inplane_min_mm=val[:4].min(),depth_min_mm=val[4:].min(),
                 all_inside=int(val.min()>=-1e-4),angle_deg=np.degrees(np.arccos(np.clip(
                     abs(P[:3,2]@F[:3,2]),0.,1.))),
                 center_offset_mm=np.linalg.norm(P[:3,3]-F[:3,3])))
    return (r['cohort'],c['person']),c['key'],a,res

def prepared():
    v=load(CACHE)
    assert v['source']==sha(__file__) and v['protocol']==sha(LOCK)
    assert v['primary']==sha(HERE/'primary_seal.json')
    return v['map']

def main():
    lookup={(r['person'],r['method']):r for r in read('placements') if r['pose']=='0'}
    result=[]
    mapping={}
    with ProcessPoolExecutor(4) as pool:
        for i,(_,key,entry,records) in enumerate(sorted(pool.map(measure,roster())),1):
            mapping[key]=entry
            for r in records[:2]:
                b=lookup[r['person'],r['method']]
                np.testing.assert_allclose([r['inplane_min_mm'],r['depth_min_mm']],
                       [float(b['min_inplane_margin_mm']),float(b['depth_margin_mm'])],atol=1.e-6)
                assert int(b['clipped_xyz'])==1-r['all_inside']
            result+=records
    assert len(result)==555 and len(mapping)==185
    write('margins',result)
    save(CACHE,dict(source=sha(__file__),protocol=sha(LOCK),primary=sha(HERE/'primary_seal.json'),map=mapping))
    summary=[]
    for g in GROUPS:
        for m in ('acquired','gui','gui_native_volume'):
            block=[r for r in result if r['cohort']==g and r['method']==m]
            out=dict(cohort=g,method=m,n=len(block),all_inside=sum(r['all_inside'] for r in block))
            for key in list(block[0].keys())[3:]:
                if key=='all_inside':
                    continue
                q=np.percentile([r[key] for r in block],[25,50,75])
                for name,v in zip(['q1','median','q3'],q,strict=True):
                    out[key+'_'+name]=v
                out[key+'_sd']=np.std([r[key]for r in block],ddof=1)
            summary.append(out)
            print(g,m,out['all_inside'],[round(out[k+'_median'],2)
                    for k in ['xneg_mm','xpos_mm','yneg_mm','ypos_mm','zneg_mm','zpos_mm','angle_deg','center_offset_mm']])
    write('margins_summary',summary)

if __name__=='__main__':
    main()
