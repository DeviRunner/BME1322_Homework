"""Pre-test contract. Immutable after validation. The main analysis gives each person one vote."""
from . import HERE,ROOT,MODELS,MAN,WORK,OUT,sign,save,load,sha,verify_files
from geometry import ATLAS
from datetime import datetime,timezone
from functools import lru_cache
from .cohorts import records,label
from .motion import count
from . import pyramid
FROZEN=MAN/'reg_frozen.json'
GUARD=MAN/'registration_ready.json'
VERSIONS=('acpc','callosal')
SCOUTS=WORK/'scouts'
PREDS=WORK/'registration'
METHODS=('A','B','C')
def recipe():
    s=load(MODELS/'selection.json')
    assert s['n']==930
    a=s['options'][s['winner']['A']]
    b=s['options'][s['winner']['B']]
    return dict(A=dict(criterion=a[2]),B=dict(prior_weight=b[1]))
def files():
    core=[ROOT/x for x in ('geometry.py','full_model.py','estimator.py','simulate.py')]
    core+=[ROOT/f'plans/whole-{p}.json' for p in VERSIONS]+[ATLAS/'T1w.nii.gz',ATLAS/'brain.nii.gz']
    core+=[HERE/(f+'.py') for f in ('__init__','train','motion','portable','cohorts','pyramid','build','engine','prepare',
                  'develop','register','protocol','reg_scores','stats')]
    core+=[MAN/f for f in ('subjects.json','development.json','images.json','development_people.json','ds001168.json')]
    core+=[MODELS/f for f in ('fit.json','selection.json','cnn/export_test.json','cnn/cnn.json','cnn/portable.npz',
            'cnn/model.pt','cnn/history.json','pyramid/index.json')]
    core+=[MODELS/(c+'_appearance.npz') for c in ('T1','T2','PD')]
    return core
def freeze():
    if FROZEN.exists():verify();return
    assert not PREDS.exists() and not (SCOUTS/'reg').exists()
    verify_files(load(MODELS/'selection.json')['source'])
    verify_files(load(pyramid.DST/'index.json')['files'])
    assert sha(HERE/'train.py')==load(MODELS/'cnn/cnn.json')['trainer']
    assert sha(HERE/'portable.py')==load(MODELS/'cnn/export_test.json')['runner']
    assert sha(HERE/'build.py')==load(MODELS/'fit.json')['builder']
    assert sha(MAN/'subjects.json')==load(MODELS/'fit.json')['subjects']
    f=records('reg')
    assert len(f)==152 and len({r['id'] for r in f})==58
    ident=load(MAN/'subjects.json')['participants']
    assert not set(ident['reg'])&(set(ident['train'])|set(ident['valid']))
    recipe_dict=recipe()
    save(FROZEN,dict(utc=datetime.now(timezone.utc).isoformat(),files=sign(files()),selection=recipe_dict,
       people=58,weighted_volumes=130,extra_qT1=22,
       main="T1w, T2w and PDw, mean over poses and available sequences within subject, then mean across subjects",
       supplemental="quantitative T1 maps from the same 22 Leipzig participants, separately",
       conditions="Identity for equivariance only. Three moved poses per person shared across contrasts. Each translation coordinate in [-10,10) mm. Axis uniform, angle stratified <10 degrees.",
       reference="C fits a new rigid Mattes MI transform directly to every moved 3D acquisition on an anonymous fixed 1.5 mm grid. No test tuning. Full volume is an operational reference, not human ground truth.",
       primary="A/B versus C on same moved image. SO(3) degrees, anchor distance, AC-PC normal angle and absolute normal displacement. Matched secondary callosal plane, Euclidean center and FOV corners.",
       stability="Relative motion error of A, B and C versus applied transform using each method's own identity pose, no MNI frame assumption.",
       threshold="Plane normal <=5 deg AND abs plane displacement <=3 mm for simulation comparison only. Failures count as misses. Report technical failures and reference instability separately.",
       sensitivity="Unflagged C subset requires C multistart rotation and translation <=6 and C relative pose anchor and rotation errors <=5.",
       uncertainty="Seed 1332, 5000 paired subject cluster bootstrap resamples. 2.5th and 97.5th percentiles. No repeated pose is an independent person."),True)
    print("locked",sha(FROZEN),recipe_dict)
def verify():
    z=load(FROZEN)
    verify_files(z['files']);verify_files(load(pyramid.DST/'index.json')['files'])
    assert z['selection']==recipe()
def packet(mode,key,t):return SCOUTS/mode/key/f'{t}.npz'
def pred(key,m):return PREDS/key/(m+'.json')
def tasks():
    return [(label(u),t) for u in records('reg') for t in range(count('reg')+1)]
if __name__=='__main__':freeze()
