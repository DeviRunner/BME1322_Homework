"""Freeze, run and replay the fixed synthetic holdout. Only --live uses the API."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

from scan_agent import openai_intent as api

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
PROJECT = LAB.parent
PREV = LAB / 'proposal_eval'
OUT = PROJECT / 'results/semantic_sol'
BLIND = PREV / 'out/blind/semantic_A.csv'
BLIND_SHA = '92ed8daeffd827115ebc741925f55a37d7aedc3974595445a1456a6ef5dded9d'
LOCK = OUT / 'protocol.json'
RESPONSES = OUT / 'replies.jsonl'
PRED = OUT / 'decisions.json'
SEAL = OUT / 'sealed.json'
MODEL = 'gpt-6.2-sol'


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def fixed(p, obj):
    if p.exists():
        if read(p) != obj:
            raise ValueError('Frozen file mismatch: ' + p.name)
        return
    with p.open('x', encoding='utf8') as f:
        json.dump(obj, f, indent=1, ensure_ascii=False, allow_nan=False)
        f.write('\n')


def lines(p):
    if p.exists():
        return [json.loads(s) for s in p.read_text(encoding='utf8').splitlines()]
    return []


def append(p, row):
    with p.open('a', encoding='utf8') as f:
        f.write(json.dumps(row, ensure_ascii=False, allow_nan=False)+'\n')


def node(rows, mode):
    res = subprocess.run(['node', str(HERE / 'decide.cjs'), mode], check=True,
                         input=json.dumps(rows), encoding='utf8', stdout=subprocess.PIPE)
    return json.loads(res.stdout)


def prepare():
    assert sha(BLIND) == BLIND_SHA and MODEL == api.MODEL
    with BLIND.open(encoding='utf-8-sig', newline='') as f:
        raw = list(csv.DictReader(f))
    assert len(raw) == len({r['id'] for r in raw}) == 40
    assert all(not r['action'] and not r['comment'] for r in raw)
    rows = node([{'id': r['id'], 'request': r['request']} for r in raw], 'preflight')
    assert all(r['query'] and len(r['query']) <= 240 and not api.KEY_LIKE.search(r['query']) for r in rows)
    ref = PREV / 'data/semantic_lock.json'
    seal = read(PREV / 'out/semantic_seal.json')
    assert sha(ref) == seal['lock'] and sha(PREV / 'out/semantic_predictions.csv') == seal['hash']
    assert all(sha(PROJECT / f) == h for f, h in read(ref)['files'].items())
    files = [HERE / 'run.py', HERE / 'decide.cjs', BLIND, ref, PREV / 'semantic_stats.py',
             PREV / 'out/semantic_seal.json', LAB / 'scan_agent/openai_intent.py',
             LAB / 'scan_agent/web/ui.js', LAB / 'scan_agent/web/recommend.js',
             LAB / 'scan_agent/web/semantic.js', LAB / 'scan_agent/masks.json', LAB / 'scan_agent/indirect.py']
    OUT.mkdir(parents=True, exist_ok=True)
    protocol = dict(start=read(LOCK)['start'] if LOCK.exists() else utc(),
        files={p.relative_to(PROJECT).as_posix(): sha(p) for p in files},
        model=MODEL, n=40, design='Paired retrospective reuse of the original synthetic holdout, one call per text.',
        primary='agent = automatic GUI preflight, then Sol + ScanIntent when admitted, then native template geometry.',
        mapping='Use the previous language.cjs geo regex unchanged. Other stops are clarify. Coronal/invalid is out-of-set.',
        sol='Separate diagnostic on all 40. Map unsupported/measurement to manual, clarify to clarify, and plans by plane. '
            'For blocked items this reply is never used by the GUI and is for model-only analysis.',
        sensitivity='For a separate column only, treat the new explicit brain-only scope refusal as manual.',
        sampling='Accept the first completed reply. No retries for wrong, ambiguous or invalid model answers. '
                 'Transport failure may be resumed. Do not score missing transport results.',
        evaluation='Old 4-label macro F1, 10000 paired stratified bootstrap resamples, seed 13419. '
                   'Agent vs previous GUI, LR, keyword, hybrid, new local and model-only. '
                   'Two-sided paired label-swap permutation and Holm across six tests.',
        hashes=[dict(id=r['id'], preflight=not r['gate'],
                     payload=hashlib.sha256(json.dumps(api.payload(r['query'], MODEL), ensure_ascii=False).encode()).hexdigest())
                for r in rows])
    fixed(LOCK, protocol)
    return rows


def cached(rows):
    data = lines(RESPONSES)
    by_id = {r['id']: r['answer'] for r in data}
    assert len(by_id) == len(data) and set(by_id) <= {r['id'] for r in rows}
    assert all(r['lock'] == sha(LOCK) for r in data)
    return by_id


def collect(rows):
    done = cached(rows)
    service = api.SemanticService()
    failures = OUT / 'transport.jsonl'
    for row in sorted(rows, key=lambda r: r['gate'] is not None):
        ref = row['id']
        if ref in done:
            continue
        for attempt in range(3):
            try:
                answer = service.action('/api/ai/interpret', {'model': MODEL, 'question': row['query']})
                break
            except ValueError as exc:
                message = str(exc)
                if message == api.INVALID:
                    answer = {'invalid': True, 'model': MODEL}
                    break
                if any(s in message for s in ('请求超时','无法验证 OpenAI','无法连接 OpenAI','服务暂不可用','请求过于频繁')):
                    append(failures, dict(id=ref, utc=utc(), error=message))
                    print('Transient failure, no score yet:', ref, message, flush=True)
                    if attempt < 2:
                        time.sleep(3+6*attempt)
                        continue
                raise SystemExit(message) from None
        append(RESPONSES, dict(id=ref, utc=utc(), lock=sha(LOCK), answer=answer))
        done[ref] = answer
        print(f'{len(done)}/40', 'GUI + model' if not row['gate'] else 'model-only diagnostic',
              answer.get('servedModel', 'invalid'), flush=True)


def replay(rows):
    done = cached(rows)
    if len(done) != len(rows):
        raise RuntimeError('Need first replies for all 40 prompts before scoring')
    decisions = node([dict(id=r['id'], request=r['request'], answer=done[r['id']]) for r in rows], 'decide')
    assert len(decisions) == 40
    fixed(PRED, decisions)
    fixed(SEAL, {p.name: sha(p) for p in (PRED, RESPONSES, LOCK)})
    print('Sealed', len(decisions), 'decisions. Agent actions:', Counter(r['agent']['action'] for r in decisions))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--live', action='store_true', help='Use API credits for uncached synthetic prompts only')
    mode.add_argument('--replay', action='store_true', help='Replay the locally cached model outputs')
    args = parser.parse_args()
    blind = prepare()
    print('Frozen synthetic questions:', len(blind), 'admitted by GUI:', sum(not r['gate'] for r in blind),
          'cached:', len(cached(blind)), flush=True)
    if args.live:
        collect(blind)
    if args.live or args.replay:
        replay(blind)
