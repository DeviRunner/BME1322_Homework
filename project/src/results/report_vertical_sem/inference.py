"""Offline comparison registry. Run with the project's NumPy/SciPy environment.
Records primary results separately from exploratory additions. Never treats repeated
poses, languages, landmarks or individual windows as independent participants.
"""
from pathlib import Path
from collections import Counter
from itertools import product,combinations
from math import isclose
import csv,sys,json
import numpy as np
from scipy.stats import ttest_rel,binomtest,fisher_exact
from drawing import R,H,DEST,read
sys.path.insert(0,str(R))
import recompute as fov
def check(actual,expected):
    np.testing.assert_allclose(float(actual),float(expected),rtol=2e-8,atol=1e-11)
def adjust(pvals):
    p=np.asarray(pvals,float)
    n=p.size; ix=np.argsort(p,kind='stable')
    out=np.empty(n);out[ix]=np.minimum(1.,np.maximum.accumulate(p[ix]*np.arange(n,0,-1)))
    return out
def grouped_sign_test(d):
    """Exact two-sided randomization of sums; zero differences do not change the null."""
    a=np.asarray(d,dtype=float)
    b=a[np.abs(a)>0];n=len(b)
    if not n:return 1.,1
    assert n<=24
    def half(x):
        out=np.array([0.])
        for v in x:out=np.concatenate((out+v,out-v))
        return out
    dist=half(b[:n//2])[:,None]+half(b[n//2:])[None,:]
    tol=max(1e-12,np.sum(abs(a))*1e-13)
    return np.mean(np.abs(dist)>=abs(np.sum(a))-tol).item(),int(dist.size)
def f1_exact(qs,l,r):
    targets=[x['gold'] for x in qs]
    def score(y):
        labels=['axial','sagittal','clarify','manual']
        correct=Counter(x for x,t in zip(y,targets) if x==t)
        return sum((2*correct[k])/(targets.count(k)+y.count(k)) for k in labels)/len(labels)
    x=[q[l]for q in qs];y=[q[r]for q in qs]
    pos=[j for j in range(len(x))if x[j]!=y[j]]
    assert len(pos)<19
    delta=abs(score(x)-score(y));denom=2**len(pos);count=0
    for flags in product([0,1],repeat=len(pos)):
        a=x.copy();b=y.copy()
        for i,flag in zip(pos,flags):
            if flag:a[i],b[i]=b[i],a[i]
        count+=int(abs(score(a)-score(b))>=delta-1e-12)
    return count/denom,denom,score(x),score(y),len(pos)
tests=[]
def add(panel,measure,i,j,labels,n,unit,method,family,p,*,a,b,adjusted=None,changed='',steps='',ref='',status='新增',note='',show=True,t_raw=None,seed=None):
    row=dict(panel=panel,measure=measure,i=i,j=j,first=labels[i],second=labels[j],first_stat=float(a),second_stat=float(b),n=n,unit=unit,changed=changed,
        method=method,family=family,p_raw=float(p) if p is not None else None,p_holm=float(adjusted)if adjusted is not None else None,
        steps=steps,source=ref,status=status,note=note,show=bool(show),sensitivity_p=t_raw,seed=seed)
    tests.append(row)
    return row
def holm(family):
    group=[t for t in tests if t['family']==family and t['p_raw']!=None]
    assert group
    for t,p in zip(group,adjust([r['p_raw']for r in group])):
        if t['p_holm'] is not None:check(p,t['p_holm'])
        t['p_holm']=float(p)
def equal(panel,metric,i,j,labels,n,unit,val,ref):
    return add(panel,metric,i,j,labels,n,unit,'逐单位完全相同','不检验',None,a=val,b=val,changed=0,ref=ref,status='相同',note='没有不一致的配对，不标 p。',show=False)
def language():
    q=read('questions')
    assert len(q)==40
    names=('本地','Agent','Sol')
    old=read('language_tests');family=read('language_family')
    families=[float(x['p'])for x in family]
    assert len(families)==6
    fresh=[]
    for (i,l),(j,r) in combinations(enumerate(['local','agent','sol']),2):
        p,steps,a,b,ch=f1_exact(q,l,r)
        orig=[z for z in old if {z['left'],z['right']}=={l,r}]
        if orig:
            orig=orig[0];check(p,orig['p'])
            ph=adjust(families)[families.index(p)]
            check(ph,orig['p_holm'])
            key='原语义 6 项'
        else:
            ph=None;key='补充 F1 三对'
        entry=add('02a','宏平均 F1',i,j,names,40,'题','按题交换两版预测的双侧精确置换',key,p,a=a,b=b,adjusted=ph,changed=ch,steps=steps,
                  ref='report_v6/questions.csv · language_tests.csv · language_family.csv',status='复核' if orig else '补充',
                  show=bool(orig),note='图中保留原报告以 Agent 为中心的两项比较。补充三对校正结果单列。')
        fresh.append(entry)
        for panel,key,metric in [('02b','acc','正确作答'),('02c','false','误入规划')]:
            rows=q if key=='acc' else [x for x in q if x['gold'] in ('clarify','manual')]
            def val(x,k):return x[k]==x['gold'] if key=='acc' else x[k]in('axial','sagittal')
            xx,yy=([val(x,k)for x in rows]for k in (l,r))
            left=sum(a and not b for a,b in zip(xx,yy));right=sum(b and not a for a,b in zip(xx,yy))
            disc=left+right
            if not disc:
                equal(panel,metric,i,j,names,len(rows),'题',sum(xx),'report_v6/questions.csv')
                continue
            prob=binomtest(left,disc,p=.5,alternative='two-sided').pvalue
            check(prob,grouped_sign_test(np.asarray(xx,int)-np.asarray(yy,int))[0])
            entry=add(panel,metric,i,j,names,len(rows),'题','双侧精确 McNemar','语义计数 6 项',prob,
                a=sum(xx),b=sum(yy),changed=disc,ref='report_v6/questions.csv',note=f'第一组独有 {left} 题，第二组独有 {right} 题。')
    # Keep all six original F1 contrasts; extend that family by the missing local vs Sol pair.
    extra=next(r for r in fresh if r['status']=='补充')
    enlarged=families+[extra['p_raw']]
    adjusted=adjust(enlarged)
    for t in fresh:
        if t['p_holm'] is not None:
            t['previous_holm']=t['p_holm']
        t['p_holm']=float(adjusted[enlarged.index(t['p_raw'])])
        if 'previous_holm'in t:check(t['previous_holm'],t['p_holm'])
        t.update(family='宏 F1 原 6 项加本地与 Sol 共 7 项',show=True,
                 note='扩展到七项后，两项原有对照的校正 p 均保持 0.4375。本地与 Sol 比较为事后补充。')
    # Predefined six possible binary contrasts; retain p=1 as placeholder
    # for zero-discordance pairs during adjustment, without claiming a test.
    binary=[t for t in tests if t['panel']in ['02b','02c']]
    assert len(binary)==6
    for t,p in zip(binary,adjust([x['p_raw'] if x['p_raw']is not None else 1 for x in binary])):
        if t['p_raw']is not None:t['p_holm']=float(p)

def protocols():
    rows=read('by_prompt',H)
    arms=['V1','V2','V3']
    saved=read('comparisons',H)
    for panel,title,k in [('03a','完整规划正确率','correct'),('S03a','生成规划','produced'),('S03b','切面类别正确','plane_ok'),('S03d','正确暂停','correct')]:
        points=[t for t in rows if (t['family']=='stop')==(panel=='S03d')]
        ids=sorted({x['group']for x in points});n=len(ids)
        assert n==(6 if panel=='S03d' else 24)
        def arr(arm):
            obs=sorted([t for t in points if t['arm']==arm],key=lambda t:(t['group'],t['lang']))
            assert len(obs)==2*n
            return np.array([int(t[k])for t in obs]).reshape(n,2)
        for i,j in combinations(range(3),2):
            a,b=arr(arms[i]),arr(arms[j])
            if np.array_equal(a,b):
                equal(panel,title,i,j,arms,n,'个双语任务',a.sum(),'protocol_guides/by_prompt.csv');continue
            delta=(a-b).sum(1)
            raw,steps=grouped_sign_test(delta)
            originally=panel=='03a'
            if originally:
                s=next(y for y in saved if (y['reference'],y['method'])==(arms[i],arms[j]))
                check(raw,s['p_exact']);check(-delta.mean()*50,s['change_pp'])
            val=lambda q:q.mean()*100 if originally else q.sum()
            add(panel,title,i,j,arms,n,'个双语任务','双语任务整体交换的双侧精确置换','主协议 3 项' if originally else '协议切面 3 项',raw,
                a=val(a),b=val(b),adjusted=s['p_holm'] if originally else None,steps=steps,changed=int(np.count_nonzero(delta)),
                ref='protocol_guides/by_prompt.csv · comparisons.csv',status='复核' if originally else '新增',note='每个任务的两种语言共同交换。')
    holm('主协议 3 项')
    dom=[z for z in tests if z['panel']=='S03b']
    for t,p in zip(dom,adjust([r['p_raw'] if r['p_raw'] is not None else 1. for r in dom])):
        if t['p_raw'] is not None:t['p_holm']=float(p)
    # The strict count and percentage are the exact same comparisons.
    for t in [x for x in tests if x['panel']=='03a']:
        tests.append(dict(t,panel='S03c',measure='完整规划正确数',first_stat=round(t['first_stat']*.48),second_stat=round(t['second_stat']*.48),status='同一比较',note='复用图 3A 同一假设。'))
def hippocampus():
    rows=read('physical_subjects',H)
    arms=['V1','V2','V3']
    for panel,key,title in [('04a','angle_deg','实采 T2 夹角'),('04b','offset_mm','质心垂距'),('04c','pca_deg','长轴夹角'),('04d','coverage_pct','海马覆盖率')]:
        x,y,z=[np.array([float(r[key])for r in sorted(rows,key=lambda r:int(r['person'])) if r['arm']==a])for a in arms]
        assert len(x)==18
        np.testing.assert_array_equal(y,z)
        p,steps=grouped_sign_test(x-y)
        add(panel,title,0,1,arms,len(x),'人','逐人均值差的双侧精确符号翻转','海马 4 个不同终点',p,a=x.mean(),b=y.mean(),changed=int(np.count_nonzero(x-y)),
            steps=steps,ref='protocol_guides/physical_subjects.csv',t_raw=float(ttest_rel(y,x).pvalue),
            note='每人先合并 3 次摆位。V2 与 V3 逐人相同，V1 对 V3 复用同一个检验。另附未校正配对 t 检验作敏感性分析。')
        equal(panel,title,1,2,arms,18,'人',y.mean(),'protocol_guides/physical_subjects.csv')
    holm('海马 4 个不同终点')
    for t in [r for r in tests if r['family']=='海马 4 个不同终点']:
        tests.append(dict(t,second='V3',j=2,status='同一比较',note='V3 与 V2 每人每次摆位结果相同，复用 V1 对 V2。'))
def registration_and_planning():
    paired=read('paired')
    old=read('results')
    ext=read('family_344')
    nkeys={'corner_rms_mm':('05a','视野角点偏差'),'pass':('05b','AC-PC 达标率'),'band_rel_pct':('06a','目标相对含量'),'symmetric_offset_mm':('06b','重摆位偏移')}
    for x in old:
        l,r=x['right'],x['left']
        get=lambda arm:{t['person']:float(t['value'])for t in paired if t['measure']==x['measure']and t['method']==arm}
        a,b=get(l),get(r);assert set(a)==set(b)
        a,b=([d[u]for u in sorted(d)]for d in(a,b))
        panel,m=nkeys[x['measure']]
        t=ttest_rel(b,a)
        check(t.pvalue,x['p_raw']);check(np.mean(b)-np.mean(a),x['difference'])
        it=add(panel,m,ord(l)-65,ord(r)-65,'ABC',len(a),'人','双侧配对 t 检验','配准和规划主比较 10 项',t.pvalue,adjusted=x['p_holm'],a=np.mean(a),b=np.mean(b),
            ref='report_v6/paired.csv · results.csv',status='复核',note='按人配对，扩展 344 项校正结果另列。')
        it['p344']=float(x['p_all_source'])
    holm('配准和规划主比较 10 项')
    for z,p in zip(ext,adjust([float(x['p_raw'])for x in ext])):check(z['p_holm_all'],p)
    plan=read('planning_qc')
    ids=sorted({z['case_id'] for z in plan});assert len(ids)==10
    cov={m:np.array([np.mean([float(x['coverage_pct'])for x in plan if x['method']==m and x['case_id']==id])for id in ids])for m in 'ABC'}
    for i,j in combinations(range(3),2):
        a,b=cov['ABC'[i]],cov['ABC'[j]]
        if np.allclose(a,b,rtol=0,atol=1e-12):
            equal('06c','层组覆盖率',i,j,'ABC',10,'人',a.mean(),'report_v6/planning_qc.csv')
            continue
        test=ttest_rel(a,b)
        hit=next(z for z in ext if z['series']=='plan/UNC/coverage_pct'and z['first']=='ABC'[j]and z['second']=='ABC'[i])
        check(test.pvalue,hit['p_raw'])
        it=add('06c','层组覆盖率',i,j,'ABC',10,'人','双侧配对 t 检验','扩展比较 344 项',test.pvalue,a=a.mean(),b=b.mean(),adjusted=hit['p_holm_all'],
          ref='report_v6/planning_qc.csv · family_344.csv',status='复核',note='A 与 B 各人的层组覆盖率相同。C 与 A、C 与 B 沿用 344 项校正。')
        it['p344']=it['p_holm']
def spatial():
    names=['NFBS','SNSX','IXI']
    frames=read('frames');rel=read('relative')
    for idx,name in enumerate(names):
        r=next(t for t in rel if t['cohort']==name)
        fr=next(t for t in frames if t['cohort']==name)
        for panel,metric,orig,keys in [('07a','相对离散度 D',r,('original_pp','agent_pp')),('07b','去平移后的 D',r,('demeaned_original_pp','demeaned_agent_pp')),('08a','跨人距离 D',fr,('acquired_D_mm','gui_D_mm'))]:
            [(x,u,_),(y,v,_)],_=fov.cohort(name,mask=(panel=='08a' and name=='NFBS'))
            if panel!='08a':x,y=u,v
            if panel=='07b':
                x=x-x.mean(1,keepdims=True);y=y-y.mean(1,keepdims=True)
            a=fov.dist(x);b=fov.dist(y)
            check(a,orig[keys[0]]);check(b,orig[keys[1]])
            saved=panel!='07b'
            seed=int(orig['swap_seed'])if saved else (81320+idx)
            raw,steps=fov.swap(x,y,seed)
            if saved:check(raw,orig['p_raw'])
            labels=[g+' '+arm for g in names for arm in ('原始实采','Agent')]
            add(panel,metric,idx*2,idx*2+1,labels,len(x),'人','以 D² 差为统计量，逐人整组交换，'+('精确' if len(x)<=20 else '蒙特卡洛 + 1'),
                panel+' 跨人 3 队列',raw,a=a,b=b,adjusted=orig['p_holm'] if saved else None,steps=steps,seed=(seed if len(x)>20 else None),
                ref='report_v6/points.csv · grids.csv · recompute.py',status='复核' if saved else '新增',
                note='去平移在各人各方法内完成，所有点共同交换。' if not saved else '按该队列的整名受试者交换实采与 Agent 坐标。')
    for p in ['07a','07b','08a']:holm(p+' 跨人 3 队列')
    for i,j in combinations(range(3),2):
        counts=[]
        for k in [i,j]:
            r=next(t for t in frames if t['cohort']==names[k])
            v,n=int(r['warning_n']),int(r['n_people'])
            counts.append([v,n-v])
        p=fisher_exact(counts,alternative='two-sided').pvalue
        a,b=counts
        add('S08b','触发复核比例',i,j,names,f'{sum(a)} + {sum(b)}','人','双侧 Fisher 精确检验','复核率 3 对',p,
            a=100*a[0]/sum(a),b=100*b[0]/sum(b),ref='report_v6/frames.csv · warning_n/n_people',
            note='按不同队列独立比较人数比例，分母不同，不比较绝对计数。')
    holm('复核率 3 对')
def papers():
    papers=read('papers',H);arms=['V1','V2','V3']
    publications=sorted({row['id'].split('-')[0] for row in papers})
    def grouped(a,k,ids):return np.array([sum(int(x[k])for x in papers if x['id'].startswith(l+'-')and x['arm']==a) for l in ids])
    use=[id for id,n in zip(publications,grouped('V1','compared',publications)) if n]
    assert len(use)==5 and len(publications)==6
    for a in arms[1:]:
        np.testing.assert_array_equal(grouped(a,'compared',publications),grouped('V1','compared',publications))
    for panel,metric,k in [('S09a','出图请求','output'),('S09b','方向匹配请求','correct_plane'),('S09c','提示复核的扫描','review'),('S09d','中心达标图窗','strict')]:
        ids=use if k in ('review','strict') else publications
        for i,j in combinations(range(3),2):
            x=grouped(arms[i],k,ids);y=grouped(arms[j],k,ids)
            if np.array_equal(x,y):
                equal(panel,metric,i,j,arms,len(ids),'篇论文',x.sum(),'protocol_guides/papers.csv');continue
            assert k=='strict' and np.count_nonzero(x-y)==1
            # Enumerate all 2^5 paper-level labelings; each study keeps all windows, languages, poses intact.
            prob=np.mean([abs(np.dot(s,x-y))>=abs(sum(x-y)) for s in product((-1,1),repeat=len(ids))])
            check(prob,grouped_sign_test(x-y)[0])
            add(panel,metric,i,j,arms,len(ids),'篇有图窗的论文','论文整组交换的双侧精确置换','论文中心达标 3 对',prob,
                a=x.sum(),b=y.sum(),changed=1,steps=2**len(ids),ref='protocol_guides/papers.csv · strict',status='探索',
                note='仅 1 篇存在差异。比较固定 81 次图窗中的总达标数，按 5 篇整体交换，不能按 81 个独立样本推断。')
    d=[t for t in tests if t['panel']=='S09d']
    for t,p in zip(d,adjust([t['p_raw'] if t['p_raw']is not None else 1 for t in d])):
        if t['p_raw'] is not None:t['p_holm']=float(p)
def table2():
    # Each cluster is a re-display of a pre-existing paired test, with both correction families.
    for panel,items in [('T2a',[('05a',1),('06b',2)]),('T2b',[('05b',1),('06a',2)])]:
        for ix,(code,j) in enumerate(items):
            rec=next(t for t in tests if t['panel']==code and t['i']==0 and t['j']==j)
            tests.append(dict(rec,panel=panel,i=ix*2,j=ix*2+1,status='同一比较',note='同一配对检验。括号上方依次列出 10 项和 344 项范围内的 Holm 校正结果。'))
def output():
    tests.sort(key=lambda t:(t['panel'],t['i'],t['j']))
    assert all(x['p_holm'] is not None and 0<=x['p_raw']<=x['p_holm']<=1 for x in tests if x['show'])
    assert len(tests)==len(set((x['panel'],x['i'],x['j'])for x in tests))
    head={'panel':'子图','measure':'指标','first':'第一组','second':'第二组','first_stat':'第一组值','second_stat':'第二组值','n':'样本量','unit':'统计单位','changed':'非零差异单位数','method':'检验方法','family':'Holm校正范围','p_raw':'原始p','p_holm':'校正p','p344':'扩展344项校正p','previous_holm':'原始六项校正p','sensitivity_p':'附加配对t检验原始p','steps':'枚举或抽样次数','seed':'模拟种子','show':'图上括号','status':'结果属性','note':'说明','source':'数据来源'}
    with (DEST/'p_values.csv').open('w',encoding='utf-8-sig',newline='')as f:
        w=csv.writer(f);w.writerow(list(head.values()))
        for t in tests:w.writerow([t.get(k) if k!='show'else('是'if t[k]else'否')for k in head])
    (DEST/'comparisons.json').write_text(json.dumps(tests,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf-8')
    print('Registered',len(tests),'pairs;',sum(x['show'] for x in tests),'brackets before panel export.',Counter(x['status']for x in tests))
    for t in tests:
        if t['panel'] in ['07b','08a','S08b','S09d']and t['show']:print(t['panel'],t['first'],t['second'],t['p_raw'],t['p_holm'])
if __name__=='__main__':
    language();protocols();hippocampus();registration_and_planning();spatial();papers();table2();output()
