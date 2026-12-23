"""Retrospective validation of the operational full-volume reference on two historical AFID holdouts.
No new participant in the main evaluation. The model sees intensities only. Do not tune based on this audit.
"""
from . import HERE,ROOT,MAN,WORK,OUT,load,save,sign,sha,verify_files
from .protocol import verify,FROZEN,GUARD as PRIMARY,packet
from .motion import observe,movement
from .register import full
from .engine import solve_arrays
from geometry import ATLAS,require_rigid
from simulate import Scanner,native_file
from estimator import load_scout
from datetime import datetime,timezone
from concurrent.futures import ProcessPoolExecutor,as_completed
import argparse,time
import numpy as np,nibabel as nib

LOCK=MAN/'manual_frozen.json'
GUARD=MAN/'manual_ready.json'
ROSTER=MAN/'manual_subjects.json'
DST=OUT/'manual'
RUNS=WORK/'manual'
def key(r):return 'history_'+r['cohort']+'_'+r['id']
def predictions(r):return RUNS/(key(r)+'.json')
def inputs(r):return [packet('manual',key(r),i) for i in range(4)]
def participant(group,s):
    if group=='SNSX':
        source=native_file(s)
        ref=ROOT/'data/ds004470'/(s+'_afids.fcsv')
        family='original'
    else:
        source=ROOT/'external/data/images'/(s+'.nii.gz')
        ref=ROOT/'external/data/reference'/(s+'.fcsv')
        family='external'
    image=nib.load(source)
    assert len(image.shape)==3 and image.header.get_xyzt_units()[0]=='mm'
    digest=sha(source)
    history=ROOT/'external/results/predictions'/family/(s+'.json')
    assert digest==load(history)['geometry']['sha256']
    return dict(id=s,cohort=group,field_T=7 if group=='SNSX' else 1.5,source=source.relative_to(ROOT).as_posix(),
       reference=ref.relative_to(ROOT).as_posix(),sha=digest,label_sha=sha(ref),shape=list(image.shape),affine=image.affine)
def audit(rows):
    ids={r['id'] for r in rows}
    files={r['sha'] for r in rows}
    assert len(ids)==len(files)==len(rows)==60
    assert ids.issubset(set(load(MAN/'subjects.json')['historical_protected']))
    other=[(r['id'],r['sha']) for r in load(MAN/'images.json')]
    other.extend((r['id'],r['image']['sha']) for r in load(MAN/'plan_subjects.json')['rows'])
    assert not ids.intersection(i for i,h in other) and not files.intersection(h for i,h in other)
    assert not ids.intersection(i['id'] for i in load(MAN/'field_subjects.json'))
    if (MAN/'field_images.json').exists():
        assert not files.intersection(i['sha'] for i in load(MAN/'field_images.json'))
def verify_design():
    verify()
    spec=load(LOCK)
    assert spec['primary']==sha(FROZEN) and spec['primary_outputs']==sha(PRIMARY)
    verify_files(spec['files'])
    audit(load(ROSTER))
def freeze():
    if LOCK.exists():verify_design();return
    verify()
    assert not RUNS.exists()
    rows=[participant('SNSX',s) for s in load(ROOT/'protocol.json')['held_out']]
    rows.extend(participant('LHSCPD',s) for s in load(ROOT/'external/frozen.json')['external_ids'])
    audit(rows)
    save(ROSTER,rows,True)
    controls=[ROSTER,MAN/'plan_subjects.json',MAN/'field_subjects.json',HERE/'manual_run.py',HERE/'manual_score.py',
            ROOT/'protocol.json',ROOT/'external/frozen.json',ROOT/'references.py',ATLAS/'afids.fcsv']
    save(LOCK,dict(primary=sha(FROZEN),primary_outputs=sha(PRIMARY),utc=datetime.now(timezone.utc).isoformat(),files=sign(controls),
      role='Retrospective check after seeing the primary results. Shared public historical holdouts were analyzed in earlier courses of development. Do not call these new external participants. No change of methods, model weights, thresholds or primary estimates.',
      groups='All 20 historical non-training SNSX scans and all 40 LHSCPD scans, never pooled. No overlap with training, validation, any current test subject or paired-field supplement.',
      input='Native file origin, one identity and three random perturbations using the frozen reg generator and history-specific keys. Identity for motion reliability only.',
      reference='Use native manual AFIDs at scoring. AC and PC define the anteroposterior direction and midpoint. Fit a midsagittal plane from 10 single landmarks and 11 bilateral pair midpoints. Use that frame to transform the same atlas AC-PC plan, not a manually prescribed FOV.',
      measures='Compare methods A/B/C against the manual frame using main thresholds. Compare A/B against C on identical trials, counting C-agreement/manual-miss and its converse. C flags unchanged. Average within participant then equally across people. Use descriptive 5000 paired person bootstrap intervals.',
      details='Also report raw AC/PC target distances and a separate AFID19/20 genu-splenium direction and midpoint, not the outer callosal boundary line. No exposure of ground truth to the solvers.'),True)
    print('Retrospective protocol',sha(LOCK),flush=True)
