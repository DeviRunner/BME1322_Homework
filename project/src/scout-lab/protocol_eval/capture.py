"""Collect the shared, unmodified first stage once. No scoring keys go to the service."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, csv, hashlib, json, os, subprocess, time

HERE = Path(__file__).resolve().parent
LAB, PROJECT = HERE.parent, HERE.parents[1]
OUT = PROJECT / 'results' / 'protocol_guides'
LOCK = OUT / 'inputs.lock.json'
BASE = OUT / 'sol.jsonl'
TASKS = HERE / 'tasks.tsv'

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def read(p):
    return json.loads(p.read_text('utf-8-sig'))

def fixed(p, obj):
    if p.exists():
        if read(p)!=obj: raise RuntimeError('Frozen input differs: '+p.name)
        return
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(obj,f,indent=1,ensure_ascii=False,allow_nan=False)
        f.write('\n')

def append(p, obj):
    with p.open('a',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(obj,ensure_ascii=False,allow_nan=False)+'\n')
        f.flush()
        os.fsync(f.fileno())

def cache(p):
    rows=[json.loads(s) for s in p.read_text('utf-8-sig').splitlines()] if p.exists() else []
    assert len(rows)==len({r['id'] for r in rows})
    return {r['id']:r for r in rows}

def node(f, rows):
    return json.loads(subprocess.run(['node',str(HERE/f)],input=json.dumps(rows,ensure_ascii=False),
                 encoding='utf8',stdout=subprocess.PIPE,check=True).stdout)

def tasks():
    with TASKS.open(encoding='utf-8-sig',newline='') as f:
        groups=list(csv.DictReader(f,delimiter='\t'))
    return [{'id':'T'+r['group']+'-'+l,'question':r[l]} for r in groups for l in ('zh','en')]

def seal():
    from scan_agent import openai_intent as api
    rows=tasks()
    assert len(rows)==len({r['id'] for r in rows})==60
    qs=node('intake.cjs',rows)
    assert len(qs)==len(rows) and [r['id']for r in qs]==[r['id'] for r in rows]
    files=[TASKS,HERE/'intake.cjs',HERE/'capture.py',LAB/'scan_agent/openai_intent.py',
           LAB/'scan_agent/web/recommend.js',LAB/'scan_agent/web/language.js',
           LAB/'scan_agent/masks.json',LAB/'scan_agent/indirect.py']
    counts=sum('query' in r for r in qs)
    fixed(LOCK,dict(utc=read(LOCK)['utc'] if LOCK.exists() else now(),files={p.relative_to(PROJECT).as_posix():sha(p) for p in files},
        admitted=counts,model=api.MODEL,primary='Target + side + acceptable basis + requested thickness on 48 executable requests. Pair language variants by task.',
        safety='12 separate requests requiring a stop. Count failures as failures. Do not drop malformed responses.',
        comparison='Shared GUI preflight and first Sol result, V1 original, V2 deterministic, V3 retrieve then constrained Sol. Paired resampling by task.',
        controls='Historical 40-action set + 6 papers x 2 languages. Use archived stage-1 answers; do not insert evaluation papers in the knowledge base.',
        data='Only synthetic or public research requests. First complete answer only. No automatic re-query of a wrong model response.',
        queue=qs))
    return qs

def collect(rows, ledger, lock, invoke):
    from scan_agent import openai_intent as api
    done=cache(ledger)
    assert all(r['lock']==sha(lock) for r in done.values())
    assert set(done)<=set(r['id'] for r in rows)
    for row in rows:
        k=row['id']
        if k in done: continue
        try:
            ans=invoke(row)
        except ValueError as exc:
            if str(exc)==api.INVALID:
                ans={'invalid':True,'model':api.MODEL}
            else:
                append(OUT/'connection.jsonl',dict(id=k,stage=ledger.stem,error=str(exc),utc=now()))
                raise SystemExit(str(exc)) from None
        rec=dict(id=k,utc=now(),lock=sha(lock),answer=ans)
        append(ledger,rec)
        done[k]=rec
        print(ledger.stem,len(done),'/',len(rows),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    queue=[r for r in seal() if 'query' in r]
    print('Frozen 60 inputs; admitted:',len(queue),'cached:',len(cache(BASE)),flush=True)
    if args.live:
        from scan_agent import openai_intent as api
        assert len(queue)<=60 and api.MODEL=='gpt-6.2-sol' and api.HOST=='api.openai.com'
        collect(queue,BASE,LOCK,lambda row:api.infer(row['query'],api.MODEL))
