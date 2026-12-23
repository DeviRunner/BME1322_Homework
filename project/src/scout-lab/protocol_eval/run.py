"""Run and seal three protocol planners. Nothing calls the API unless --live."""
import argparse, csv, hashlib, json
from .capture import (HERE,PROJECT,LAB,OUT,BASE,LOCK,TASKS,tasks,seal,now,cache,read,fixed,sha,collect,node)
from scan_agent import protocols as kb
from scan_agent import openai_intent as api
PAPER=LAB/'paper_eval/work'
HIST=PROJECT/'results/semantic_sol'
OLD=PROJECT/'results/report_v4/questions.csv'
LOG=OUT/'choices.jsonl'
POLICY=OUT/'methods.lock.json'
PRED=OUT/'plans.json'
ARMS=('V1','V2','V3')

def inputs():
    q=seal()
    src=cache(BASE)
    assert set(src)=={r['id'] for r in q if 'query' in r} and all(v['lock']==sha(LOCK) for v in src.values())
    def item(id,question,db):
        return {'id':id,'question':question,'answer':db.get(id,{}).get('answer')}
    a=[item(r['id'],r['question'],src) for r in tasks()]
    # Only the historic IDs and inputs, never the gold or past decision columns.
    prev=cache(HIST/'replies.jsonl')
    with OLD.open(encoding='utf-8-sig',newline='') as f:
        a.extend(item(r['id'],r['request'],prev) for r in csv.DictReader(f))
    papers=cache(PAPER/'replies.jsonl')
    a.extend(item(r['id'],r['request'],papers) for r in read(PAPER/'blind.json'))
    assert len(a)==len({r['id'] for r in a})==112
    assert all(not r['answer'] or r['answer']['model']==api.MODEL for r in a)
    return a

def prepare():
    a=inputs()
    contexts=node('controller.cjs',a)
    assert [r['id'] for r in contexts]==[r['id'] for r in a]
    files=[LOCK,BASE,HERE/'run.py',HERE/'controller.cjs',LAB/'scan_agent/web/protocol-plan.js',
           LAB/'scan_agent/protocols.py',LAB/'scan_agent/protocols.json',PAPER/'blind.json',PAPER/'replies.jsonl',
           HIST/'replies.jsonl',OLD,PROJECT/'atlas-agent/planner.js',LAB/'scan_agent/web/indirect.js',
           PROJECT/'atlas-agent/planning-intent.js',LAB/'proposal_eval/language.cjs']
    queue=[]
    for r in contexts:
        d=r['context']
        if d is None:continue
        assert d['model']==api.MODEL
        first,rows,via=kb.prepare(d)
        if first is not None:continue
        payload=kb.selection_payload(d,rows)
        assert payload['store'] is False
        queue.append({'id':r['id'],'context':d,'candidates':rows,
                      'digest':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()})
    fixed(POLICY,dict(utc=read(POLICY)['utc'] if POLICY.exists() else now(),
          files={p.relative_to(PROJECT).as_posix():sha(p) for p in files},model=api.MODEL,
          rule='V1 unchanged. V2 deterministic. V3 BM25/target shortlist up to 4, Sol if eligible choices >1 and not locked. Same GUI guard and geometry.',
          metrics='48 executable instructions, strict target + side + correct acceptable basis (check mapped plane) + user thickness. 12 stops separately. 24 bilingual groups are the resampling units. Paired cluster sign permutation, two-sided tests, Holm across three, bootstrap CIs.',
          controls='40 old labels as in sol_eval, 12 paper inputs including blocks. Reference direction set by published figure, not added to retrieval. Same frozen pose matrices / scouts in each comparison; retry only missing transport responses.',
          physical='Replay new CH-EN predictions on 18 previously studied participants x 3 poses; within person means, T2 grid angle, centroid distance, segmentation coverage, secondary PCA angle. This is a retrospective mechanistic check, not a new holdout.',
          choose=[{k:q[k] for k in ('id','digest')} for q in queue]))
    return a,contexts,queue

def render(a,contexts,queue):
    db=cache(LOG)
    assert set(db)=={q['id'] for q in queue} and all(x['lock']==sha(POLICY) for x in db.values())
    rows=[]
    for base,r in zip(a,contexts):
        d=r['context']
        variants={k:None for k in ARMS}
        if d:
            variants['V2']=kb.resolve({**d,'mode':'fixed'})
            def selector(data,cards):
                return db[r['id']]['answer']
            ans=db.get(r['id'],{}).get('answer',{})
            variants['V3']={'invalid':True} if ans.get('invalid') else kb.resolve(d,selector)
        rows.append({**base,'savePlan':base['id'].endswith(('-EN','-ZH')),'variants':variants})
    plans=node('controller.cjs',rows)
    assert len(plans)==112
    fixed(PRED,plans)
    fixed(OUT/'seal.json',{p.name:sha(p) for p in (LOCK,BASE,POLICY,LOG,PRED)})
    print('Sealed 112 x 3 attempts.')

if __name__=='__main__':
    pr=argparse.ArgumentParser()
    mode=pr.add_mutually_exclusive_group()
    mode.add_argument('--live',action='store_true')
    mode.add_argument('--replay',action='store_true')
    args=pr.parse_args()
    a,contexts,q=prepare()
    print('Frozen, admitted to selector:',len(q),'cached:',len(cache(LOG)),flush=True)
    if args.live:
        assert len(q)<=112 and api.HOST=='api.openai.com' and api.MODEL=='gpt-6.2-sol'
        collect(q,LOG,POLICY,lambda row:kb.choose_with_model(row['context'],row['candidates']))
    if args.live or args.replay:render(a,contexts,q)
