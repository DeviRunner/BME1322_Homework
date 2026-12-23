"""Build all v6 bar plots from the frozen scores, with no network or model use."""
import re,statistics as st
from collections import Counter
from drawing import *
def ordered(rows,key,order):
    d={r[key]:r for r in rows}
    assert len(d)==len(rows)
    return [d[k] for k in order]
def by(data,**kw):
    return [r for r in data if all(r[k]==v for k,v in kw.items())]
def one(data,**kw):
    a=by(data,**kw)
    assert len(a)==1,kw
    return a[0]
def lbar(names,values,colors=SET,subs=None):
    return [Bar(t,v,c,sub=(subs[i] if subs else '')) for i,(t,v,c) in enumerate(zip(names,values,colors,strict=True))]
def vbar(values):
    return lbar(ARMS,values,subs=ARMN)
def cut(y):return [i*y//4 for i in range(5)]
def regdata(metric):
    return [r for r in means if r['measure']==metric]
def cohorts(d):
    return ordered(read(d),'cohort',['NFBS','SNSX','IXI'])
def meanbars(metric,subs,methods=('A','B','C')):
    d=ordered(regdata(metric),'method',methods)
    return [Bar(r['method'],r['mean'],SET[i],r['low'],r['high'],sub=subs[i]) for i,r in enumerate(d)]
def dense_changes(items):
    d=sorted(items,key=lambda a:-a[1])
    return [Bar(str(i+1),v,TEAL if v>=0 else RUST,pid=person) for i,(person,v) in enumerate(d)]
def check(values,expected,digits=2):
    assert [round(float(x),digits)for x in values]==expected,(values,expected)
PCT=cut(100)
FG='report_v6/'
KB='protocol_guides/'
original('01_workflow','智能体架构与模拟扫描流程','保留第六版的流程图。默认使用固定规则 V2、模型配准 B 和局部搜索 C。')
# Language
lang=ordered(read('language'),'method',['local','agent','sol'])
q=read('questions')
lt=read('language_tests')
assert {float(x['p_holm']) for x in lt}=={.4375}
lnames=('本地','Agent','Sol')
assert len(q)==40 and sum(x['gold'] in ('clarify','manual')for x in q)==20
def lc(k,ci=False):
    return [Bar(n,x[k],c,x['ci_low'] if ci else None,x['ci_high'] if ci else None) for n,c,x in zip(lnames,SET,lang)]
p2a=Panel('macro_f1','宏平均 F1','',[0,.2,.4,.6,.8,1],lc('macro_f1',True),FG+'language.csv / macro_f1','40 题，误差线为 95% 区间。宏 F1 的 7 项置换检验经 Holm 校正。',4)
p2b=Panel('correct','正确作答','题',cut(40),lc('correct'),FG+'language.csv / correct','共 40 题。正确数和误入规划数的 6 项精确 McNemar 检验经 Holm 校正。',0)
p2c=Panel('false_plans','误入规划','题',[0,1,2,3],lc('any_false_plan'),FG+'language.csv / any_false_plan','20 题应暂停。精确 McNemar 检验经 Holm 校正，误入规划越少越好。',0)
compound('02_language','语义理解','40 道中文指令，其中 20 道应暂停',[[p2a,p2b,p2c]],'宏 F1 的误差线为 95% 区间。括号内为双侧检验经 Holm 校正的 p 值，宏 F1 校正 7 项，两项计数合计校正 6 项。')
# Protocols
tot=ordered(read('totals',H),'arm',ARMS)
comp=read('comparisons',H)
assert [(x['method'],x['reference']) for x in comp]==[('V2','V1'),('V3','V1'),('V3','V2')]
assert all(x['n']=='48' and x['stop_n']=='12' for x in tot)
rate=[Bar(a+' '+b,x['exact_pct'],c,sub=f"{x['strict']} / {x['n']}") for a,b,c,x in zip(ARMS,ARMN,SET,tot)]
p3a=Panel('strict_accuracy','完整规划正确率','%',PCT,rate,KB+'totals.csv / exact_pct','48 条指令，24 组任务。按任务配对置换，三项比较经 Holm 校正。',suffix='%')
delta=[Bar(x['method']+' − '+x['reference'],x['change_pp'],c,x['lo'],x['hi'],sub=f"[{float(x['lo']):.2f}, {float(x['hi']):.2f}]",p=x['p_holm']) for x,c in zip(comp,(TEAL,BLUE,BLUE))]
p3b=Panel('accuracy_difference','正确率差','百分点',[0,10,20,30,40,50],delta,KB+'comparisons.csv / change_pp','24 组配对任务。误差线和括号内数字为 95% 区间，检验见图 3A。',signed=True)
compound('03_protocols','知识库与规划正确率','24 组任务，每组含中英文各一条指令',[[p3a,p3b]],'左图括号为按任务置换、经 Holm 校正的 p 值。右图误差线和方括号内数字为正确率差的 95% 区间。')
# Hippocampal anatomy
physical=read('physical_summary',H)
subjects=read('physical_subjects',H)
def hp(slug,title,unit,ticks,metric,note):
    data=ordered(by(physical,metric=metric),'arm',ARMS)
    assert float(data[2]['mean'])==float(data[1]['mean'])
    for k,a in enumerate(ARMS):
        assert math.isclose(float(data[k]['mean']),st.mean(float(x[metric]) for x in by(subjects,arm=a)),abs_tol=1e-7)
    return Panel(slug,title,unit,ticks,vbar([x['mean'] for x in data]),KB+'physical_summary.csv / '+metric,note,suffix='°' if unit=='°' else ('%' if unit=='%' else ''))
p4a=hp('t2_angle','与实采 T2 层面的夹角','°',cut(20),'angle_deg','18 人平均减小 13.20°，未校正 95% 区间为 11.71° 至 14.58°。p 值经 Holm 校正。')
p4b=hp('centroid_offset','推荐层到海马质心的垂距','mm',cut(12),'offset_mm','平均增加 0.28 mm，未校正 95% 区间为 0.01 至 0.54 mm。p 值经 Holm 校正。')
p4c=hp('long_axis','推荐面法向与海马长轴的夹角','°',cut(20),'pca_deg','Chu 7 T，18 人。长轴由人工分割估计，p 值经 Holm 校正。')
p4d=hp('hippocampal_coverage','海马层组覆盖率','%',PCT,'coverage_pct','Chu 7 T，18 人。按人等权平均，p 值经 Holm 校正。')
compound('04_anatomy','海马切面的方向与位置','Chu 7 T  ·  18 人，每人 3 次摆位',[[p4a,p4b],[p4c,p4d]],'按人配对置换，4 个指标经 Holm 校正。V2 与 V3 逐人相同，二者与 V1 的比较复用同一检验。',rowheights=[414,414])
# Registration
means=read('bar_means')
scores=read('paired')
reg=read('registration_qc')
tests=read('results')
paired={}
for r in by(scores,measure='corner_rms_mm'):
    paired.setdefault(r['person'],{})[r['method']]=float(r['value'])
changes=dense_changes([(id,v['A']-v['B']) for id,v in paired.items()])
assert len(changes)==58 and sum(b.value>0 for b in changes)==53
names5=('三片刚性','模型配准','全脑配准')
p5a=Panel('corner_rms','视野角点偏差','mm',[0,5,10,15,20,25,30],meanbars('corner_rms_mm',names5),FG+'bar_means.csv / corner_rms_mm','58 人，误差线为 95% 区间。配对 t 检验经 10 项 Holm 校正。')
p5b=Panel('pass_rate','AC-PC 切面达标率','%',PCT,meanbars('pass',names5[:2],('A','B')),FG+'bar_means.csv / pass','58 人，以全脑配准 C 为参照。误差线为 95% 区间，p 值经 10 项 Holm 校正。',suffix='%')
p5c=Panel('individual_change','每人角点偏差的变化，A − B','mm',[-40,-20,0,20,40,60,80],changes,FG+'paired.csv / corner_rms_mm，A − B','每柱一人，按 A − B 从大到小排列。53 人偏差减小，5 人增大。配对检验见图 5A。',dense=True,dense_leg=(('偏差减小  53 人',TEAL),('偏差增大  5 人',RUST)))
compound('05_registration','配准方法与重摆位误差','IXI 与 Leipzig  ·  58 人，390 次扰动',[[p5a,p5b],[p5c]],'上排为 95% 区间与配对 t 检验的 Holm 校正 p 值。C 为达标判定参照。下图每柱一人，按偏差减小量排序。',rowheights=[454,355])
# Planning
plan=read('planning_qc')
names6=('直接迁移','层组内重选','局部搜索')
def coverage(k):
    rows=by(plan,method=k)
    assert len(rows)==300
    return st.mean(st.mean(float(r['coverage_pct'])for r in rows if r['case_id']==p)for p in sorted({r['case_id']for r in rows}))
cov=[coverage(k) for k in 'ABC']
check(cov,[98.29,98.29,98.30])
p6a=Panel('target_content','目标相对含量','%',PCT,meanbars('band_rel_pct',names6),FG+'bar_means.csv / band_rel_pct','UNC，10 人。5 mm 窗的含量比，误差线为 95% 区间，p 值经 10 项 Holm 校正。',suffix='%')
p6b=Panel('plane_offset','重摆位偏移','mm',[0,1,2,3,4,5],meanbars('symmetric_offset_mm',names6),FG+'bar_means.csv / symmetric_offset_mm','UNC，10 人。误差线为 95% 区间，配对 t 检验经 10 项 Holm 校正。')
p6c=Panel('stack_coverage','层组覆盖率','%',PCT,lbar('ABC',cov,subs=names6),FG+'planning_qc.csv / coverage_pct，先按人平均','UNC，10 人。A 与 B 逐人相同。C 的比较沿用 344 项 Holm 校正。',suffix='%')
compound('06_planning','切片规划策略','UNC  ·  10 人，5 个目标，300 个场景',[[p6a,p6b,p6c]],'配对 t 检验经 Holm 校正。前两图校正 10 项，误差线为 95% 区间。覆盖率沿用 344 项校正，A 与 B 逐人相同。',width=1470)
# Between-participant comparisons
relative=cohorts('relative')
frames=cohorts('frames')
def paired_bars(slug,title,unit,ticks,data,keys,source,note,show_p):
    leg=(('原始实采',GRAY),('Agent',TEAL))
    bars=[];clusters=[]
    for row in data:
        clusters.append(row['cohort'])
        if not show_p:
            r=next(t for t in json.loads((DEST/'comparisons.json').read_text(encoding='utf8')) if t['panel']=='07b' and t['first'].startswith(row['cohort']+' '))
            row=dict(row,p_holm=r['p_holm'])
        for (lab,color),key in zip(leg,keys):
            bars.append(Bar(lab,row[key],color,p=row['p_holm']))
    return Panel(slug,title,unit,ticks,bars,source+' / '+' · '.join(keys),note,clusters=clusters,legend=leg)
p7a=paired_bars('relative_D','相对位置离散度 D','百分点',cut(8),relative,['original_pp','agent_pp'],FG+'relative.csv','同名点在图框内的相对位置越接近，D 越小。三个队列的 p 值经 Holm 校正。',True)
p7b=paired_bars('demeaned_D','扣除整体平移后的 D','百分点',cut(4),relative,['demeaned_original_pp','demeaned_agent_pp'],FG+'relative.csv','每人分别扣除各参考点的平均位置，按受试者置换。三队列 p 值经 Holm 校正。',False)
compound('07_relative','同名结构在视野中的相对位置','NFBS 125 人   ·   SNSX 20 人   ·   IXI 40 人',[[p7a,p7b]],'D 越小，跨人位置越一致。NFBS 和 IXI 取双侧八区质心，SNSX 取 32 个人工标志。两图各按 3 个队列做 Holm 校正。',width=1510)
p8a=paired_bars('distance','跨人距离 D','mm',cut(20),frames,['acquired_D_mm','gui_D_mm'],FG+'frames.csv','以画面中心为原点测量。三个队列的 p 值经 Holm 校正。',True)
reductions=[Bar(x['cohort'],-float(x['change_mm']),TEAL,-float(x['high_mm']),-float(x['low_mm'])) for x in frames]
p8b=Panel('distance_reduction','跨人距离减小量','mm',cut(20),reductions,FG+'frames.csv / −change_mm，区间 [−high_mm, −low_mm]','实采减去 Agent，误差线为配对重抽样的 95% 区间。配对检验见图 8A。')
compound('08_acquisition','同名结构的跨人距离','NFBS 125 人   ·   SNSX 20 人   ·   IXI 40 人',[[p8a,p8b]],'NFBS 取全脑质心，SNSX 取人工标志，IXI 取脑区质心。左图 p 值经 Holm 校正，右图误差线为差值的 95% 区间。',width=1510)
original('09_paper','Tullo 论文图窗与 Agent 推荐层','保留原始图像对照。论文回放汇总见 S09，三次摆位见 T3。')
