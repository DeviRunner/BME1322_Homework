"""Write main report figures, supplementary comparisons and plots for tables 1–3."""
from build import *

def supp(*a,**kw):
    compound(*a,kind='补充图',**kw)
def table(*a,**kw):
    compound(*a,kind='表格转图',**kw)
report=(ROOT/'report.md').read_text(encoding='utf-8')
# Table 1. Only compare counts with the same units and on separate axes.
train=next(r for r in report.splitlines() if r.startswith('| 训练与验证 |'))
counts=[int(v.replace(',','')) for v in re.findall(r'\d[\d,]*',train)]
assert counts==[92,26,204,62,7344,186]
def t1(slug,title,unit,ticks,i):
    return Panel(slug,title,unit,ticks,lbar(['训练集','验证集'],counts[i:i+2],(AQUA,PINK)),'report.md / 表 1 训练与验证','配准模型训练与验证使用不同的受试者。',0)
a=t1('participants','受试者','人',PCT,0)
b=t1('volumes','全脑体数据','份',cut(240),2)
c=t1('scouts','三片定位像','组',cut(8000),4)
table('T1_training','表 1　模型训练与验证','按受试者、影像和三片输入分别统计',[[a,b,c]],'同一个人可以有多份体数据，每份体数据可生成多组三片定位像。',section='T1')
# Table 2. Do not plot p-values as heights or mix percentage points and millimetres.
def comparison_clusters(slug,title,unit,ticks,items):
    bars=[];labels=[]
    for text,measure in items:
        m='B' if measure in ('pass','corner_rms_mm') else 'C'
        v=one(tests,measure=measure,left=m,right='A')
        tags=dict(p=v['p_holm'],p2=v['p_all_source'])
        bars.extend([Bar('A',v['right_mean'],AQUA,**tags),Bar(m,v['left_mean'],PINK,**tags)])
        delta=fmt(float(v['difference']),signed=True)
        lo,hi=[fmt(float(v[k])) for k in ('ci_low','ci_high')]
        labels.append(f'{text}  {m} − A\n{delta}  [{lo}, {hi}]')
    return Panel(slug,title,unit,ticks,bars,'report_v6/results.csv / right_mean, left_mean, difference, ci_low, ci_high, p_holm, p_all_source',
        '每组下方为均值差与 95% 区间。括号上方为两种范围的 Holm 校正 p 值。',clusters=labels,
        legend=(('参照 A',AQUA),('配准 B 或规划 C',PINK)),suffix='%' if unit=='%' else '')
p2mm=comparison_clusters('paired_mm','距离','mm',[0,5,10,15,20,25],[('角点偏差','corner_rms_mm'),('重摆位偏移','symmetric_offset_mm')])
p2pp=comparison_clusters('paired_pp','比例','%',PCT,[('切面达标率','pass'),('目标含量','band_rel_pct')])
table('T2_paired','表 2　配准与规划的配对比较','配准 58 人    ·    规划 10 人',[[p2mm,p2pp]],'括号上方为两种范围的 Holm 校正 p 值。下方为均值差与未校正的 95% 区间，距离差用毫米，比例差用百分点。',section='T2',width=1530,rowheights=[502])
# Table 3. Three repetitions of the same paper request; no significance test.
windows=read('paper_windows',H)
def tullo(a):
    return ordered(by(windows,id='TU-EN',arm=a,same_plane='1'),'trial',['1','2','3'])
tu=tullo('V1')
assert [r['strict'] for r in tu]==['1','0','1']
for a in ARMS[1:]:
    assert all(all(x[m]==y[m]for m in ['window','angle_deg','offset_mm','strict']) for x,y in zip(tu,tullo(a)))
def tu_panel(slug,title,metric,ticks,unit,lim):
    v=[Bar(t,x[metric],AQUA if x['strict']=='1'else PINK,sub='达标' if x['strict']=='1' else '未达标')for t,x in zip(('第一次','第二次','第三次'),tu)]
    return Panel(slug,title,unit,ticks,v,KB+'paper_windows.csv / TU-EN · TU_axial / '+metric,
                 'Tullo 等，图 3 轴位窗。虚线标出'+str(lim)+('°' if unit=='°'else ' mm')+'上限，三版结果一致。',suffix='°' if unit=='°'else '',line=lim)
