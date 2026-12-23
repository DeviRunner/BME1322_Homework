"""One calibration-free interface for all three planning strategies.
Input: a plain three-plane packet, a fixed B pose, and pre-parsed template geometry.
No target masks from a participant, article, scanner prescription or extra scouts are accessible.
"""
import numpy as np
from targeting.agent import prompt,stack_from_export,prediction
from targeting.rank import rerank
from targeting.regions import groups
from geometry import Stack
from estimator import validate
from .engine import solve_arrays
COMMANDS={
    'caudate':('双侧尾状核','横断','caudate','both',1),
    'putamen':('双侧壳核','横断','putamen','both',1),
    'thalamus':('双侧丘脑','横断','thalamus','both',1),
    'cerebellum':('左侧小脑半球','矢状','cerebellum','left',1),
    'hippocampus':('双侧海马','冠状','hippocampus','both',1),
    'thal_cor':('左侧丘脑','冠状','thalamus','left',1),
    'thal_ax':('左侧丘脑','横断','thalamus','left',1),
    'hippo_real':('双侧海马','冠状','hippocampus','both',2),
    'cg':('左侧扣带回','矢状','cingulate','left',1),
    'sfg':('左侧额上回','矢状','superiorFrontal','left',1),
    'smg':('左侧缘上回','矢状','supramarginal','left',1),
}
PLAN_METHODS=('A','B','C')
def compile_prompts(keys):
    t={}
    for k in sorted(keys):
        text,axis,region,side,th=COMMANDS[k]
        ask=f'观察{text}，{axis}位，只覆盖目标区，层厚{th}毫米'
        obj=prompt(ask,"command","")
        plan=obj['plan']
        assert (plan['target']['key'],plan['target']['side'])==(region,side)
        assert plan['plane']=={'矢状':'sagittal','横断':'axial','冠状':'coronal'}[axis]
        assert plan['scope']=='target' and plan['thickness']==th and plan.get('gap',0)==0.
        assert len(groups(plan))==(2 if side=='both' else 1)
        Stack.from_plan(plan)
        t[k]=dict(command=ask,plan=plan)
    return t
def register(first,params):
    if set(first)!={'images','pixel_to_scanner'}:raise ValueError('Only three scanner images with geometry are accepted')
    return solve_arrays(*validate(first['images'],first['pixel_to_scanner']),'B',**params)
def prescribe(reg,plan,first):
    pred=prediction(reg,plan,first,obs=None,pitch=1.)
    assert "local" not in pred and pred['strict']['observations']==3
    a=pred['base']['plan']
    b=rerank(plan,reg,a)
    c=pred['strict']['plan']
    ev=pred['strict']['evidence']
    assert ev['method']=='three-visible'
    x,y,z=[stack_from_export(o) for o in (a,b,c)]
    assert (x.count,x.thickness,x.gap)==(y.count,y.thickness,y.gap)==(z.count,z.thickness,z.gap)
    assert np.allclose(x.centers(),y.centers()) and np.allclose(x.corners(),y.corners())
    for t in (y,z):
        assert np.allclose(t.n,x.n) and np.allclose(t.fov,x.fov)
    if not ev['applied']:assert np.allclose(z.center,x.center) and z.preview==x.preview
    return dict(plans=dict(A=a,B=b,C=c),search=ev,views=3,flags=reg['diagnostics']['flags'])
