"""Standalone rescore of fixed four-action predictions, optionally with two human readers.
Usage: python semantic_stats.py [--a ... --b ... --consensus ... --out DIR]
"""
from pathlib import Path
from collections import Counter
import argparse,csv,json,hashlib,random
import numpy as np
from scipy.stats import binomtest

BASE=Path(__file__).parent
AUTO=BASE/'out' if (BASE/'out/semantic_predictions.csv').is_file() else BASE
DATA=BASE/'data' if (BASE/'data/prompts.csv').is_file() else BASE
KEYS=['axial','sagittal','clarify','manual']
LABELS=['轴位','矢状位','澄清','转人工']
METHODS=['keyword','gui','lr','hybrid']
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
def dump(p,r):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(r,indent=1,ensure_ascii=False,allow_nan=False),encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def metrics(y,pred):
    n=len(y)
    cm=np.bincount(y*5+pred,minlength=20).reshape(4,5)
    tp=np.diag(cm);nreal=cm.sum(1);npos=cm.sum(0)[:4]
    precision=tp/np.maximum(npos,1);recall=tp/np.maximum(nreal,1)
    f1=2*tp/np.maximum(npos+nreal,1)
    by=[dict(label=k,n=int(nreal[i]),n_called=int(npos[i]),precision=float(precision[i]),
              recall=float(recall[i]),f1=float(f1[i])) for i,k in enumerate(KEYS)]
    return dict(n=n,correct=int(tp.sum()),accuracy=float(tp.sum()/n),macro_f1=float(f1.mean()),
                incorrect_plans=int(cm[2:,:2].sum()),should_stop=int(cm[2:].sum()),
                wrong_view=int(cm[0,1]+cm[1,0]),intended_views=int(cm[:2].sum()),
                missed_plans=int(cm[:2,2:].sum()),confusion=cm.tolist(),by_class=by)
def scores(y,p):
    return sum(2*((y==j)&(p==j)).sum(1)/np.maximum((y==j).sum(1)+(p==j).sum(1),1) for j in range(4))/4
def permutation(y,a,b,diff,seed):
    idx=np.flatnonzero(a!=b)
    exact=len(idx)<=18
    N=2**len(idx) if exact else 100000
    gen=np.random.default_rng(seed);count=0
    for i in range(0,N,4000):
        j=min(i+4000,N);m=j-i
        switch=((np.arange(i,j)[:,None]>>np.arange(len(idx))[None,:])&1)>0 if exact else gen.random((m,len(idx)))<.5
        x=np.tile(a,(m,1));z=np.tile(b,(m,1))
        x[:,idx]=np.where(switch,b[idx],a[idx]);z[:,idx]=np.where(switch,a[idx],b[idx])
        delta=scores(y[None,:],x)-scores(y[None,:],z)
        count+=int((abs(delta)>=abs(diff)-1e-12).sum())
    return dict(permutations=N,method='exact' if exact else 'monte_carlo',
                p=count/N if exact else (count+1)/(N+1))

def readers(opts,truth):
    ids=set(truth)
    def ratings(p):
        vals=read(p)
        if len(vals)!=len(ids) or {r['id'] for r in vals}!=ids:raise ValueError('Require each of the 40 test IDs exactly once.')
        if any(r['request']!=truth[r['id']]['request'] for r in vals):raise ValueError('Prompt text mismatch.')
        mapping=dict(zip(LABELS,KEYS));mapping.update(dict(zip(KEYS,KEYS)))
        return {r['id']:mapping.get(r['action'].strip()) for r in vals}
    if opts.a.resolve()==opts.b.resolve():raise ValueError('Two distinct input sheets required.')
    a,b=ratings(opts.a),ratings(opts.b)
    if None in a.values() or None in b.values():raise ValueError('Each blind sheet needs all four-action labels completed.')
    agree=sum(a[i]==b[i] for i in ids)/len(ids)
    chance=sum(Counter(a.values())[k]*Counter(b.values())[k] for k in KEYS)/len(ids)**2
    disputes=[dict(id=i,request=truth[i]['request'],rater_A=a[i],rater_B=b[i],action='',reason='') for i in sorted(ids) if a[i]!=b[i]]
    if disputes and not opts.consensus:
        write(opts.out/'disagreements.csv',disputes)
        raise ValueError('Resolve just the disagreements in disagreements.csv and pass --consensus <file>.')
    if disputes:
        c=read(opts.consensus)
        if len(c)!=len(disputes) or {x['id'] for x in c}!={x['id'] for x in disputes}:raise ValueError('Check the adjudicated IDs.')
        for r in c:
            label=dict(zip(LABELS,KEYS)).get(r['action'].strip(),r['action'].strip())
            if label not in KEYS or not r['reason'].strip() or r['request']!=truth[r['id']]['request']:
                raise ValueError('Each disputed case requires the unchanged request, a consensus label and a reason.')
            a[r['id']]=label
    for i in ids:truth[i]['label']=a[i]
    return dict(labels='user-supplied two-reader consensus',agreement=agree,
                kappa=(agree-chance)/(1-chance) if chance<1 else None,n_disputed=len(disputes),
                a=sha(opts.a),b=sha(opts.b),consensus=sha(opts.consensus) if opts.consensus else None)
