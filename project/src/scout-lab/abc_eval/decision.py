"""Exploratory evaluation of *already acquired* layers and search behavior. Never used in training or inference."""
from . import OUT,MAN,HERE,WORK,load,save,sha,verify_files,sign
from .plan_protocol import checked
from .plan_runner import casepath,key
from .plan_scores import center,support,table
from .planning_data import label_volume,roi
from .motion import movement
from .render import csvrows
from .stats import csvfile
from targeting.agent import stack_from_export
from geometry import points
from collections import defaultdict,Counter
import numpy as np
PAPER=('paper_rms_mm','reachable_rms_mm','selection_excess_mm','tilt_residual_mm','paper_fov_pct','paper_5mm_pct','reachable_5mm_pct')
LABEL=('band_rel_pct','reachable_band_pct','selection_excess_pct','coverage_pct')
def grid(st):
    return (st.centers()-st.center)@st.n
def within(st,xyz,ideal,selected):
    """Best possible five-mm target band if a human could choose among the predicted slice centers."""
    _,inside=support(st,xyz)
    z=np.sort((xyz[inside]-st.center)@st.n)
    d=grid(st)
    n=np.searchsorted(z,d+2.5+1e-8,side="right")-np.searchsorted(z,d-2.5-1e-8,side="left")
    values=100.*n/ideal
    assert abs(values[st.preview-1]-selected)<.00001 and values.max()<100.00001
    return dict(reachable_band_pct=float(values.max()),selection_excess_pct=float(values.max()-selected),
                best_available_band_layer=int(values.argmax()+1))
def reference(st,xyz,ref,score,pct):
    """Minimum paper distance on that fixed stack; direction, FOV and layer spacing cannot change."""
    O=ref['plane']
    n=np.asarray(O['normal_native'])
    d=(xyz-O['position_native'])@n
    k=np.abs(d)<=1.+1e-6
    assert k.any()
    proj=xyz[k]-d[k,None]*n
    z=(proj-st.center)@st.n
    _,ok=support(st,proj)
    values=grid(st)
    sq=(values-z.mean())**2+z.var()
    w=np.sort(z[ok])
    ninside=np.searchsorted(w,values+2.5,side='right')-np.searchsorted(w,values-2.5,side='left')
    assert abs(np.sqrt(sq[st.preview-1])-score)<1e-5
    assert abs(ninside[st.preview-1]*100/len(proj)-pct)<1e-5
    return dict(reachable_rms_mm=float(np.sqrt(sq.min())),best_available_paper_layer=int(sq.argmin()+1),
                selection_excess_mm=float(score-np.sqrt(sq.min())),tilt_residual_mm=float(np.std(z)),
                reachable_5mm_pct=float(ninside.max()*100/len(proj)))
def behavior(part):
    methods=defaultdict(dict)
    for r in part:methods[(r['scan'],r['task'],r['trial'])][r['method']]=r
    ref=list(methods.values())
    assert len(ref)*3==len(part)
    def compare(m):
        changes=[]
        for r in ref:
            before,after=r['A'],r[m]
            d=after['band_rel_pct']-before['band_rel_pct']
            changes.append(d)
        S=np.array(changes)
        return dict(improved=int((S>1e-6).sum()),same=int((abs(S)<=1e-6).sum()),worse=int((S< -1e-6).sum()))
    trips=[r['C'] for r in ref];b=[r['B'] for r in ref]
    vis=[r for r in trips if r['visible']]
    approved=[r for r in trips if r['applied']]
    assert len(vis)>=len(approved)
    return dict(n=len(ref),rerank_moved=int(sum(r['moved'] for r in b)),search_applied=len(approved),
       any_visible=len(vis),no_support=len(ref)-len(vis),other_rejection=len(vis)-len(approved),
       B=compare('B'),C=compare('C'))
def run(stage=False):
    checked()
    if stage:
        home=WORK/'first_available';base=home/'results';man=home/'manifests'
    else:base=OUT;man=MAN
    d=base/'planning';dst=base/'diagnostics'
    guard=man/'planning_ready.json';ver=man/'planning_results.json'
    assert load(ver)['outputs']==sha(guard)
    verify_files(load(ver)['files']);verify_files(load(guard)['files'])
    obs=load(man/'plan_subjects.json')['rows']
    refs=load(d/'references.json')
    data={(r['scan'],r['task'],int(r['trial']),r['method']):r for r in csvrows(d/'target.csv')}
    rows=[]
    for person in obs:
        if person['study']=='HE':continue
        mask=label_volume(person);scan=person['scan']
        for target in person['tasks']:
            xyz=roi(person,mask,target)
            for j in [1,2,3]:
                case=load(casepath(scan,j))
                if 'error' in case:raise RuntimeError('Incomplete prediction '+scan)
                for m in 'ABC':
                    plan=case['plans'][target]['plans'][m]
                    st=stack_from_export(plan).transform(np.linalg.inv(movement('plan',key(person),j)))
                    lab=data[scan,target,j,m]
                    observed=float(lab['band_rel_pct'])
                    record=dict(id=person['id'],scan=scan,study=person['study'],field_T=person['field_T'],task=target,
                       trial=j,method=m,preview=st.preview,count=st.count,band_rel_pct=observed,failure_pct=float(lab['failure_pct']),
                       coverage_pct=float(lab['coverage_pct']),visible=float(lab['search_any_visible_pct'])>0,
                       applied=float(lab['search_apply_pct'])>0,moved=float(lab['moved_pct'])>0,
                       **within(st,xyz,float(lab['ideal_5mm_voxels']),observed))
                    if lab['paper_panel']:
                        old=float(lab['paper_rms_mm']);pct=float(lab['paper_5mm_pct'])
                        record.update(paper_panel=lab['paper_panel'],paper_rms_mm=old,paper_5mm_pct=pct,
                           paper_fov_pct=float(lab['paper_fov_pct']),**reference(st,xyz,refs[lab['paper_panel']],old,pct))
                    rows.append(record)
                assert abs(rows[-3]['reachable_band_pct']-rows[-2]['reachable_band_pct'])<1e-6
                if lab['paper_panel']:assert abs(rows[-3]['reachable_rms_mm']-rows[-2]['reachable_rms_mm'])<1e-6
    on_paper=[r for r in rows if 'paper_panel' in r]
    s={'paper':table(on_paper,PAPER,'paper')}
    for name in ['UNC','THA','ED','UNC/3T','UNC/7T']:
        if '/' in name:
            sub=[r for r in rows if r['study']=='UNC' and int(name[4])==r['field_T']]
        else:sub=[r for r in rows if r['study']==name]
        if sub:
            s[name]=dict(**table(sub,LABEL),actions=behavior(sub))
    csvfile(dst/'locked_stacks.csv',rows)
    save(dst/'locked_stacks.json',s)
    for name,v in s.items():
        k='reachable_rms_mm' if name=='paper' else 'reachable_band_pct'
        print(name,*(round(t[k]['mean'],2) for t in v['methods'].values()),v.get('actions',''))
    save(dst/'evidence.json',dict(protocol="Post hoc. Uses reference annotations only after the main predictions were sealed. No re-planning or re-estimation.",
          results=sha(ver),files=sign([__file__,dst/'locked_stacks.csv',dst/'locked_stacks.json'])))
if __name__=='__main__':
    import sys
    run('--stage' in sys.argv)
