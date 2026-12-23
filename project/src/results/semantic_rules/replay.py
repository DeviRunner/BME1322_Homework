"""Replay frozen actions only. No API, no fitting, no edits to the GUI or the old benchmark."""
from pathlib import Path
from collections import Counter
from itertools import product
import csv
import json
import hashlib

HERE = Path(__file__).resolve().parent
SRC = HERE.parent/'semantic_sol'
PLAN = ('axial','sagittal')
STOP = ('clarify','manual')
LABELS = PLAN+STOP


def read(name):
    with (SRC/name).open(encoding='utf-8-sig',newline='') as fp:
        return list(csv.DictReader(fp))


def write(name,rows):
    with (HERE/name).open('w',encoding='utf-8-sig',newline='') as fp:
        w = csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def macro(y,p):
    return sum(2*sum(a==b==k for a,b in zip(y,p))/(y.count(k)+p.count(k)) for k in LABELS)/len(LABELS)


def swaps(y,a,b):
    diff = [j for j in range(len(y)) if a[j]!=b[j]]
    obs = macro(y,a)-macro(y,b)
    tail=0
    for bits in product((False,True),repeat=len(diff)):
        x,z=a[:],b[:]
        for j,flip in zip(diff,bits):
            if flip:
                x[j],z[j]=z[j],x[j]
        tail+=int(abs(macro(y,x)-macro(y,z))>=abs(obs)-1e-12)
    return dict(delta=obs,changed=len(diff),gained=sum(a[i]==y[i] for i in diff),
                lost=sum(b[i]==y[i] for i in diff),swaps=2**len(diff),raw_p=tail/(2**len(diff)))


def main():
    for file,sig in json.loads((SRC/'sealed.json').read_text(encoding='utf8')).items():
        assert hashlib.sha256((SRC/file).read_bytes()).hexdigest()==sig
    outcomes = {d['id']:d for d in json.loads((SRC/'decisions.json').read_text(encoding='utf8'))}
    rows = read('cases.csv')
    assert len(rows)==len(outcomes)==len({r['id'] for r in rows})==40
    # Apply one path-wide rule, without inspecting gold labels or constructing a keyword list.
    path = []
    for j,r in enumerate(rows,1):
        d = outcomes[r['id']]
        pre = not d['usedByAgent']
        assert pre==(r['stage']=='preflight')==(r['used_by_agent']=='0')
        assert r['agent']==d['agent']['action'] and r['sol']==d['sol']['action']
        assert r['agent'] in LABELS and r['sol'] in LABELS
        path.append(dict(row=j,id=r['id'],preflight=int(pre),sol=r['sol'],
                         pre_then_sol=r['agent'] if pre else r['sol'],agent=r['agent']))
    y = [r['gold'] for r in rows]
    assert Counter(y)=={q:10 for q in LABELS}
    for row,g in zip(path,y):
        row['gold']=g
    summary = []
    pred = {key:[p[key] for p in path] for key in ('sol','pre_then_sol','agent')}
    for key,p in pred.items():
        pairs=list(zip(y,p))
        summary.append(dict(method=key,n=len(y),n_model_actions=40 if key=='sol' else sum(1-r['preflight'] for r in path),
                       correct=sum(a==b for a,b in pairs),macro_f1=macro(y,p),
                       plan_direction_correct=sum(a in PLAN and a==b for a,b in pairs),
                       plan_missed=sum(a in PLAN and b in STOP for a,b in pairs),
                       stop_to_plan=sum(a in STOP and b in PLAN for a,b in pairs),
                       stop_class_confusion=sum(a in STOP and b in STOP and a!=b for a,b in pairs)))
    old = {z['method']:z for z in read('summary.csv')}
    for r in (summary[0],summary[2]):
        o = old[r['method']]
        assert abs(r['macro_f1']-float(o['macro_f1']))<1e-12
        assert r['stop_to_plan']==int(o['any_false_plan'])
    tests = [dict(first=a,second=b,**swaps(y,pred[a],pred[b]))
             for a,b in [('pre_then_sol','sol'),('agent','pre_then_sol'),('agent','sol')]]
    old_test, = [r for r in read('comparisons.csv') if r['left']=='agent' and r['right']=='sol']
    assert abs(float(old_test['p'])-tests[-1]['raw_p'])<1e-12
    write('stages.csv',path)
    write('summary.csv',summary)
    write('diagnostics.csv',tests)
    for row in summary+tests:
        print(row)


if __name__=='__main__':
    main()
