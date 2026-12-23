"""Post-seal paired field consistency of the target FOV, distinct from overlap with ground truth."""
from . import MAN,OUT,load,save,sha,verify_files,sign
from .plan_protocol import checked,GUARD,ROSTER
from .plan_runner import key,casepath
from .motion import movement
from .transforms import world_from_aligned
from .stats import report,csvfile,paired
from .plan_scores import center
from targeting.agent import stack_from_export
from geometry import unit,angle,points
import numpy as np
DST=OUT/'diagnostics'
METRICS=('corner_rms_mm','center_mm','angle_deg','selected_center_mm','symmetric_offset_mm','matched_index_pct')
def compare(x,y,T):
    xyz=points(T,x.corners())
    mid=points(T,x.center)
    normal=unit(np.linalg.inv(T[:3,:3]).T@x.n)
    delta=points(T,center(x))-center(y)
    assert x.count==y.count
    return dict(corner_rms_mm=float(np.sqrt(np.mean(np.sum((xyz-y.corners())**2,axis=1)))),
       center_mm=float(np.linalg.norm(mid-y.center)),angle_deg=angle(normal,y.n,True),
       selected_center_mm=float(np.linalg.norm(delta)),
       symmetric_offset_mm=float(.5*(abs(delta@normal)+abs(delta@y.n))),
       index_3T=x.preview,index_7T=y.preview,matched_index_pct=100.*int(x.preview==y.preview))
def reduce(rows):
    summary=dict(people=len({r['id'] for r in rows}),n=len(rows)//3,
         methods={m:report([r for r in rows if r['method']==m],METRICS) for m in 'ABC'})
    for a,b in ['AB','AC','BC']:summary[b+'-'+a]=paired(rows,METRICS,(a,b),pair_keys=('id','task','trial'))
    return summary
def main():
    checked();guard=load(GUARD)
    verify_files(guard['files'])
    verify_files(load(MAN/'planning_results.json')['files'])
    subjects={r['scan']:r for r in load(ROSTER)['rows'] if r['study']=='UNC'}
    rows=[]
    for i in range(1,11):
        ident=f'UNC{i:02d}'
        u,v=[subjects[ident+s] for s in ('_3T','_7T')]
        F=world_from_aligned(i,'1');T=np.linalg.inv(F)
        np.testing.assert_allclose(T@np.asarray(u['mask_to_native']),v['mask_to_native'],atol=.001)
        assert u['check_ncc']>.995 and u['tasks']==v['tasks']
        for t in range(4):
            a,b=[load(casepath(r['scan'],t)) for r in (u,v)]
            inv=np.linalg.inv(movement('plan',ident,t))
            for task in u['tasks']:
                for m in 'ABC':
                    x,y=[stack_from_export(obj['plans'][task]['plans'][m]).transform(inv) for obj in (a,b)]
                    rows.append(dict(id=ident,task=task,trial=t,method=m,**compare(x,y,T)))
                assert abs(rows[-3]['corner_rms_mm']-rows[-2]['corner_rms_mm'])<1e-5
                assert np.ptp([r['angle_deg'] for r in rows[-3:]])<.0001
    assert len(rows)==600
    moved=[r for r in rows if r['trial']]
    summaries=dict(moved=reduce(moved),identity=reduce([r for r in rows if not r['trial']]))
    for task in u['tasks']:summaries[task]=reduce([r for r in moved if r['task']==task])
    csvfile(DST/'paired_plans.csv',rows)
    save(DST/'paired_plans.json',summaries)
    save(DST/'paired_evidence.json',dict(files=sign([__file__,DST/'paired_plans.csv',DST/'paired_plans.json']),
        guard=sha(GUARD),scope="Exploratory, 10 participants, five targets. Undo motion, map 3T plan to 7T coordinates using the authors' affine including scale. Normals use inverse transpose. Compare corresponding corners and selected centers. No accuracy claim."))
    for m,tt in summaries['moved']['methods'].items():print(m,*(f"{k}={v['mean']:.3f}" for k,v in tt.items()))
    for c in ('C-A','B-A'):
        print(c,'corner',summaries['moved'][c]['corner_rms_mm']['ci'],'offset',summaries['moved'][c]['symmetric_offset_mm']['ci'])
if __name__=='__main__':main()
