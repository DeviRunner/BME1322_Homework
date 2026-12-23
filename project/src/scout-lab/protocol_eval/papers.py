"""Replay the historic 6 studies using their original 3-scout packets and frozen registration matrices."""
from pathlib import Path
import json,hashlib
import numpy as np
from PIL import Image
import nibabel as nib
from scan_agent.scanner import checked_plan,solve_plan,gray
from simulate import Scanner
from targeting.sources import read_minc
from .score import trials,csvrows,emit
from .capture import LAB,OUT,PROJECT,read,sha,fixed
from .run import PAPER,ARMS,PRED

PUB=PROJECT/'results/paper_agent'
WORK=LAB/'protocol_eval/work/publications'

def acquire():
    allplans=trials()
    saved=read(PAPER/'atlas.json')
    allscans=[]
    WORK.mkdir(exist_ok=True,parents=True)
    for ref in saved:
        sid=ref['id']
        row=allplans[sid]
        assert ref.get('plan')==row['V1'].get('plan')
        assert ref['stage']==row['V1']['stage']
        if not any('plan' in row[a] for a in ARMS):continue
        for src in read(PAPER/'sources.json'):
            if src['study']!=sid[:2]:continue
            source=LAB/src['path']
            assert sha(source)==src['sha']
            for trial in range(1,4):
                stamp=src['code']+'-p'+str(trial)
                old=PAPER/'scans'/(sid+'-'+stamp)
                info=read(old/'done.json')
                original=read(old/'plan.json')
                assert sha(old/'plan.json')==info['files']['plan.json']
                scouts=PAPER/'scouts'/stamp
                motion=read(scouts/'simulator.json')
                assert sha(scouts/'input.npz')==motion['input_sha']==info['packet']
                H=np.asarray(original['atlasToScannerRAS'])
                M=np.asarray(motion['motion'])
                with np.load(scouts/'input.npz') as f:packet=dict(f)
                if source.suffix=='.mnc':
                    x,A=read_minc(source)
                    scanner=Scanner(x,M@A)
                else:
                    scanner=Scanner.from_file(str(source),M)
                for arm in ARMS:
                    raw=row[arm].get('plan')
                    if raw is None:continue
                    checked_plan(raw)
                    stack,route=solve_plan(H,raw,packet,{})
                    pitch=max(.42,max(stack.fov)/320.)
                    rec=stack.export(pitch)
                    rec.update(plane=raw['plane'],search=route,review=original['review'])
                    if arm=='V1':
                        for key in ('count','preview','fov','thickness','sliceDirection','centerRAS','voxelColumnRowLayerToScannerRAS'):
                            np.testing.assert_allclose(rec[key],original[key],atol=1.e-5)
                    signal,F=scanner.scan(stack,pitch)
                    np.testing.assert_allclose(F,rec['voxelColumnRowLayerToScannerRAS'],atol=1.e-5)
                    if arm=='V1':
                        assert sha(old/'stack.nii.gz')==info['files']['stack.nii.gz']
                        np.testing.assert_allclose(signal,np.asanyarray(nib.load(old/'stack.nii.gz').dataobj),atol=1e-5)
                    if sid=='CH-EN' and trial==1:
                        upper=float(np.percentile(signal[::2,::2,::2],99.8))
                        im=gray(signal[:,:,rec['preview']-1].T,upper*1.02,low=.018*upper,gamma=.92)
                        Image.fromarray(im).save(WORK/(arm+'.png'))
                    used=('plane','basis','fov','count','thickness','preview','sliceDirection','matrixColumnsRowsSlices',
                            'voxelColumnRowLayerToScannerRAS','search','review')
                    allscans.append(dict(id=sid,source=src['code'],trial=trial,arm=arm,pose=motion['motion'],
                        pixel_hash=hashlib.sha256(signal.tobytes()).hexdigest(),stack={k:rec[k] for k in used}))
                    del signal
                del scanner
        print('Replayed',sid,len(allscans),flush=True)
    fixed(OUT/'paper_scans.json',json.loads(json.dumps(allscans,default=lambda x:x.tolist(),allow_nan=False)))
    fixed(OUT/'paper_scans.lock.json',dict(plans=sha(PRED),scans=sha(OUT/'paper_scans.json')))
    return allscans

def score():
    assert read(OUT/'paper_scans.lock.json')==dict(plans=sha(PRED),scans=sha(OUT/'paper_scans.json'))
    scans=read(OUT/'paper_scans.json')
    atlas=trials()
    panels=read(PUB/'panels.json')
    prior=read(PUB/'summary.json')
    rows=[]
    windows=[]
    for r in prior:
        key=r['id']
        sources=[v['code'] for v in read(PAPER/'sources.json') if v['study']==key[:2]]
        for arm in ARMS:
            plan=atlas[key][arm]
            samples=[s for s in scans if s['id']==key and s['arm']==arm]
            passed=len(samples)==3*len(sources)
            measures=[]
            for s in samples:
                p=s['stack'];M=np.array(s['pose'])
                F=np.array(p['voxelColumnRowLayerToScannerRAS'])
                for c in panels:
                    if c['source']!=s['source']:continue
                    same=c['plane']==p['plane']
                    n=M[:3,:3]@c['normal_native'];d=np.array(p['sliceDirection'])
                    angle=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(n,d)),abs(n@d)))
                    idx=(np.linalg.inv(F)@M@np.r_[c['center_native'],1])[:3]
                    dist=abs(idx[2]-p['preview']+1)*p['thickness']
                    xy=bool(((idx[:2]>=-.5)&(idx[:2]<=np.asarray(p['matrixColumnsRowsSlices'][:2])-.5)).all())
                    strict=same and xy and angle<=5 and dist<=3
                    rec=dict(id=key,arm=arm,source=s['source'],trial=s['trial'],window=c['key'],plane=p['plane'],
                             ref=c['plane'],same_plane=int(same),angle_deg=float(angle),offset_mm=float(dist),strict=int(strict))
                    measures.append(rec);windows.append(rec)
            same=[v for v in measures if v['same_plane']]
            view=passed and all(any(v['source']==code for v in same)for code in sources)
            def med(k):
                vals=[[v[k] for v in same if v['source']==code] for code in sources]
                return float(np.median([np.median(x)for x in vals if x])) if same else None
            row=dict(id=key,arm=arm,stage=plan['stage'],plane=plan.get('plane'),basis=plan.get('spec',{}).get('basis'),
                     protocol=(plan.get('protocol') or {}).get('id'),reference='|'.join(r['ref_views']),output=int(passed),
                     correct_plane=int(view),compared=len(measures),comparable=len(same),
                     angle=med('angle_deg'),offset=med('offset_mm'),strict=sum(v['strict'] for v in measures),
                     review=sum(int(s['stack']['review'])for s in samples))
            if arm=='V1':
                assert passed==r['output'] and view==r['orientation_match'] and row['strict']==r['strict']
                if same:np.testing.assert_allclose([row['angle'],row['offset']],[r['angle'],r['offset']],atol=1e-5)
            rows.append(row)
    assert len(rows)==36
    emit('papers.csv',rows)
    emit('paper_windows.csv',windows)
    for arm in ARMS:
        values=[r for r in rows if r['arm']==arm]
        print(arm,'planned, same orientation, strict windows',*[sum(r[k] for r in values) for k in ('output','correct_plane','strict')])
        print('CH-EN',values[0])
if __name__=='__main__':
    import sys
    if '--score-only' not in sys.argv:acquire()
    score()