def run(opts):
    p=AUTO/'semantic_predictions.csv'
    assert sha(p)==json.loads((AUTO/'semantic_seal.json').read_text(encoding='utf8'))['hash']
    rows=read(p)
    truth={r['id']:r for r in read(DATA/'prompts.csv') if r['part']=='test'}
    assert len(truth)==len(rows)==40 and {r['id'] for r in rows}==set(truth)
    assert all(r['request']==truth[r['id']]['request'] for r in rows)
    if opts.a or opts.b:
        if not(opts.a and opts.b and opts.out) or opts.out.resolve()==AUTO.resolve():
            raise ValueError('Choose --a, --b and a distinct --out directory, preserving synthetic results.')
        meta=readers(opts,truth)
    else:
        meta=dict(labels='Synthetic references assigned by task design before prediction. Not human ratings.')
        opts.out=opts.out or AUTO
    y=np.array([KEYS.index(truth[r['id']]['label']) for r in rows])
    if len(set(y))!=4:raise ValueError('Macro-F1 requires support for all four protocol classes.')
    gen=np.random.default_rng(13419)
    # Paired, class-stratified resampling; equal coverage of each synthetic intent in every draw.
    idx=np.concatenate([gen.choice(np.flatnonzero(y==j),(10000,int((y==j).sum()))) for j in range(4)],axis=1)
    results={};boots={};pred={}
    for k in METHODS:
        predictions=pred[k]=np.array([(KEYS+['other']).index(r[k]) for r in rows])
        m=metrics(y,predictions);boots[k]=scores(y[idx],predictions[idx])
        m['bootstrap']=np.percentile(boots[k],[2.5,97.5]).tolist()
        results[k]=m
        print(k,m['correct'],'macroF1',round(m['macro_f1'],4),'false plans',m['incorrect_plans'],'/',m['should_stop'],flush=True)
    comps=[]
    for i,(aa,bb) in enumerate([('gui','keyword'),('lr','keyword'),('lr','gui'),('hybrid','gui')]):
        a,b=pred[aa],pred[bb]
        diff=results[aa]['macro_f1']-results[bb]['macro_f1']
        gain=int(((a==y)&(b!=y)).sum());loss=int(((a!=y)&(b==y)).sum())
        c=dict(left=aa,right=bb,macro_delta=diff,ci=np.percentile(boots[aa]-boots[bb],[2.5,97.5]).tolist(),
            gains=gain,losses=loss,accuracy_p_mcnemar=binomtest(gain,gain+loss).pvalue if gain+loss else 1.,
            **permutation(y,a,b,diff,123+i))
        comps.append(c)
    best=0
    for i,c in enumerate(sorted(comps,key=lambda r:r['p'])):
        best=min(1.,max(best,c['p']*(len(comps)-i)));c['p_holm']=best
    print('macro deltas, Holm',[(c['left'],c['right'],round(c['macro_delta'],4),round(c['p_holm'],4)) for c in comps])
    dump(opts.out/'language.json',dict(**meta,classes=KEYS,methods=results,comparisons=comps))
    write(opts.out/'language_classes.csv',[dict(method=k,**row) for k in METHODS for row in results[k]['by_class']])
    write(opts.out/'language_cases.csv',[dict(gold=truth[r['id']]['label'],**r) for r in rows])
    if not opts.a:
        for letter,seed in [('A',3317),('B',4917)]:
            sheet=[dict(id=r['id'],request=r['request'],action='',comment='') for r in rows]
            random.Random(seed).shuffle(sheet)
            dst=opts.out/'blind'/('semantic_'+letter+'.csv')
            if not dst.exists():write(dst,sheet)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['a','b','consensus','out']:p.add_argument('--'+name,type=Path)
    run(p.parse_args())
