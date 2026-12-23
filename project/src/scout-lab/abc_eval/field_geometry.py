"""Post-seal diagnostic on sampling support: a coordinate test, never a model input or a score filter."""
from . import MAN,HERE,OUT,load,save,sha,sign,verify_files
from .field_runner import GUARD,DST,key,cases
from .field_source import SOURCE,config,SETUPS,ORIGINS
from .field_view import check
from .motion import movement
from .render import csvrows
from .stats import csvfile,report
from geometry import points
from simulate import raster_grid
from estimator import load_scout
import numpy as np
from collections import Counter

def main():
    check()
    rows=load(SOURCE)
    obs=csvrows(DST/'trials.csv')
    tally={(r['scan'],int(r['trial']),r['method']):r for r in obs}
    data=[]
    G=load_scout(cases(rows[0],'header')[1])[1]
    gy,gx=np.indices((161,161))
    pic=np.stack([gx.ravel(),gy.ravel(),np.zeros(gx.size)],axis=1)
    scout=np.stack([points(gr,pic) for gr in G])
    volume,VC=raster_grid(1.5)
    # Approximate physical support by fixed equal volume samples. The calculation uses only the file header.
    unit=((np.indices((25,25,25)).reshape(3,-1).T+.5)/25)
    for r in rows:
        shape=np.array(r['shape'])
        h0=np.linalg.inv(r['affine'])[:3,3]
        nearest=float(np.linalg.norm(np.minimum(abs(h0),abs(shape-1-h0))))
        for origin in ORIGINS:
            f,_=config(r,origin)
            for t in (1,2,3):
                curr=movement('reg',r['id'],t)@f
                inv=np.linalg.inv(curr)
                vox=points(inv,scout)
                center=points(inv,np.zeros(3))
                support=100*((vox>=0)&(vox<=shape-1)).all(2).mean(1)
                # Fraction of the released source grid covered by the rectangular full-volume input of C.
                ijk=points(np.linalg.inv(VC)@curr,unit*shape-.5)
                fraction=100*((ijk>=-.5)&(ijk<np.asarray(volume)-.5)).all(1).mean()
                name=key(r,origin)
                log=tally[name,t,'C']
                inside=int(((center>=-.5)&(center<shape-.5)).all())
                assert int(log['zero_inside_source'])==inside
                data.append(dict(id=r['id'],scan=name,protocol=r['protocol'],contrast=r['contrast'],origin=origin,trial=t,
                    midpoint_distance_mm=r['header_offset_mm'],nearest_corner_voxels=nearest,
                    zero_inside=inside,axial_pct=support[0],coronal_pct=support[1],sagittal_pct=support[2],
                    scout_grid_pct=support.mean(),C_source_box_pct=fraction,ref_flag=int(log['ref_flag']),
                    **{m+'_failed':int(tally[name,t,m]['failed']) for m in 'ABC'}))
    assert len(data)==594
    info={}
    for o in ORIGINS:
        for p in SETUPS:
            sub=[r for r in data if r['origin']==o and r['protocol']==p]
            fields=['midpoint_distance_mm','nearest_corner_voxels','zero_inside','axial_pct','coronal_pct',
               'sagittal_pct','scout_grid_pct','C_source_box_pct']
            x={k:v['mean'] for k,v in report(sub,fields).items()}
            x.update(n=len(sub),inside=sum(r['zero_inside'] for r in sub),ref_flags=sum(r['ref_flag'] for r in sub),
                    at_corner_volumes=len({r['scan'] for r in sub if r['nearest_corner_voxels']<.01}),
                    failed={m:sum(r[m+'_failed'] for r in sub) for m in 'ABC'})
            info[o+'/'+p]=x
            print(o,p,'mid',round(x['midpoint_distance_mm'],1),'inside',x['inside'],'scout',round(x['scout_grid_pct'],1),
                   'C grid',round(x['C_source_box_pct'],1),'failed',x['failed'])
    csvfile(DST/'support.csv',data)
    save(DST/'support.json',info)
    save(OUT/'diagnostics/field_support.json',dict(guard=sha(GUARD),files=sign([__file__,DST/'support.json',DST/'support.csv']),
      scope='Exploratory header-only diagnostic. 3x161x161 scout mid-plane pixel centers inside the NIfTI interpolation domain. Source grid overlap with C input box approximated on 25x25x25 equal volume cells. No anatomical support inference or exclusions.'))
if __name__=='__main__':main()
