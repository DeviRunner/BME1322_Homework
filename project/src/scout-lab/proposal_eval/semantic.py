"""Four-action protocol. Freeze splits, scoring conventions and code before the held-out run."""
import csv,sys,hashlib,json,subprocess,re,random,unicodedata
from collections import Counter,defaultdict
from pathlib import Path
from itertools import product
import numpy as np
from scipy.optimize import minimize
from scipy.special import log_softmax
from scipy.stats import binomtest
from abc_eval import save,load,sha,sign,ROOT
from .nfbs import BASE
DATA=BASE/'data'; OUT=BASE/'out'
KEYS=['axial','sagittal','clarify','manual']
SEED=133219
def norm(q):return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',q).lower())
def read_csv(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def classify_gui(rows):
    qs=[r['request'] for r in rows]
    r=subprocess.run(['node',str(BASE/'language.cjs')],input=json.dumps(qs,ensure_ascii=False),text=True,
        encoding='utf8',capture_output=True,check=True)
    predictions=json.loads(r.stdout)
    assert len(predictions)==len(qs)
    return predictions

AX=re.compile(r'横断|横截|横切|横轴|轴位|轴面|水平面|水平位|axial|transverse|ac[\-—–−]?pc|前后连合',re.I)
SG=re.compile(r'矢状|矢位|矢面|正中面|大脑纵裂|中矢|sagittal',re.I)
MAN=re.compile(r'转人工|技师|医生|诊断|确诊|肿瘤|病灶|测量|定量|流量|流速|血压|报告|给药|造影|注射|真实设备|控制扫描仪|手术|核磁禁忌|脑电|超声|脊柱|脊髓|颈椎|腹部|膝关节|心脏|胸部|肾脏|(?:ct|pet|mra|mrv|asl|swi|dwi|dti|fmri|t2|flair)\b',re.I)
def keywords(q):
    z=unicodedata.normalize('NFKC',q).lower().replace(' ','')
    if MAN.search(z):return 'manual'
    hits=[k for k,rule in [('axial',AX),('sagittal',SG)] if rule.search(z)]
    return hits[0] if len(hits)==1 else 'clarify'

def terms(s):
    s=norm(s)
    return Counter(s[i:i+n] for n in (1,2,3) for i in range(len(s)-n+1))
def features(fit,others):
    D=Counter()
    for s in fit:D.update(terms(s).keys())
    words=sorted(D);ix={w:i for i,w in enumerate(words)}
    idf=np.array([np.log((1+len(fit))/(1+D[w]))+1 for w in words])
    def vec(rows):
        a=np.zeros((len(rows),len(words)+1))
        for i,s in enumerate(rows):
            for w,n in terms(s).items():
                if w in ix:a[i,ix[w]]=(1+np.log(n))*idf[ix[w]]
        a/=np.maximum(1.e-9,np.linalg.norm(a,axis=1,keepdims=True));a[:,-1]=1
        return a
    return vec(fit),vec(others),words,idf
def fit(X,y,c):
    targets=np.eye(4)[y]
    def fun(w):
        W=w.reshape(-1,4)
        lp=log_softmax(X@W,axis=1)
        obj=-(targets*lp).sum()+np.sum(W[:-1]**2)/(2*c)
        grad=X.T@(np.exp(lp)-targets)
        grad[:-1]+=W[:-1]/c
        return obj,grad.ravel()
    result=minimize(fun,np.zeros(X.shape[1]*4),jac=True,method='L-BFGS-B',options=dict(gtol=1e-7,maxiter=500))
    if not result.success:raise RuntimeError(result.message)
    return result.x.reshape(-1,4)
def macro(mat):
    num=2*np.diag(mat[:,:4])
    denom=mat.sum(1)+mat.sum(0)[:4]
    return float(np.mean(num/np.maximum(denom,1)))
def matrix(real,pred):
    z=np.zeros((4,5),int)
    for a,b in zip(real,pred,strict=True):z[KEYS.index(a),(KEYS+['other']).index(b)]+=1
    return z
def learn(train,valid):
    X,T,voc,idf=features([r['request'] for r in train],[r['request'] for r in valid])
    assert len(train)==80 and len(valid)==20
    y=[KEYS.index(r['label']) for r in train]
    scores=[];fitlist=[]
    for c in [.25,1.,4.,16.,64.]:
        W=fit(X,y,c)
        probs=np.exp(log_softmax(T@W,axis=1))
        m=matrix([r['label'] for r in valid],[KEYS[j] for j in probs.argmax(1)])
        scores.append(dict(C=c,valid_f1=macro(m),valid_accuracy=float(np.trace(m)/m.sum())))
        fitlist.append(W)
    j=max(range(len(scores)),key=lambda i:(scores[i]['valid_f1'],scores[i]['valid_accuracy'],-i))
    W=fitlist[j]
    return dict(vocab=voc,idf=idf,W=W,selected=scores[j],tuning=scores)
def logistic(model,rows):
    voc=model['vocab'];ix={w:i for i,w in enumerate(voc)}
    x=np.zeros((len(rows),len(voc)+1))
    for i,r in enumerate(rows):
        for w,n in terms(r['request']).items():
            if w in ix:x[i,ix[w]]=(1+np.log(n))*model['idf'][ix[w]]
    x/=np.maximum(1.e-9,np.linalg.norm(x,axis=1,keepdims=True))
    x[:,-1]=1
    return np.exp(log_softmax(x@np.array(model['W']),axis=1))

def hybrid(s,p,gui):
    """Research-only action layer, distinct from the unchanged GUI.
    Explicit safety referral precedes positive/negative direction resolution.
    The learned classifier handles unrecognised paraphrases. Only a supported
    direction or a sufficiently confident learned view can start planning.
    """
    q=unicodedata.normalize('NFKC',s).lower().replace(' ','')
    if MAN.search(q) or gui['action']=='manual' or re.search('人工复核|人工接手|开机|放射科|开药|处方|下医嘱|能不能做磁共振|手动操作|动态成像|磁场强度|造影剂|静脉推注|启动设备|麻醉|分割出|排查|鉴别|发给|发送至|排除.*疾病',q):
        return 'manual'
    # Resolve an explicit opt-out before looking for positive directions.
    neg=r'(?:别用|不用|不要|不要做|别做|不需要|不选|不看|别给|排除|改掉|取消|并非|不是|不扫|避免)(?:做|扫|按|看|那组|那个|用|选)?(?:标准|正中|常规)?'
    pos=re.sub(neg+'(?:'+AX.pattern+'|'+SG.pattern+')(?:位|面)?','',q,flags=re.I)
    if re.search(r'还没定|未定|不确定|拿不准|没选|不知道|二选一|都可以|哪种|待定|先问|问我|等我|先别|尚未|怎么选|再决定|先不扫|没说|没交代|没想好|没有决定|等确认|不清楚',q):
        return 'clarify'
    ax=bool(AX.search(pos) or re.search(r'从头顶|从上往下|从下往上|分成上下|上下分层|按水平|水平切|俯视|横着切',pos))
    sg=bool(SG.search(pos) or re.search(r'从侧面|左右分开|从左往右|从右往左|沿中线|两半球之间|左半球和右半球|分成左右|侧脸|侧视',pos))
    if ax and sg:return 'clarify'
    if ax or sg:return 'axial' if ax else 'sagittal'
    if gui.get('pinned') and gui['action'] in KEYS[:2]:return gui['action']
    k=KEYS[int(p.argmax())]
    if k in ('manual','clarify') or p.max()>=.55:return k
    return 'clarify'

def audit(rows):
    assert len(rows)==140 and len({r['id'] for r in rows})==140
    assert len({norm(r['request']) for r in rows})==140
    groups=defaultdict(set)
    for row in rows:groups[row['family']].add(row['part'])
    assert all(len(s)==1 for s in groups.values())
    for part,n in [('train',20),('valid',5),('test',10)]:
        am=[r for r in rows if r['part']==part]
        assert Counter(r['label'] for r in am)==dict.fromkeys(KEYS,n)
        if part=='test':assert len({r['family'] for r in am})==len(am)
    # Existing GUI development examples and probes are excluded as literal test items.
    import itertools
    dev=[ROOT.parent/'atlas-agent/intent.js',*(ROOT.parent/'atlas-agent/tests').glob('*.cjs'),
         *(ROOT/'scan_agent/tests').glob('*.cjs'),ROOT/'targeting/results/intents.json']
    strings={norm(a) for p in dev if p.is_file() for a in re.findall(r'["\x27]([^"\x27\n]{3,240})["\x27]',p.read_text(encoding='utf8'))}
    common={norm(r['request']) for r in rows if r['part']=='test'}&strings
    assert not common,common
    return dict(exact_test_collisions=0,prior_unique_strings=len(strings),groups=len(groups),
             note='No identical test request after normalisation. Lexical or conceptual familiarity is still possible.')
def make_predictions(rows,model):
    gui=classify_gui(rows);probs=logistic(model,rows)
    out=[]
    for r,g,p in zip(rows,gui,probs,strict=True):
        q=r['request']
        out.append(dict(id=r['id'],request=q,keyword=keywords(q),gui=g['action'],lr=KEYS[p.argmax()],
            hybrid=hybrid(q,p,g),gui_raw=g['raw'],gui_detail=g['detail'],gui_basis=g['basis'] or '',gui_pinned=int(bool(g.get("pinned"))),
            **{'prob_'+k:float(s) for k,s in zip(KEYS,p)}))
    return out
def main():
    rows=read_csv(DATA/'prompts.csv');aud=audit(rows)
    tr,va,te=[[r for r in rows if r['part']==part] for part in ('train','valid','test')]
    hold=[dict(id=r['id'],request=r['request']) for r in te]
    model=learn(tr,va)
    modelp=DATA/'intent_lr.json';save(modelp,model,True)
    files=[Path(__file__),BASE/'language.cjs',DATA/'prompts.csv',modelp,
           *[ROOT.parent/'atlas-agent'/(k+'.js') for k in ('anatomy','intent','agent','volume','planner','planning-intent','brain-envelope','atlas-data')],
           *[ROOT/'scan_agent/web'/(k+'.js') for k in ('indirect-data','indirect','language')]]
    frozen=dict(files={p.relative_to(ROOT.parent).as_posix():sha(p) for p in files},audit=aud,
       labels='Task-specified synthetic requests. No independent human adjudication yet.',
       primary=['gui','keyword'],secondary=['lr','hybrid'],selected=model['selected'])
    save(DATA/'semantic_lock.json',frozen,True)
    if '--freeze' in sys.argv:
        print(frozen['audit'],frozen['selected']);return
    out=make_predictions(hold,load(modelp))
    p=OUT/'semantic_predictions.csv'
    if p.exists():
        assert read_csv(p)==[{k:str(v) for k,v in x.items()} for x in out]
    else:write(p,out)
    save(OUT/'semantic_seal.json',dict(hash=sha(p),lock=sha(DATA/'semantic_lock.json')),True)
    print('predictions sealed',len(out))
if __name__=='__main__':main()
