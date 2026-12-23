"""Independent physical-space verification of the sealed end-to-end data and image metrics.
Does not import model or scoring code. No API calls, no modifications to the sealed files.
"""
from . import *
import numpy as np,nibabel as nib
from PIL import Image
from math import acos,degrees,atan2
from collections import Counter
from statistics import median
def check():
    p=checkseal()
    lock=read(OUT/'scans_sealed.json')
    sem=read(OUT/'decisions_sealed.json')
    assert lock['decisions']==sha(OUT/'decisions_sealed.json')
    assert sem['replies']==sha(WORK/'replies.jsonl') and sem['atlas']==sha(WORK/'atlas.json')
    assert sem['inputs']==sha(OUT/'protocol.json')and sem['semantic']==sha(OUT/'semantics.json')
    ids=read(WORK/'blind.json')
    replies=[json.loads(s)for s in (WORK/'replies.jsonl').read_text(encoding='utf8').splitlines()]
    assert len(replies)==len(set(e['id']for e in replies))==11
    assert all(p['frozen_utc']<=q['utc']<=lock['utc']and q['sha256']==p['queries'][q['id']] for q in replies)
    assert len(ids)==12
    assert not any(any(x in r['request'].lower() for x in ['sagittal','coronal','axial','stereotactic angle','fig.','轴位','矢状','冠状','图 1','图 2'])for r in ids)
    for s in read(OUT/'studies.json'):
        x=next(i['request']for i in ids if i['id']==s['key']+'-EN')
        assert s['sha256']==digest(x)
    pyr=LAB/'abc_eval/models/pyramid/index.json'
    assert sha(pyr)==read(OUT/'appearance_check.json')['index']
    assert all(sha(LAB/f)==v for f,v in read(pyr)['files'].items())
    inputs=read(WORK/'sources.json')
    known=read(LAB/'abc_eval/manifests/images.json')
    assert all(sha(LAB/x['path'])==x['sha'] for x in inputs)
    assert not {x['sha']for x in inputs}&{a['sha']for a in known if a['split']!='test'}
    motions={}
    for k,h in lock['simulators'].items():
        base=WORK/'scouts'/k; s=read(base/'simulator.json')
        assert sha(base/'simulator.json')==h and sha(base/'input.npz')==s['input_sha']
        with np.load(base/'input.npz',allow_pickle=False)as u:
            assert set(u)=={'images','pixel_to_scanner'}and u['images'].shape==(3,161,161)
            assert np.isfinite(u['images']).all()
            np.testing.assert_allclose(u['pixel_to_scanner']@np.array([80.,80.,0.,1.]),np.tile([0.,0.,0.,1.],(3,1)))
        M=np.array(s['motion']);R=M[:3,:3]
        np.testing.assert_allclose(R.T@R,np.eye(3),atol=1.e-8)
        assert max(abs(M[:3,3]))<10 and degrees(acos((np.trace(R)-1)/2))<10
        motions[k]=M
    win={w['key']:w for w in read(OUT/'panels.json')}
    trials=read(OUT/'trials.json')
    metrics=read(OUT/'scores.json')
    assert len(win)==21 and len(trials)==42 and len(metrics)==126
    assert len({(z['run'],z['window'])for z in metrics})==126
    for z in metrics:assert win[z['window']]['source']==z['volume']
    totals=read(OUT/'totals.json');analyzed=0;nimages=0
    for v in trials:
        k=v['run'];d=scanpath(k)
        if v['state']!='acquired':
            assert not (d/'stack.nii.gz').exists()
            assert all('offset_mm'not in q for q in metrics if q['run']==k)
            continue
        assert sha(d/'done.json')==lock['results'][k]
        st=read(d/'done.json')
        assert all(sha(d/f)==h for f,h in st['files'].items())
        base=v['volume']+'-p'+str(v['trial'])
        assert sha(WORK/'scouts'/base/'input.npz')==st['packet']
        m=motions[base];r=read(d/'plan.json');g=nib.load(d/'stack.nii.gz')
        pos=np.array([e['centerRAS']for e in r['slices']])
        ij=(np.array(g.shape[:2])-1)/2
        F=g.affine
        u=F[:3,0]/np.linalg.norm(F[:3,0]);v2=F[:3,1]/np.linalg.norm(F[:3,1]);n=F[:3,2]/np.linalg.norm(F[:3,2])
        assert np.allclose(pos,F[:3,3]+ij@F[:3,:2].T+np.arange(g.shape[2])[:,None]*F[:3,2],atol=4e-5)
        np.testing.assert_allclose(g.get_qform(),F,atol=8.e-5)
        nimages+=g.shape[2]
        for a in (row for row in metrics if row['run']==k):
            analyzed+=1; ref=win[a['window']]
            l,t,ri,b=ref['bbox'];W=ri-l;H=b-t
            raw=np.array(ref['center_native']);c=m[:3,:3]@raw+m[:3,3]
            U=m[:3,:3]@np.array(ref['u_pixel']);V=m[:3,:3]@np.array(ref['v_pixel'])
            q=np.cross(U,V);q/=np.linalg.norm(q)
            angle=degrees(atan2(np.linalg.norm(np.cross(q,n)),abs(q@n)))
            offsets=abs((pos-c)@n);off=offsets[r['preview']-1]
            rms=np.sqrt(off**2+(W**2-1)*(U@n)**2/12+(H**2-1)*(V@n)**2/12)
            np.testing.assert_allclose([angle,off,rms,np.min(offsets)],
                [a['angle_deg'],a['offset_mm'],a['recommended_RMS_mm'],a['nearest_offset_mm']],atol=2e-5)
            assert np.argmin(offsets)+1==a['nearest_layer']
            dx=np.arange(W)-(W-1)/2;dy=np.arange(H)[:,None]-(H-1)/2
            def axis(ax):return (c-np.array(r['centerRAS']))@ax+(U@ax)*dx+(V@ax)*dy
            valid=(abs(axis(u))<r['fov'][0]/2)&(abs(axis(v2))<r['fov'][1]/2)
            finite=valid&(abs(axis(n))<g.shape[2]*r['thickness']/2)
            center=all(abs((c-r['centerRAS'])@ax)<s/2 for ax,s in zip([u,v2],r['fov']))
            np.testing.assert_allclose([finite.mean()*100,valid.mean()*100],[a['window_in_stack_pct'],a['footprint_pct']],atol=.001)
            match=v['plane']==ref['plane']and angle<=5 and off<=3 and center
            assert bool(match)==a['strict'] and bool(match and valid.mean()>=.90 and rms<=3)==a['strict_window']
    assert analyzed==81 and nimages==1173
    for arm in ['EN','ZH']:
        scores=[r for r in metrics if r['arm']==arm and 'strict'in r]
        groups={r['study']for r in scores}
        direct={r['study']for r in scores if r['same_plane']}
        assert (len(groups),len(direct))==(totals[arm]['completed'],totals[arm]['matched'])
        assert sum(r['strict']for r in scores)==2 and sum(r['strict_window']for r in scores)==0
        for z in [r for r in read(OUT/'summary.json') if r['arm']==arm]:
            q=[r for r in scores if r['same_plane'] and r['id']==z['id']]
            if q:
                assert median(r['angle_deg']for r in q)==z['angle']
                assert median(r['offset_mm']for r in q)==z['offset']
    print('PASS',len(win),'windows,',len(replies),'API receipts,',len(motions),'unique scout packets,',len(lock['results']),'stacks,',nimages,'layers,',analyzed,'geometric comparisons independently recovered.')
if __name__=='__main__':check()
