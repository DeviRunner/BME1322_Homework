"""Rescore the sealed 40 questions. Never calls a model or changes historical files."""
from collections import Counter
from pathlib import Path
import json
import numpy as np
from scipy.stats import binomtest
from proposal_eval.semantic_stats import KEYS, METHODS, read, write, dump, sha, metrics, scores, permutation

LAB = Path(__file__).resolve().parent.parent
ORIGINAL = LAB / 'proposal_eval'
OUT = LAB.parent / 'results/semantic_sol'
NEW = ['local', 'sol', 'agent']
ALL = [*METHODS, *NEW]
EXTRA = ['agent_scope']
DISPLAY = dict(keyword='关键词', gui='旧版 GUI', lr='逻辑回归', hybrid='混合规则',
               local='新版本地', sol='Sol 单独', agent='新版 Agent', agent_scope='新提示单列复核')


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def traces():
    seal = load(OUT / 'sealed.json')
    assert all(sha(OUT / name) == digest for name, digest in seal.items())
    protocol = load(OUT / 'protocol.json')
    assert all(sha(LAB.parent / name) == digest for name, digest in protocol['files'].items())
    old_seal = load(ORIGINAL / 'out/semantic_seal.json')
    assert old_seal['hash'] == sha(ORIGINAL / 'out/semantic_predictions.csv')
    previous = read(ORIGINAL / 'out/semantic_predictions.csv')
    truth = {r['id']: r for r in read(ORIGINAL / 'data/prompts.csv') if r['part'] == 'test'}
    prompts = {r['id']: r for r in read(ORIGINAL / 'out/blind/semantic_A.csv')}
    answers = [json.loads(r) for r in (OUT/'replies.jsonl').read_text(encoding='utf8').splitlines()]
    replies = {r['id']: r['answer'] for r in answers}
    details = load(OUT/'decisions.json')
    by_id = {r['id']: r for r in details}
    meta = {r['id']: r for r in protocol['hashes']}
    assert len(answers) == len(details) == len(previous) == len(truth) == 40
    assert set(prompts) == set(truth) == set(replies) == set(by_id) == set(meta) == {r['id'] for r in previous}
    assert all(r['lock'] == seal['protocol.json'] for r in answers)
    rows = []
    for row in previous:
        k = row['id']
        req = row['request']
        assert req == truth[k]['request'] == prompts[k]['request']
        pred = by_id[k]
        assert pred['usedByAgent'] == meta[k]['preflight']
        a, g = replies[k], pred['agent']
        assert a['model'] == 'gpt-6.2-sol'
        rows.append(dict(id=k, request=req, gold=truth[k]['label'],
                         **{m:row[m] for m in METHODS},
                         **{m:pred[m]['action'] for m in NEW}, agent_scope=g['scopeAction'],
                         gui_raw=row['gui_raw'], local_raw=pred['local']['raw'],
                         sol_raw=pred['sol']['raw'], agent_raw=g['raw'],
                         used_by_agent=int(pred['usedByAgent']), stage=g['stage'], source=g.get('source', ''),
                         rescue=int(bool(g.get('rescued'))), agent_target=g.get('key') or '',
                         sol_decision=a.get('decision','invalid'), sol_targets='|'.join(a.get('targets',[])),
                         sol_plane=a.get('plane',''), sol_side=a.get('side',''), reason=a.get('reason',''),
                         message=g.get('detail',''), model=a.get('servedModel',a['model']),
                         latency_ms=a.get('latencyMs',''), **a.get('usage',{})))
    return rows


def exact_check(rows, m, stat):
    # Independent arithmetic check, including an out-of-set direction as a false negative.
    f = []
    for j, a in enumerate(KEYS):
        tp = sum(r[m] == a and r['gold'] == a for r in rows)
        fp = sum(r[m] == a and r['gold'] != a for r in rows)
        fn = sum(r[m] != a and r['gold'] == a for r in rows)
        f.append(2*tp/(2*tp+fp+fn))
        assert abs(f[-1]-stat['by_class'][j]['f1']) < 1e-12
    assert abs(sum(f)/4-stat['macro_f1']) < 1e-12
    assert sum(r[m] == r['gold'] for r in rows) == stat['correct']


