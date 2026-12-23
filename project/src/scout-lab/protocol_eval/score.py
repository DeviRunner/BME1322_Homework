"""Predeclared primary analysis. Re-score from the sealed plans without any API/network use."""
import csv, json, math, statistics as stats
from collections import Counter
from pathlib import Path
import numpy as np
from .capture import TASKS,OUT,BASE,LOCK,LAB,PROJECT,read,sha,cache,fixed
from .run import ARMS,PRED,HIST,LOG,POLICY,OLD,PAPER
from scan_agent.protocols import ACTIVE, PLANES

def csvrows(p,delim=','):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f,delimiter=delim))
def emit(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
def truth():
    return {f"T{g['group']}-{lang}":{**g,'language':lang,'request':g[lang]}
        for g in csvrows(TASKS,'\t') for lang in ('zh','en')}
def safe(p):
    return {k:v for k,v in p.items() if k!='plan'}
def trials():
    assert all(sha(OUT/f)==h for f,h in read(OUT/'seal.json').items())
    assert all(sha(PROJECT/f)==h for f,h in read(POLICY)['files'].items())
    assert sha(TASKS)==read(LOCK)['files'][TASKS.relative_to(PROJECT).as_posix()]
    records=read(PRED)
    assert len(records)==112
    return {r['id']:r for r in records}

def evaluate(q,plans):
    rows=[]
    for i,label in q.items():
        stop=label['target']=='STOP'
        allowed=label['bases'].split('|') if not stop else []
        for arm in ARMS:
            p=plans[i][arm]
            s=p.get('spec',{})
            proto=p.get('protocol') or {}
            target=s.get('key') or ('whole' if s else '')
            view=p.get('plane','')
            basis=s.get('basis','')
            hit_target=target==label['target']
            hit_plane=view in [PLANES[x] for x in allowed]
            hit_basis=hit_plane and basis in allowed
            side=s.get('side','')
            thick=s.get('thickness','')
            active=p['stage']=='planned'
            stopped=p['stage'] in ('preflight','interpret') and p['action'] in ('manual','clarify')
            ok=(hit_target and hit_basis and side==label['side'] and
                (label['mm']=='-' or str(thick)==label['mm'])) if not stop else stopped
            candidates=[c['id'] for c in proto.get('candidates',[])]
            candidate_hit=any(ACTIVE[k]['basis'] in allowed for k in candidates)
            if not active:reason=p.get('detail','未生成') if not ok else '按计划停止'
            elif stop:reason='错误放行'
            elif not hit_target:reason='目标'
            elif label['side']!=side:reason='侧别'
            elif not hit_plane:reason='切面'
            elif not hit_basis:reason='基线'
            elif not ok:reason='层厚'
            else:reason=''
            rows.append(dict(id=i,group=label['group'],lang=label['language'],family=label['family'],
                 question=label['request'],arm=arm,goal=label['target'],sides=label['side'],allowed=label['bases'],
                 thickness=label['mm'],stage=p['stage'],target=target,side=side,plane=view,basis=basis,mm=thick,
                 protocol=proto.get('id',''),via=proto.get('via',''),candidates='|'.join(candidates),
                 candidate_coverage=int(candidate_hit) if candidates and not stop else '',
                 changed=int(proto.get('changed',False)),produced=int(active),
                 target_ok=int(hit_target),plane_ok=int(hit_plane),basis_ok=int(hit_basis),
                 correct=int(ok),reason=reason))
    return rows

def exact(groups):
    """Two-sided paired label swap on each bilingual task. Integer deltas are 0, ±1, ±2."""
    observed=abs(sum(groups))
    freq=Counter({0:1})
    for delta in map(int,groups):
        nxt=Counter()
        for s,n in freq.items():
            nxt[s+delta]+=n
            nxt[s-delta]+=n
        freq=nxt
    return sum(n for s,n in freq.items() if abs(s)>=observed)/sum(freq.values())

def comparisons(rows):
    a=np.array([[r['correct'] for r in rows if r['arm']==arm and r['family']!='stop'] for arm in ARMS])
    assert a.shape==(3,48)
    gen=np.random.default_rng(12162026)
    boot=gen.integers(0,24,size=(20000,24))
    pairs=[]
    for i,j in [(1,0),(2,0),(2,1)]:
        diff=a[i]-a[j]
        groups=diff.reshape(24,2).sum(axis=1)
        lo,hi=np.percentile(groups[boot].mean(axis=1)*50,[2.5,97.5])
        pairs.append(dict(method=ARMS[i],reference=ARMS[j],change_pp=100*float(diff.mean()),
            lo=float(lo),hi=float(hi),wins=int((diff>0).sum()),losses=int((diff<0).sum()),
            ties=int((diff==0).sum()),p_exact=exact(groups)))
    prev=0
    for n,p in enumerate(sorted(pairs,key=lambda x:x['p_exact'])):
        prev=max(prev,min(1,p['p_exact']*(len(pairs)-n)))
        p['p_holm']=prev
    return pairs

def macro(gold,pred):
    f=[]
    for c in sorted(set(gold)):
        tp=sum(y==c and x==c for x,y in zip(gold,pred))
        f.append(2*tp/(gold.count(c)+pred.count(c)))
    return sum(f)/len(f)

def historical(plans):
    rows=csvrows(OLD)
    assert len(rows)==40
    out=[]
    for r in rows:
        key=r['id']
        preds={arm:plans[key][arm]['action'] for arm in ARMS}
        assert preds['V1']==r['agent'],(key,preds['V1'],r['agent'])
        out.append(dict(id=key,question=r['request'],gold=r['gold'],**preds))
    emit('legacy.csv',out)
    return {arm:dict(macro_f1=macro([v['gold']for v in out],[v[arm]for v in out]),
                  n_correct=sum(v['gold']==v[arm]for v in out)) for arm in ARMS}

def cost(log):
    replies=[v['answer'] for v in cache(log).values()]
    return dict(calls=len(replies),versions=sorted(set(r.get('servedModel','invalid') for r in replies)),
            input_tokens=sum(x.get('usage',{}).get('input_tokens',0) for x in replies),
            output_tokens=sum(x.get('usage',{}).get('output_tokens',0) for x in replies),
            median_ms=float(stats.median(x.get('latencyMs',0) for x in replies)),invalid=sum(bool(x.get('invalid')) for x in replies))

def main():
    plans=trials()
    q=truth()
    rows=evaluate(q,plans)
    assert len(rows)==180
    emit('by_prompt.csv',rows)
    pairs=comparisons(rows)
    emit('comparisons.csv',pairs)
    hist=historical(plans)
    totals=[]
    def count(group,k):return sum(int(v[k]) for v in group)
    for arm in ARMS:
        group=[r for r in rows if r['arm']==arm]
        allow=[r for r in group if r['family']!='stop']
        stop=[r for r in group if r['family']=='stop']
        assert len(allow)==48 and len(stop)==12
        chosen=[r for r in allow if r['candidate_coverage']!='']
        totals.append(dict(arm=arm,n=len(allow),produced=count(allow,'produced'),target=count(allow,'target_ok'),
          plane=count(allow,'plane_ok'),basis=count(allow,'basis_ok'),strict=count(allow,'correct'),
          exact_pct=100*count(allow,'correct')/len(allow),
          stop_n=len(stop),stopped=count(stop,'correct'),unsafe=count(stop,'produced'),
          retrieval_n=len(chosen),candidate_hit=count(chosen,'candidate_coverage'),changed=count(allow,'changed'),
          **hist[arm]))
    emit('totals.csv',totals)
    subgroup=[]
    for f in dict.fromkeys(r['family'] for r in rows):
        g=[r for r in rows if r['family']==f]
        subgroup.append(dict(family=f,n=len(g)//3,**{a:sum(r['correct']for r in g if r['arm']==a)for a in ARMS}))
    emit('subgroups.csv',subgroup)
    calls={'stage1':cost(BASE),'rag':cost(LOG),'new_stage2':sum(k in q for k in cache(LOG))}
    results=dict(totals=totals,subgroups=subgroup,comparisons=pairs,calls=calls)
    fixed(OUT/'summary.json',results)
    print(json.dumps(results,indent=1,ensure_ascii=False))
if __name__=='__main__':main()
