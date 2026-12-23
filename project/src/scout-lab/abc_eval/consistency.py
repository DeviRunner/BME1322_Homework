"""Pre-existing scanner predictions only. Exploratory FOV repeatability checks, no fitting or case pruning."""
from . import MAN,OUT,save,load,sha,sign,verify_files
from .protocol import pred,GUARD
from .cohorts import records,label
from .reg_scores import BASES,M,compare,compare_seed
from .motion import movement
from .stats import paired,report,csvfile
from collections import Counter
import numpy as np
import itertools
DST=OUT/'registration'
METRICS=['rot_deg','anchor_mm','angle_deg','normal_offset_mm','center_mm','corner_rms_mm','cc_angle_deg','cc_corner_rms_mm']
def deviation(a,b):
    ang,de=compare_seed(a,b)
    s=BASES['acpc'];q=BASES['callosal']
    u=compare(s.transform(a),s.transform(b));v=compare(q.transform(a),q.transform(b))
    u['normal_offset_mm']=.5*(u['normal_offset_mm']+compare(s.transform(b),s.transform(a))['normal_offset_mm'])
    return dict(rot_deg=ang,anchor_mm=de,**u,cc_angle_deg=v['angle_deg'],cc_corner_rms_mm=v['corner_rms_mm'])
def scores(rows):
    return dict(n=len(rows)//3,subjects=len({r['id'] for r in rows}),
       methods={m:report([r for r in rows if r['method']==m],METRICS) for m in "ABC"},
       differences={b+'-'+a:paired(rows,METRICS,(a,b)) for a,b in ('AB','AC','BC')})
def main():
    verify_files(load(GUARD)['files'])
    verified={label(r):r for r in load(MAN/'images.json') if r['split']=='reg'}
    poses={};rep=[];cross=[]
    for r in records("reg"):
        scan=label(r)
        for m in "ABC":
            rec=load(pred(scan,m))["results"]
            assert all(M(z) is not None for z in rec)
            for t in (1,2,3):
                poses[scan,m,t]=np.linalg.inv(movement('reg',r['id'],t))@M(rec[t])
            for i,j in itertools.combinations((1,2,3),2):
                rep.append(dict(**r,method=m,scan=scan,trial=f'{i}-{j}',**deviation(poses[scan,m,i],poses[scan,m,j])))
    for r in records("reg"):
        if r['contrast']!='T2':continue
        s=label(r);q=r['id']+'_PD'
        assert verified[s]['shape']==verified[q]['shape'] and verified[s]['native_affine']==verified[q]['native_affine']
        for m in 'ABC':
            for t in (1,2,3):
                cross.append(dict(id=r['id'],site=r['site'],field_T=r['field_T'],trial=t,scan=r['id']+'_T2_PD',method=m,
                              **deviation(poses[s,m,t],poses[q,m,t])))
    assert len(cross)==36*3*3
    def filt(cond):return [r for r in rep if cond(r)]
    blocks={'paired_T2_PD':cross,'repeat':[r for r in rep if r['contrast']!='T1map'],
       'T1map':filt(lambda r:r['contrast']=='T1map')}
    for c in ('T1','T2','PD'):blocks[c]=filt(lambda r:r['contrast']==c)
    for f in (1.5,3,7):blocks[str(f)+'T']=filt(lambda r:r['field_T']==f and r['contrast']!='T1map')
    output={k:scores(v) for k,v in blocks.items()}
    for tag,x in output.items():
        print(tag,[(m,round(d['corner_rms_mm']['mean'],2)) for m,d in x['methods'].items()])
    output['definition']="Exploratory comparisons in the same native frame, using three moved poses only. Within scan pair all three combinations after undoing the known motion. Also compare paired T2 / PD grids within person and pose. Equal participant weight."
    save(DST/'repeatability.json',output,True)
    csvfile(DST/'paired_T2_PD.csv',cross);csvfile(DST/'repeatability.csv',rep)
    save(MAN/'repeatability.json',dict(source=sha(GUARD),files=sign([__file__,DST/'repeatability.json',
                                DST/'paired_T2_PD.csv',DST/'repeatability.csv'])),True)
if __name__=='__main__':main()
