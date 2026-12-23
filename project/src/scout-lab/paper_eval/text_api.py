"""One normal Sol request per admitted public research sentence. No images or references.
No retries or automatic substitutions. The reply ledger is append-only.
"""
from . import WORK,OUT,read,digest,now,sha
import json,sys,os,pathlib

QUEUE=WORK/'queue.json'
REPLIES=WORK/'replies.jsonl'
def cache():
    if not REPLIES.exists():return {}
    a=[json.loads(s)for s in REPLIES.read_text(encoding='utf8').splitlines()]
    assert len(a)==len({r['id']for r in a})
    return {r['id']:r for r in a}
def main():
    if sys.argv[1:]!=['--live']:raise SystemExit('Live semantic requests require --live.')
    from scan_agent import openai_intent as api
    p=read(OUT/'protocol.json')
    assert p['model']==api.MODEL=='gpt-6.2-sol' and sha(QUEUE)==p["fixed"]["scout-lab/paper_eval/work/queue.json"]
    entries=read(QUEUE)
    assert len(entries)==12 and len(set(e['id'] for e in entries))==12
    ledger=cache()
    for e in entries:
        tag=e['id']
        if not e.get('query') or tag in ledger:continue
        q=e['query']
        assert digest(q)==p['queries'][tag] and len(q)<=240
        payload=api.payload(q)
        assert payload['store']==False and api.HOST=='api.openai.com'
        try:answer=api.infer(q,api.MODEL)
        except ValueError as exc:raise SystemExit('Stopped on '+tag+': '+str(exc))from None
        rec=dict(id=tag,sha256=digest(q),utc=now(),answer=answer)
        with REPLIES.open('a',encoding='utf8',newline='\n')as h:
            h.write(json.dumps(rec,ensure_ascii=False)+'\n')
            h.flush();os.fsync(h.fileno())
        print(tag,'saved',answer.get('model'),flush=True)
if __name__=='__main__':main()
