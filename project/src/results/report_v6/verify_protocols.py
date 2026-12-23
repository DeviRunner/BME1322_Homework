"""Read-only checks for Figures 1–4, 9 and Table 3. Run in place or in the report ZIP.

Use only local test answers, plans, matched-window geometry and per-visit measurements.
No raw volumes, third-party services or model weights are read.
"""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import runpy
from statistics import median

import numpy as np

D = Path(__file__).resolve().parent
P = D.parents[1]
G = D.parent / 'protocol_guides'
ARMS = ('V1', 'V2', 'V3')


def rows(stem, directory=G):
    with (directory / (stem + '.csv')).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def records(name):
    return json.loads((G / (name + '.json')).read_text(encoding='utf8'))


def close(actual, fields):
    np.testing.assert_allclose(actual, np.asarray(fields, dtype=float), atol=1.e-9, rtol=1.e-9)


def protocols():
    q = {r['id']: r for r in rows('questions', D)}
    hist = rows('legacy')
    assert len(q) == len(hist) == 40
    assert all(q[r['id']]['gold'] == r['gold'] and
               q[r['id']]['agent'] == r['V1'] == r['V2'] == r['V3'] for r in hist)
    totals = {r['arm']: r for r in rows('totals')}
    decisions = {(r['id'],r['arm']):r for r in rows('by_prompt')}
    groups = sorted({r['group'] for r in decisions.values() if r['family'] != 'stop'})
    ids = [f'T{g}-{lang}' for g in groups for lang in ('zh','en')]
    assert len(groups) == 24 and sum(decisions[i,'V1']['goal']=='hippocampus' for i in ids) == 22
    answers = {}
    for arm, expected in zip(ARMS, [(45,44,29),(45,45,43),(45,45,45)]):
        case = [decisions[i,arm] for i in ids]
        assert len(case) == int(totals[arm]['n']) == 48
        assert all(len(r['candidates'].split('|'))<=4 for r in case)
        for col, stat, value in zip(('produced','plane_ok','correct'), ('produced','plane','strict'), expected):
            assert sum(int(r[col]) for r in case) == int(totals[arm][stat]) == value
        assert int(totals[arm]['n_correct']) == 30 and round(float(totals[arm]['macro_f1']),4)==0.7614
        close(expected[-1]/48*100, totals[arm]['exact_pct'])
        answers[arm] = np.array([int(r['correct']) for r in case])
    assert {i for i in ids if decisions[i,'V3']['correct']!=decisions[i,'V2']['correct']} == {'T06-en','T06-zh'}
    for i in ('T06-en','T06-zh'):
        assert [decisions[i,a]['basis'] for a in ARMS] == ['acpc','acpc','parallel']
    for i in ('T09-zh','T09-en'):
        assert [decisions[i,a]['basis'] for a in ARMS] == ['acpc','callosal','callosal']
    calls = [json.loads(l) for l in (G/'choices.jsonl').read_text('utf8').splitlines()]
    assert {x['id'] for x in calls}.intersection(ids)=={i for i in ids if decisions[i,'V3']['via']=='model'}
    assert len([i for i in ids if decisions[i,'V3']['via']=='model'])==26
    idx=np.random.default_rng(12162026).integers(0,24,size=(20000,24))
    for r in rows('comparisons'):
        delta = (answers[r['method']] - answers[r['reference']]).reshape((24,2)).mean(axis=1)*100
        lo,hi = np.percentile(delta[idx].mean(axis=1),[2.5,97.5])
        close([delta.mean(),lo,hi],[r[k] for k in ('change_pp','lo','hi')])
    print('PASS history matches all 40 Agent decisions. Task-paired 95% intervals, 26 second calls, 1 paired V3 gain.')


