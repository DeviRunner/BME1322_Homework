"""Recompute counts, exact tests and geometry summaries from local files with Python 3 only."""
from pathlib import Path
from itertools import product
from statistics import mean, median
import hashlib, json, math, csv
from collections import Counter

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/protocol_guides'
def js(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def table(name):
    with (OUT/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def compare(a,b):
    assert math.isclose(float(a),float(b),rel_tol=1e-8,abs_tol=1e-9),(a,b)
def main():
    for lock in ['seal.json','visits.lock.json']:
        for f,h in js(OUT/lock).items(): assert digest(OUT/f)==h
    for f,n in [('plans','plans'),('scans','paper_scans')]:
        assert digest(OUT/(n+'.json'))==js(OUT/'paper_scans.lock.json')[f]
    kb=js(ROOT/'scout-lab/scan_agent/protocols.json')
    assert len(kb['protocols'])==18 and sum(r['basis']!='none' for r in kb['protocols'])==10
    assert digest(ROOT/'scout-lab/scan_agent/protocols.json')==js(OUT/'methods.lock.json')['files']['scout-lab/scan_agent/protocols.json']
    with Path(__file__).with_name('tasks.tsv').open(encoding='utf-8-sig',newline='') as f:
        items=list(csv.DictReader(f,delimiter='\t'))
    assert digest(Path(__file__).with_name('tasks.tsv'))==js(OUT/'inputs.lock.json')['files']['scout-lab/protocol_eval/tasks.tsv']
    plans={p['id']:p for p in js(OUT/'plans.json')}
    assert len(plans)==112
    plane_for={'acpc':'axial','callosal':'axial','stem':'coronal','midline':'sagittal','perpendicular':'coronal','parallel':'axial'}
    score={}
    by={(r['id'],r['arm']):r for r in table('by_prompt.csv')}
    assert len(by)==180
    legacy=table('legacy.csv')
    phys=table('physical_poses.csv')
    visits=js(OUT/'visits.json')
    assert len(visits)==len(phys)==162
    assert len(js(OUT/'paper_scans.json'))==72
    assert len(table('paper_windows.csv'))==243
    for row in table('totals.csv'):
        arm=row['arm'];scores=[];stops=0
        for task in items:
            c=0
            for lang in ('zh','en'):
                key='T'+task['group']+'-'+lang
                p=plans[key][arm]
                if task['target']=='STOP':
                    ok=p['stage']in ('preflight','interpret') and p['action'] in ('manual','clarify')
                    stops+=ok
                else:
                    s=p.get('spec',{})
                    ok=(p['stage']=='planned' and (s['key'] or 'whole')==task['target'] and
                        s['side']==task['side'] and s['basis'] in task['bases'].split('|') and
                        p['plane']==plane_for[s['basis']] and task['mm'] in ['-',str(s['thickness'])])
                    c+=ok
                assert int(by[key,arm]['correct'])==int(ok)
            if task['target']!='STOP':scores.append(c)
        assert len(scores)==24 and sum(scores)==int(row['strict']) and stops==int(row['stopped'])==12
        score[arm]=scores
        for z in legacy:assert z[arm]==plans[z['id']][arm]['action']
        compare(mean([2*sum(v['gold']==v[arm]==k for v in legacy)/
            sum(int(v['gold']==k)+int(v[arm]==k) for v in legacy)for k in {x['gold']for x in legacy}]),row['macro_f1'])
        papers=[p for p in table('papers.csv')if p['arm']==arm]
        assert len(papers)==12 and sum(int(p['correct_plane'])for p in papers)==5
        assert sum(int(p['output'])for p in papers)==8 and sum(int(p['compared'])for p in papers)==81
        for r in table('physical_summary.csv'):
            if r['arm']!=arm:continue
            groups={p['person']for p in phys}
            assert len(groups)==18
            values=[mean(float(p[r['metric']]) for p in phys if p['person']==s and p['arm']==arm) for s in groups]
            compare(mean(values),r['mean'])
        print(arm,'correct',sum(scores),'/48, stopped',stops,'/12')
    results=[]
    for row in table('comparisons.csv'):
        a,b=row['method'],row['reference']
        d=[x-y for x,y in zip(score[a],score[b]) if x!=y]
        assert sum(d)==int(row['wins'])-int(row['losses'])
        compare(sum(d)*100/48,row['change_pp'])
        values=[sum(x*y for x,y in zip(d,s))for s in product((-1,1),repeat=len(d))]
        p=sum(abs(x)>=abs(sum(d)) for x in values)/len(values)
        compare(row['p_exact'],p)
        results.append((p,a,b,float(row['p_holm'])))
    best=0
    for i,(p,a,b,expected) in enumerate(sorted(results)):
        best=max(best,min(1,p*(3-i))); compare(best,expected)
        print(a,b,'Holm',best)
    index={(r['person'],r['trial'],r['arm']):r for r in visits}
    for r in visits:
        for a in ('V1','V2','V3'):
            ref=index[r['person'],r['trial'],a]
            assert r['motion']==ref['motion'] and r['plan']['atlasToScannerRAS']==ref['plan']['atlasToScannerRAS']
        if r['arm']=='V2': assert r['scan_hash']==index[r['person'],r['trial'],'V3']['scan_hash']
    for k in ('sol','choices'):
        data=[json.loads(s)for s in (OUT/(k+'.jsonl')).read_text('utf8').splitlines()]
        assert len(data)==len(set(y['id'] for y in data))=={'sol':46,'choices':41}[k]
    print('PASS: 112 prompts x 3 versions; paired physical replay; 54 identical V2/V3 scan hashes; no API or scans required.')
if __name__=='__main__':main()