def predict(r):
    files=inputs(r)
    path=predictions(r)
    if path.exists():
        stored=load(path)
        assert stored['protocol']==sha(LOCK) and stored['files']==sign(files) and stored['sha']==r['sha']
        return stored['failures']
    p=ROOT/r['source']
    assert sha(p)==r['sha']
    im=nib.load(p)
    F=im.affine
    np.testing.assert_allclose(F,r['affine'])
    v=np.asanyarray(im.dataobj,dtype=np.float32)
    assert np.all(np.isfinite(v)) and v.max()>0
    spec=load(FROZEN)['selection']
    output={m:[] for m in 'ABC'}
    bad=0
    for t,f in enumerate(files):
        obs=observe(v,F,'reg',key(r),t)
        if not f.exists():
            f.parent.mkdir(parents=True,exist_ok=True)
            with f.with_suffix('.tmp').open('wb') as stream:np.savez(stream,**obs)
            f.with_suffix('.tmp').replace(f)
        a,G=load_scout(f)
        np.testing.assert_array_equal(a,obs['images'])
        np.testing.assert_array_equal(G,obs['pixel_to_scanner'])
        for m in 'ABC':
            grid=Scanner(v,movement('reg',key(r),t)@F).volume(1.5) if m=='C' else None
            begin=time.perf_counter()
            try:
                out=full(*grid) if m=='C' else solve_arrays(a,G,m,**spec[m])
                require_rigid(out['scanner_from_atlas'])
                out['status']='ok'
            except (ValueError,RuntimeError,FloatingPointError) as e:
                out=dict(status='error',reason=str(e)[:500]);bad+=1
            out['trial']=t;out['seconds']=time.perf_counter()-begin
            output[m].append(out)
    save(path,dict(protocol=sha(LOCK),files=sign(files),sha=r['sha'],results=output,failures=bad),True)
    return bad
def seal(rows):
    paths=[]
    for r in rows:
        path=predictions(r);y=load(path)
        assert y['files']==sign(inputs(r)) and y['sha']==r['sha'] and y['protocol']==sha(LOCK)
        assert all(len(y['results'][m])==4 for m in 'ABC')
        paths.extend([path,*inputs(r)])
    files=sign(paths)
    assert len(files)==300
    if GUARD.exists():assert files==load(GUARD)['files']
    else:save(GUARD,dict(protocol=sha(LOCK),utc=datetime.now(timezone.utc).isoformat(),files=files),True)
    print('Sealed',len(paths),'files',sha(GUARD),flush=True)
def main():
    a=argparse.ArgumentParser()
    a.add_argument('--workers',type=int,default=3);a.add_argument('--freeze',action='store_true')
    args=a.parse_args()
    freeze()
    if args.freeze:return
    start=time.time();failures=0
    rows=load(ROSTER)
    with ProcessPoolExecutor(args.workers) as pool:
        pending=[pool.submit(predict,r) for r in rows]
        for j,f in enumerate(as_completed(pending),1):
            failures+=f.result()
            if j%5==0 or j==1:print(j,len(rows),'failures',failures,'seconds',round(time.time()-start),flush=True)
    seal(rows)
if __name__=='__main__':main()
