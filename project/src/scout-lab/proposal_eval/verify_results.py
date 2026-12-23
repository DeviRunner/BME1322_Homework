"""Audit the released arrays, reproduce every projection, and recalculate the paired summaries.
Runs in the exported results/proposal directory. No original T1, Internet or models needed.
"""
from pathlib import Path
from collections import Counter,defaultdict
from contextlib import contextmanager
from uuid import uuid4
from argparse import Namespace
import csv,hashlib,json,sys
import numpy as np
from fov_stats import read,sha,EDGES,ROLES,VIEWS,METHODS,main as tabulate
import semantic_stats as lang
import human_box
BASE=Path(__file__).resolve().parent
@contextmanager
def scratch():
    # Keep all recomputation local, with no writes to OS user-profile temp folders.
    path=Path.cwd()/('.fov-check-'+uuid4().hex)
    path.mkdir()
    try:yield path
    finally:
        for name in ('fov_summary.csv','fov_paired_tests.csv','repeat.csv','repeat_summary.csv',
             'fov_edges.csv','fov_flags.csv','by_pose.csv','language.json','language_classes.csv',
             'language_cases.csv','blind/semantic_A.csv','blind/semantic_B.csv'):
            (path/name).unlink(missing_ok=True)
        if (path/'blind').exists():(path/'blind').rmdir()
        path.rmdir()
def load(f):return json.loads((BASE/f).read_text(encoding='utf8'))
def close(a,b):
    if a==b:return True
    try:return bool(np.isclose(float(a),float(b),rtol=1e-7,atol=1.e-10))
    except (TypeError,ValueError):return False
def verify_tables(x,y):
    for i,(a,b) in enumerate(zip(read(x),read(y),strict=True)):
        assert a.keys()==b.keys() and all(close(a[k],b[k]) for k in a),(x,i,a,b)
def check_provenance():
    f=load('fov_lock.json');p=load('plans_seal.json');s=load('score_seal.json');lang=load('semantic_seal.json')
    for named,h in [('fov_lock.json',p['protocol']),('plans.json',p['plans']),
                   ('plans_seal.json',s['candidates']),('reference.json',s['references']),('fov.csv',s['file']),
                   ('semantic_lock.json',lang['lock']),('semantic_predictions.csv',lang['hash'])]:
        assert sha(BASE/named)==h,named
    for name in ['split.json','calibration.json','atlas.json','shape.json','scout_support.json','acquisition.json']:
        assert sha(BASE/name)==f['files']['proposal_eval/data/'+name]
    for name in ['prompts.csv','intent_lr.json']:
        assert sha(BASE/name)==load('semantic_lock.json')['files']['scout-lab/proposal_eval/data/'+name]
    pts=load('split.json')['subjects'];assert Counter(d['role'] for d in pts)==dict(train=92,valid=26,lhsdev=20,**ROLES)
    assert len({d['sha'] for d in pts})==len({d['id'] for d in pts})==303
    assert {d['id'] for d in pts if d['role']=='lhsdev'}==set(load('calibration.json')['secondary']['ids'])
    assert {d['id'] for d in pts if d['role']=='train'}==set(load('shape.json')['people'])
    for r in pts:
        assert [t['pose'] for t in r['trials']]==[1,2,3]
        for t in r['trials']:
            H=np.array(t['M']);R=H[:3,:3]
            assert np.allclose(R.T@R,np.eye(3)) and np.linalg.det(R)>.9999
            assert np.max(abs(H[:3,3]))<10 and np.rad2deg(np.arccos(np.clip((np.trace(R)-1)/2,-1,1)))<10
    prompts=read(BASE/'prompts.csv');families=defaultdict(set)
    for r in prompts:families[r['family']].add(r['part'])
    assert len(families)==100 and all(len(v)==1 for v in families.values())
    assert Counter((x['part'],x['label']) for x in prompts)=={(p,k):n for p,n in [('train',20),('valid',5),('test',10)] for k in langkeys}
    assert len({r['id'] for r in prompts})==len({r['request'] for r in prompts})==140
    for letter in ['A','B']:
        data=read(BASE/('blind/semantic_'+letter+'.csv'))
        assert {x['id'] for x in data}=={x['id'] for x in prompts if x['part']=='test'}
        assert all(not x['action'] for x in data)
    print('Provenance and splits verified: 303 people, 140 prompts, 100 semantic groups.')
    return [r for r in pts if r['role'] in ROLES]