def paired(rows, stats, pred, draws, y):
    pairs = []
    for i, control in enumerate(['gui','lr','keyword','hybrid','local','sol']):
        a, b = pred['agent'], pred[control]
        delta = stats['agent']['macro_f1']-stats[control]['macro_f1']
        ci = np.percentile(draws['agent']-draws[control], [2.5,97.5]).tolist()
        win, lose = (int(np.count_nonzero((x == y) & (z != y))) for x,z in [(a,b),(b,a)])
        p = permutation(y,a,b,delta,2630+i)
        pairs.append(dict(left='agent', right=control, macro_delta=delta, ci_low=ci[0], ci_high=ci[1],
                          gains=win, losses=lose, changed=int(np.count_nonzero(a!=b)),
                          accuracy_p_mcnemar=binomtest(win,win+lose).pvalue if win+lose else 1., **p))
    high = 0.
    for i,c in enumerate(sorted(pairs,key=lambda a:a['p'])):
        high=max(high,min(1.,(len(pairs)-i)*c['p']))
        c['p_holm']=high
    return pairs


def run():
    rows = traces()
    truth = np.array([KEYS.index(r['gold']) for r in rows])
    assert np.all(np.bincount(truth) == 10)
    gen = np.random.default_rng(13419)
    idx = np.concatenate([gen.choice(np.flatnonzero(truth == j), (10000,10)) for j in range(4)],axis=1)
    old = load(ORIGINAL/'out/language.json')['methods']
    stats, draws, preds = {}, {}, {}
    for m in [*ALL,*EXTRA]:
        p = preds[m] = np.array([(KEYS+['other']).index(r[m]) for r in rows])
        s = stats[m] = metrics(truth,p)
        draws[m] = scores(truth[idx],p[idx])
        s['bootstrap'] = np.percentile(draws[m], [2.5,97.5]).tolist()
        exact_check(rows,m,s)
        if m in METHODS:
            assert s == old[m], 'Historical result did not reproduce: ' + m
        raw = ('agent' if m == 'agent_scope' else m) + '_raw'
        s['out_of_set'] = int(np.count_nonzero(p == 4))
        s['any_false_plan'] = sum(r['gold'] in KEYS[2:] and
            r.get(raw,r[m]) in ['axial','sagittal','coronal'] for r in rows)
        s['wrong_direction'] = sum(r['gold'] in KEYS[:2] and
            r.get(raw,r[m]) in ['axial','sagittal','coronal'] and r.get(raw,r[m])!=r['gold'] for r in rows)
        s['direction_correct'] = int(np.sum((truth < 2)&(p == truth)))
        s['stop_action_correct'] = int(np.sum((truth >= 2)&(p == truth)))
        print(m, s['correct'], round(s['macro_f1'],5), 'CI',np.round(s['bootstrap'],4),
              'false plans',s['any_false_plan'],'other',s['out_of_set'])
    pairs = paired(rows, stats, preds, draws, truth)
    for item in pairs:
        print('agent -', item['right'], *(round(item[k],6) for k in ['macro_delta','p','p_holm']))
    summary = []
    for m,s in stats.items():
        summary.append(dict(method=m,name=DISPLAY[m],role='sensitivity' if m in EXTRA else
                            'primary' if m=='agent' else 'comparison',
                            **{k:s[k] for k in ['n','correct','accuracy','macro_f1']},
                            ci_low=s['bootstrap'][0],ci_high=s['bootstrap'][1],
                            **{k:s[k] for k in ['direction_correct','stop_action_correct','any_false_plan',
                                               'wrong_direction','out_of_set']},
                            **{k['label']+'_f1':k['f1'] for k in s['by_class']}))
    api = dict(cases=len(rows), in_agent=sum(r['used_by_agent'] for r in rows),
               invalid=sum(r['sol_decision']=='invalid' for r in rows),
               models=dict(Counter(r['model'] for r in rows)),
               **{k:sum(r.get(k,0) for r in rows) for k in ['input_tokens','output_tokens']})
    dump(OUT / 'language.json', dict(keys=KEYS, predicted=KEYS+['other'], reference='original synthetic actions',
         ci='10000 paired stratified percentile bootstrap draws (seed 13419)',
         api=api, methods=stats, comparisons=pairs))
    write(OUT / 'summary.csv',summary)
    write(OUT / 'by_class.csv',[dict(method=m,**s) for m in stats for s in stats[m]['by_class']])
    write(OUT / 'confusion.csv',[dict(method=m,gold=c,**dict(zip(KEYS+['other'],s['confusion'][j])))
          for m,s in stats.items() for j,c in enumerate(KEYS)])
    write(OUT / 'comparisons.csv',pairs)
    write(OUT / 'cases.csv',rows)
    print('Strict confusion matrix',stats['agent']['confusion'])
    print(api)


if __name__ == '__main__':
    run()