t3a=tu_panel('tullo_angle','法向夹角','angle_deg',[0,1,2,3,4,5,6],'°',5)
t3b=tu_panel('tullo_offset','图窗中心到推荐面的垂距','offset_mm',[0,3,6,9,12],'mm',3)
table('T3_tullo','表 3　Tullo 论文图 3 的轴位窗','三次摆位，V1、V2、V3 结果一致',[[t3a,t3b]],'虚线标出 5° 和 3 mm 的判定上限。三次均提示复核，第一次和第三次中心达标。',section='09')
# Numeric comparisons that were previously text only.
calls=Counter(r['used_by_agent']for r in q)
assert calls=={'0':13,'1':27}
sr=Panel('routing','首轮语义处理','题',[0,5,10,15,20,25,30],lbar(('本地处理','调用 Sol'),[calls['0'],calls['1']],(AQUA,PINK)),FG+'questions.csv / used_by_agent','40 道中文语义题。三版 Agent 对每道题的判断均相同。',0)
prompts=[r for r in read('by_prompt',H) if r['arm']=='V3' and r['goal']!='STOP']
extra=sum(r['via']=='model' for r in prompts)
assert (len(prompts),extra)==(48,26)
sx=Panel('second_call','V3 检索后的二次调用','条',[0,5,10,15,20,25,30],lbar(('未二次调用','二次调用 Sol'),[len(prompts)-extra,extra],(AQUA,PINK)),KB+'by_prompt.csv / V3 · goal≠STOP · via=model','48 条应规划指令，26 条由 Sol 进一步选择协议。',0)
supp('S02_routing','Agent 在两个环节调用 Sol 的次数','语义测试 40 题    ·    协议测试 48 条应规划指令',[[sr,sx]],'左图统计首轮语义处理，右图统计检索版的二次调用。两组指令来自不同测试。',section='02')
def version_count(slug,title,field,maxn):
    return Panel(slug,title,'条',cut(maxn),vbar([x[field] for x in tot]),KB+'totals.csv / '+field,
                 '共 '+str(maxn)+' 条'+('应规划' if maxn==48 else '应暂停')+'指令。'+VER,0)
s31=version_count('produced','生成规划','produced',48)
s32=version_count('plane','切面类别正确','plane',48)
s33=version_count('strict','完整规划正确','strict',48)
s34=version_count('stop','正确暂停','stopped',12)
supp('S03_protocol_counts','协议测试的输出与正确数','48 条应规划指令，12 条应暂停指令',[[s31,s32],[s33,s34]],'同一任务的中英文指令一起置换，p 值经 Holm 校正。生成规划和正确暂停两项逐任务相同。',section='03',rowheights=[406,406])
# Use identical person order across the two metrics (unlike sorted registration effects).
people=sorted({x['person']for x in subjects},key=int)
def hipdiff(slug,title,metric,unit,ticks):
    bars=[]
    for i,id in enumerate(people):
        v1,v2,v3=[float(one(subjects,arm=m,person=id)[metric])for m in ARMS]
        assert v2==v3
        bars.append(Bar(str(i+1),v1-v2,TEAL if v1>=v2 else RUST,pid=id))
    n=sum(b.value>0 for b in bars)
    assert n==(18 if metric=='angle_deg'else 5)
    return Panel(slug,title,unit,ticks,bars,KB+'physical_subjects.csv / V1 − V2 · '+metric,'每柱一人，正值表示减小。V2 与 V3 的结果相同。',dense=True,
                 dense_leg=((f'减小  {n} 人',TEAL),)+(((f'增大  {18-n} 人',RUST),) if n<18 else ()))