def physical():
    poses=rows('physical_poses')
    subjects=rows('physical_subjects')
    summary=rows('physical_summary')
    assert len(subjects)==54 and len(summary)==12
    visits={(r['arm'],r['person'],r['trial']):r for r in records('visits')}
    assert len(poses)==len(visits)==162
    for x in poses:
        v=visits[x['arm'],int(x['person']),int(x['trial'])]
        assert x['scan_hash']==v['scan_hash']
        assert x['basis']==v['basis']==('stem' if x['arm']=='V1' else 'perpendicular')
        assert int(x['review'])==int(v['plan']['review'])
    ids=sorted({int(r['person']) for r in poses})
    assert ids==[i for i in range(1,21) if i not in (10,12)]
    idx=np.random.default_rng(21007).integers(0,18,size=(20000,18))
    for arm in ARMS:
        assert sum(int(p['review']) for p in poses if p['arm']==arm)==35
    for metric in ['angle_deg','pca_deg','offset_mm','coverage_pct']:
        values={}
        for arm in ARMS:
            data=[]
            for i in ids:
                group=[r for r in poses if r['arm']==arm and int(r['person'])==i]
                assert sorted(int(r['trial']) for r in group)==[1,2,3]
                avg=np.mean([float(r[metric]) for r in group])
                person,=[r for r in subjects if r['arm']==arm and int(r['person'])==i]
                close(avg,person[metric])
                data.append(avg)
            values[arm]=np.array(data)
            delta=values[arm]-values['V1']
            lo,hi=np.percentile(delta[idx].mean(axis=1),[2.5,97.5])
            report,=[r for r in summary if r['metric']==metric and r['arm']==arm]
            close([values[arm].mean(),delta.mean(),lo,hi],[report[k] for k in ('mean','delta_v1','lo','hi')])
            improve=delta if metric=='coverage_pct' else -delta
            assert int(report['better'])==sum(improve>1e-8) and int(report['worse'])==sum(improve< -1e-8)
        close(values['V2'],values['V3'])
        print(metric, 'V1 to V2/V3',*[round(values[a].mean(),4) for a in ARMS[:2]],'delta 95%',round(lo,4),round(hi,4))
    print('PASS 18 equal-weight people, 3 poses per person, confidence intervals and flags.')


def papers():
    scans=records('paper_scans')
    windows=rows('paper_windows')
    old={(r['study']+'-EN',r['trial'],r['window']):r for r in rows('paper_trials',D) if r['state']=='acquired'}
    assert len(old)==39 and len(scans)==72 and len(windows)==243
    for arm,passed in zip(ARMS,(4,8,8)):
        group=[r for r in windows if r['arm']==arm]
        series=[r for r in scans if r['arm']==arm]
        assert len(group)==81 and len(series)==24 and sum(int(r['stack']['review'])for r in series)==18
        assert sum(int(r['strict'])for r in group)==passed
        assert Counter(r['id'][:2] for r in group if int(r['strict']))==Counter({'TU':4,'CH':passed-4})
        assert len({r['id'] for r in group if int(r['same_plane'])})==5
        assert len({r['id'] for r in group})==8
        for r in group:
            assert int(r['same_plane'])==int(r['plane']==r['ref'])
            if int(r['strict']):
                assert int(r['same_plane']) and float(r['angle_deg'])<=5 and float(r['offset_mm'])<=3
            if r['id'].endswith('-EN') and arm=='V1':
                q=old[(r['id'],r['trial'],r['window'])]
                close([float(r['angle_deg']),float(r['offset_mm'])],[q['angle_deg'],q['offset_mm']])
                assert (q['strict']=='True')==bool(int(r['strict']))
        for p in rows('papers'):
            if p['arm']!=arm: continue
            measurements=[r for r in group if r['id']==p['id']]
            matched=[r for r in measurements if int(r['same_plane'])]
            assert len(measurements)==int(p['compared']) and len(matched)==int(p['comparable'])
            assert int(p['output'])==bool(measurements) and int(p['correct_plane'])==bool(matched)
            assert int(p['strict'])==sum(int(r['strict']) for r in measurements)
            if matched:
                for k,cell in [('angle_deg','angle'),('offset_mm','offset')]:
                    close(median(float(r[k]) for r in matched),p[cell])
            if p['id']=='CH-EN':
                assert len(matched)==24 and len({r['window'] for r in matched})==8
                assert [round(float(p[k]),2)for k in ('angle','offset')]==([21.97,11.64] if arm=='V1' else [5.16,12.00])
    for tr in (1,2,3):
        runs=[r for r in scans if r['trial']==tr and r['id']=='TU-EN']
        assert len(runs)==3 and len({r['pixel_hash'] for r in runs})==1
        for r in runs:
            st=r['stack']
            assert (st['basis'],st['count'],st['thickness'])==('acpc',34,1) and st['review']
    print('PASS 6 papers, 12 inputs per version, 24 series and 81 non-independent window comparisons. Counts 4, 8, 8.')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Use regular Python without -O to enable assertions.')
    runpy.run_path(str(P/'scout-lab/protocol_eval/verify_tables.py'),run_name='__main__')
    for path,h in records('methods.lock')['files'].items():
        if path in ('scout-lab/scan_agent/protocols.json','scout-lab/scan_agent/protocols.py','scout-lab/scan_agent/web/protocol-plan.js'):
            assert hashlib.sha256((P/path).read_bytes()).hexdigest()==h
    protocols()
    physical()
    papers()