langkeys=lang.KEYS

def verify_geometry(persons):
    refs=load('reference.json');plans=load('plans.json')
    field={(x['packet'],x['view'],x['method']):x for x in read(BASE/'fov.csv')}
    assert len(field)==5940 and len(refs)==165 and len(plans)==495
    hits=0;error=0.
    for person in persons:
        id_=person['id'];r=refs[id_]
        V=np.array(r['V']);A=np.array(r['frame']);box=np.array(r['box'])
        native=np.asarray(r['hull'])@V[:3,:3].T+V[:3,3]
        for tr in person['trials']:
            T=np.asarray(tr['M']);k=tr['packet'];p=plans[k]['plans']
            moved=native@T[:3,:3].T+T[:3,3]
            for view in VIEWS:
                for x,y in [('adaptive','fixed'),('checked','fixed_after')]:
                    assert p[view][x]['P']==p[view][y]['P']
                for m in METHODS:
                    row=field[k,view,m];b=p[view][m];D=np.asarray(b['P']);wh=np.asarray(b['wh'])
                    assert row['id']==id_ and row['role']==person['role'] and int(row['pose'])==tr['pose']
                    assert int(row['review'])==b['review'] and int(row['release'])==(not b['review'] and not b['failure'])
                    assert np.allclose(wh,[float(row['width']),float(row['height'])])
                    # Direct projection using scanner dot products, no inverse of the plan axes.
                    axes=D[:3,:2];pts=(moved-D[:3,3])@axes
                    h=.5*np.sum(abs((T@V)[:3,:3].T@axes),axis=0)
                    lo=pts.min(0)-h;hi=pts.max(0)+h
                    # Interval arithmetic for the rotated reference box, independent of the 8-corner method.
                    B=T@A;W=axes.T@B[:3,:3]
                    c=W@box.mean(0)+axes.T@(B[:3,3]-D[:3,3])
                    size=abs(W)@(box[1]-box[0])*.5
                    for prefix,low,high in [('',lo,hi),('box_',c-size,c+size)]:
                        actual=np.r_[wh[0]*.5+low[0],wh[0]*.5-high[0],wh[1]*.5-high[1],wh[1]*.5+low[1]]
                        expected=np.asarray([float(row[prefix+s]) for s in EDGES])
                        error=max(error,max(abs(actual-expected)))
                        assert abs(np.mean(abs(actual-5.))-float(row[prefix+'mae']))<1e-5
                    hits+=1
    assert hits==5940 and error<1e-5
    print('All 5,940 candidates verified. Largest absolute margin difference (mm):',error)
    mapping,mats,entries=human_box.join()
    for row in entries:
        key=(row['packet'],row['view'],row['method'])
        data=np.asarray(refs[row['id']]['box']).T.ravel()
        score=human_box.projection(row,mats[key],dict(zip(human_box.KEYS,data)))
        assert all(close(score[k],row['box_'+k]) for k in score if k!='geom')
    print('240 LHSCPD transforms verified with automatic boxes. No reader labels generated.')
def main():
    pts=check_provenance();verify_geometry(pts)
    with scratch() as t:
        dest=Path(t);tabulate(dest)
        lang.run(Namespace(a=None,b=None,consensus=None,out=dest))
        for item in dest.glob('*.csv'):verify_tables(item,BASE/item.name)
        scores=json.loads((dest/'language.json').read_text(encoding='utf8'))
        orig=load('language.json')
        for k in langkeys:assert k in scores['classes']
        for k in lang.METHODS:
            x,y=scores['methods'][k],orig['methods'][k]
            assert x['confusion']==y['confusion'] and close(x['macro_f1'],y['macro_f1'])
        for x,y in zip(scores['comparisons'],orig['comparisons'],strict=True):
            for k in ['p','p_holm','macro_delta']:assert close(x[k],y[k])
    print('PASS. Recalculated FOV tables, resampling, adjusted p values, per-class scores and confusion matrices.')
if __name__=='__main__':main()