s41=hipdiff('angle_delta','T2 夹角减小量','angle_deg','°',cut(20))
s42=hipdiff('offset_delta','海马质心垂距减小量','offset_mm','mm',[-1.2,-.8,-.4,0,.4,.8,1.2])
supp('S04_individual','海马定位的个体变化','Chu 7 T  ·  18 人，V1 − V2',[[s41],[s42]],'每柱一人。正值表示减小，负值表示增大。V2 与 V3 逐人相同，配对检验见图 4A、4B。',section='04',rowheights=[350,380])
# Registration flags and planning use, with their own denominators.
warn=by(reg,review='1')
silent=by(reg,review='0')
assert len(warn)==268 and len(silent)==122
passes=sum(int(r['pass']) for r in silent)
assert passes==104
s51=Panel('review','模型配准 B 的复核提示','次',[0,60,120,180,240,300],lbar(('提示复核','未提示复核'),[len(warn),len(silent)],(PINK,AQUA)),FG+'registration_qc.csv / review','共 390 次扰动，来自 58 名受试者。',0)
s52=Panel('silent_fail','未提示复核时的切面判定','次',cut(120),lbar(('达标','未达标'),[passes,len(silent)-passes],(AQUA,PINK)),FG+'registration_qc.csv / review=0, pass','共 122 次未提示复核，以全脑配准为参照。',0)
poses=read('physical_poses',H)
assert all(len(by(poses,arm=v))==54 and len(by(poses,arm=v,review='1'))==35 for v in ARMS)
s53=Panel('chu_review','海马实验的复核提示','次',cut(40),lbar(('提示复核','未提示复核'),[len(by(poses,arm='V1',review=i))for i in ('1','0')],(PINK,AQUA)),KB+'physical_poses.csv / review, V1=V2=V3','Chu 7 T，18 人共 54 次摆位。三版的复核提示相同。',0)
supp('S05_review','配准复核与切面达标','配准主测 390 次扰动    ·    海马实验 54 次摆位',[[s51,s52,s53]],'前两图为配准主测，未提示复核的 122 次中仍有 18 次未达标。右图为独立的海马实验。',width=1530,section='05')
used=sum(float(x['search_apply_pct'])==100 for x in by(plan,method='C'))
assert used==114
s61=Panel('search','规划场景','个',cut(200),lbar(('采纳局部搜索','保留迁移位置'),[used,300-used],(AQUA,PINK)),FG+'planning_qc.csv / method=C, search_apply_pct',digits=0)
supp('S06_search','规划 C 的局部搜索','UNC  ·  300 个场景',[[s61]],'共 114 个场景采纳了搜索结果，占 38%。',width=960,section='06')
s71=Panel('reduction','相对位置离散度 D 的降幅','%',PCT,[Bar(x['cohort'],-float(x['change_percent']),TEAL,sub=x['n']+' 人') for x in relative],FG+'relative.csv / −change_percent',digits=1,suffix='%')
supp('S07_reduction','跨人相对位置的一致性','Agent 与原始实采比较',[[s71]],'降幅为实采 D 减去 Agent 的 D，再除以实采 D。队列内配对检验见图 7A。',width=1020,section='07')
def cx(review):
    bars=[]
    for x in frames:
        n=int(x['n_people']);v=int(x['warning_n'])
        bars.append(Bar(x['cohort'],v if review else v/n*100,PINK,sub=f'{v} / {n} 人'))
    return bars
s81=Panel('warnings','触发复核的人数','人',cut(80),cx(True),FG+'frames.csv / warning_n','每个队列的总人数不同，分母为该队列的受试者数。',0)
s82=Panel('warning_rate','触发复核的比例','%',PCT,cx(False),FG+'frames.csv / warning_n ÷ n_people × 100','按各队列人数计算复核比例，双侧 Fisher 精确检验经 Holm 校正。',0,suffix='%')
supp('S08_warnings','跨人构图实验的复核提示','三个队列  ·  185 人',[[s81,s82]],'不同队列的样本量不同。右图用双侧 Fisher 精确检验比较复核比例，三项比较经 Holm 校正。',section='08')
# Paper replay. Repeated windows are descriptive only.
papers=read('papers',H)
def replay(slug,title,field,unit,ticks,note):
    vals=[sum(int(r[field]or 0)for r in by(papers,arm=v))for v in ARMS]
    return Panel(slug,title,unit,ticks,vbar(vals),KB+'papers.csv / '+field,note,0)
s91=replay('outputs','成功出图的请求','output','条',cut(12),'每版 12 条论文请求，含中文和英文各 6 条。')
s92=replay('matching','切面方向匹配的请求','correct_plane','条',cut(12),'每版 12 条论文请求。推荐方向与任一参考图窗一致即计为匹配。')
s93=replay('review','提示复核的扫描','review','套',cut(24),'每版 8 条出图请求，每条模拟 3 次摆位，共 24 套扫描。')
s94=replay('window_success','图窗中心达标','strict','次',[0,2,4,6,8,10],'按 5 篇论文整体置换，仅 Chu 有差异。81 次图窗比较含重复摆位。')
assert all(sum(int(r['compared'])for r in by(papers,arm=v))==81 for v in ARMS)
supp('S09_replay','论文请求的回放结果','6 篇论文，每版 12 条请求、24 套扫描、81 次图窗比较',[[s91,s92],[s93,s94]],'前三项逐篇相同。中心达标数按 5 篇有图窗的论文整体置换，仅 Chu 有差异。此项为探索性分析。',section='09',rowheights=[406,406])
chu=ordered(by(papers,id='CH-EN'),'arm',ARMS)
def ch(slug,title,u,t,field):
    return Panel(slug,title,u,t,vbar([x[field]for x in chu]),KB+'papers.csv / CH-EN · '+field,'Chu 英文请求，每版比较 24 次。每个图窗重复摆位 3 次。',suffix='°' if u=='°' else '')
s101=ch('chu_angle','法向夹角中位数','°',cut(24),'angle')
s102=ch('chu_offset','图窗中心垂距中位数','mm',cut(16),'offset')
supp('S10_chu','Chu 论文的英文请求','8 个图窗，每个图窗 3 次摆位',[[s101,s102]],'每版均有 24 次图窗比较。这里按图窗与摆位计算中位数，图 4 则按 18 名受试者计算均值。',section='09')
finish()
