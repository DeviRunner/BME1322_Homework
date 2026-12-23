"""Synchronized 64 mT and 3 T scout views for the supplementary frozen protocol."""
from . import MAN,OUT,load,read,sha,verify_files
from .field_runner import verify_design,GUARD,LOCK,DST,cases,key
from .field_source import DIR,ORIGINS,SOURCE
from .render import csvrows,fields,scout_images
from .reg_scores import BASES
from estimator import load_scout
from geometry import require_rigid
import numpy as np
from collections import defaultdict

def check():
    verify_design()
    meta=load(MAN/'field_results.json')
    assert meta['guard']==sha(GUARD) and meta['protocol']==sha(LOCK)
    assert load(GUARD)['protocol']==sha(LOCK)
    verify_files(meta['files'])
    verify_files(load(GUARD)['files'])

def packed(g):
    return dict(people=g['people'],n=g['n'],ref_flag=g['ref_flag'],
       methods={m:{k:v for k,v in z.items() if k in ('pass','cc_pass','angle_deg','normal_offset_mm','movement_deg',
          'movement_origin_mm','zero_inside_source','movement_corner_rms_mm','failed')} for m,z in g['methods'].items()},
       delta=g['B-A']['pass'])

def build(frames):
    check()
    support=load(OUT/'diagnostics/field_support.json')
    assert support['guard']==sha(GUARD)
    verify_files(support['files'])
    stages=load(OUT/'diagnostics/field_B_audit.json')
    assert stages['guard']==sha(GUARD)
    verify_files(stages['files'])
    rows=load(SOURCE)
    records={}
    metrics=defaultdict(dict)
    for r in csvrows(DST/'trials.csv'):
        metrics[r['scan'],int(r['trial'])][r['method']]=r
    matrices={}
    for r in csvrows(DST/'estimates.csv'):
        if int(r['trial'])==0:continue
        T=require_rigid([[float(r['m%d%d'%(i,j)]) for j in range(4)] for i in range(4)])
        a=BASES['acpc'].transform(T)
        matrices[r['scan'],int(r['trial']),r['method']]=dict(xyz=a.center.round(5).tolist(),normal=a.n.round(7).tolist(),
              u=a.u.round(7).tolist(),v=a.v.round(7).tolist())
    for r in rows:
        subject=records.setdefault(r['id'],{})
        vol=subject.setdefault(r['contrast'],{})
        src=vol[r['protocol']]=dict(spacing=r['voxel_size_mm'],shape=r['shape'],midpoint=r['header_midpoint'],
                       distance=r['header_offset_mm'],ax=r['orientation'],qform=r['qform'],sform=r['sform'])
        for origin in ORIGINS:
            name=key(r,origin)
            trials=[]
            for t,f in enumerate(cases(r,origin)[1:],1):
                a=metrics[name,t]
                assert set(a)==set('ABC')
                im,G=load_scout(f)
                np.testing.assert_array_equal(G,frames)
                data=dict(scout=scout_images(im),methods={},flag=int(a['C']['ref_flag']),
                     inside=int(a['C']['zero_inside_source']),**fields(a['C'],'move_deg tx_mm ty_mm tz_mm'.split()))
                for m in 'ABC':
                    record=fields(a[m],'failed pass angle_deg normal_offset_mm movement_deg movement_origin_mm route'.split())
                    if not record['failed']:record['acpc']=matrices[name,t,m]
                    data['methods'][m]=record
                trials.append(data)
            src[origin]=trials
    assert len(records)==11 and len(metrics)==594
    summary={k:packed(g) for k,g in load(DST/'summary.json').items()}
    for (scan,t),measured in metrics.items():
        row=measured['C']
        group=summary['/'.join([row['origin'],row['protocol'],row['contrast']])]
        for m,trial in measured.items():
            z=group['methods'][m]['movement_deg']
            z['samples']=z.get('samples',0)+int(bool(trial['movement_deg']))
    paired={k:{m:v for m,v in g.items() if m in ('pass','movement_deg','movement_origin_mm')}
             for k,g in load(DST/'paired.json').items()}
    return dict(summary=summary,paired=paired,records=records,license=read(DIR/'LICENSE.txt'),support=load(DST/'support.json'),
          stages=load(OUT/'diagnostics/field_B_stages.json'),
          protocol=sha(LOCK),guard=sha(GUARD))
