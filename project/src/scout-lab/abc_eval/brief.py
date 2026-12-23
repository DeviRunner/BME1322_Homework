"""Compact print edition. Numeric results and images come from the same locked measurements as the explorer."""
from . import HERE,ROOT,OUT,MAN,WORK,MODELS,load,save,sha,read,sign,verify_files
from .report import encode,reposition
from .render import media_root
from .plan_protocol import checked
import json,subprocess,tempfile,html,os,argparse
from pathlib import Path
import numpy as np
TITLE='Atlas MRI | 三片定位与切片规划评估'
DEST=HERE/'output/pdf'
STEM='Atlas-MRI-evaluation'
CSS=HERE/'viewer/brief.css'
REG=load(OUT/'registration/summary.json')
MAIN=REG['weighted']
PLAN=load(OUT/'planning/summary.json')
PAIR=load(OUT/'diagnostics/paired_plans.json')['moved']
RPT=load(OUT/'registration/repeatability.json')
PD=load(OUT/'diagnostics/locked_stacks.json')
DIA=load(OUT/'diagnostics/registration.json')
REF=load(OUT/'planning/references.json')
C=load(OUT/'checks.json')
M=['A','B','C']
COLORS=['#ffb958','#5bf1db','#adbfff']
def at(table,m,k):return table['methods'][m][k]['mean']
def rate(table,m,k='pass'):return f"{100*at(table,m,k):.1f}%"
def num(x,d=2):return f"{x:.{d}f}"
def sv(x,d=1):return f"{x:+.{d}f}"
def pct(x,d=1):return num(x,d)+'%'
def ci(x,scale=1,d=1):
    lo,hi=x['ci']
    return '['+sv(lo*scale,d)+', '+sv(hi*scale,d)+']'
def a(url,words):return f'<a href="{html.escape(url)}">{words}</a>'
def doi(k,words):return a('https://doi.org/'+k,words)
def headline(tag,title,lead):return f'<div class="kick">{tag}</div><h1>{title}</h1><p class="lead">{lead}</p>'
def h(title,n=''):return f'<h2>{title}'+(f'<span class="sub">{n}</span>' if n else '')+'</h2>'
def note(text,warn=False):return '<div class="note'+(' caution' if warn else '')+'">'+text+'</div>'
def cap(text):return f'<div class="caption">{text}</div>'
def table(head,rows,style='',highlight=()):
    assert all(len(r)==len(head) for r in rows)
    out=f'<table class="{style}"><thead><tr>'+''.join(f'<th>{s}</th>' for s in head)+'</tr></thead><tbody>'
    for i,r in enumerate(rows):
        out+=('<tr class="highlight">' if i in highlight else '<tr>')+''.join(f'<td>{s}</td>' for s in r)+'</tr>'
    return out+'</tbody></table>'
def img(src,label,small='',mask=None,svg=''):
    more=f'<img src="{mask}">' if mask else ''
    sub=f'<small>{small}</small>' if small else ''
    return f'<figure class="view"><div class="screen"><img src="{src}">{more}{svg}</div><figcaption>{label}{sub}</figcaption></figure>'
def marks(label,value,detail):
    return f'<div><b>{label}</b><strong>{value}</strong><small>{detail}</small></div>'
def panel(src,idx):
    image=src['rows'][2]
    G=np.asarray(src['frames'][idx])
    # analytic intersection of the finite AC-PC central layer with a scout plane
    x,y,p=G[:3,0],G[:3,1],G[:3,3]
    svg='<svg viewBox="0 0 161 161" xmlns="http://www.w3.org/2000/svg">'
    for m,color in zip(M,COLORS):
        g=image['methods'][m]['acpc']
        n=np.asarray(g['normal'])
        c=np.asarray(g['xyz'])
        a,b,d=n@x,n@y,n@(p-c)
        den=a*a+b*b
        if den<1e-9:continue
        u,v=80-a*(d+80*(a+b))/den,80-b*(d+80*(a+b))/den
        dx,dy=-b/np.sqrt(den),a/np.sqrt(den)
        low=-500;high=500
        for axis in ('u','v'):
            A=np.array(g[axis])
            r,s=A@(p-c+u*x+v*y),A@(dx*x+dy*y)
            if abs(s)<1e-9:
                if abs(r)>110:low=1;high=-1
                continue
            l,h0=sorted([(-110-r)/s,(110-r)/s])
            low=max(l,low);high=min(h0,high)
        if high<=low:continue
        dash='stroke-dasharray="4.2 2.3"' if m=='C' else ''
        line=f'x1="{u+dx*low+.5:.4f}" y1="{v+dy*low+.5:.4f}" x2="{u+dx*high+.5:.4f}" y2="{v+dy*high+.5:.4f}"'
        svg+=f'<line {line} stroke="#08121e" stroke-width="1.8" opacity=".7" {dash}/><line {line} stroke="{color}" stroke-width="1.05" {dash}/>'
    return svg+'</svg>'
def cover():
    x=load(media_root('registration')/'IXI086_T1.json')
    r=x['rows'][2];a0,b=[r['methods'][m] for m in 'AB']
    pts=MAIN["B-A"]["pass"]
    main=headline('01　/　核心发现','三张定位像能把 MRI 切片放准吗？',
       '在 58 名独立测试者中，预训练配准 B 比三片刚性基线 A 更接近全脑参照，重复摆位也更稳定。切片规划的结果取决于目标，最接近论文插图的层与包含最多目标组织的层可能不同。')
    main+='<div class="metric">'+marks('配准达标率提高',sv(pts['mean']*100)+' <i>个百分点</i>',
         f'{rate(MAIN,"A")} → {rate(MAIN,"B")}，按人等权')+marks('B 的重复定位偏差',num(at(RPT['repeat'],'B','corner_rms_mm'))+' <i>mm</i>',
         'FOV 角点差，A 为 20.69 mm')+marks('直接迁移距论文切面',num(at(PLAN['paper'],'A','paper_rms_mm'))+' <i>mm</i>',
         '8 个匹配面板，来自 3 人')+'</div>'
    main+=h('先看三片如何决定中心切面','IXI086 · 1.5T T1w · 第 3 次扰动')
    scouts=''.join(img(r['scout'][j],['横断定位像','冠状定位像','矢状定位像'][j],svg=panel(x,j)) for j in range(3))
    main+='<div class="dark"><div class="col3">'+scouts+'</div><div class="legend">'+''.join(
        f'<span><i style="background:{color}"></i>{title}</span>' for title,color in zip(('A　三片刚性','B　三片预训练','C　全脑参照'),COLORS))+'</div></div>'
    main+=cap(f'示例用于展示方法差异。三轴位移 ({r["tx_mm"]:.1f}, {r["ty_mm"]:.1f}, {r["tz_mm"]:.1f}) mm，总旋转 {r["move_deg"]:.2f}°。与全脑 C 的 AC-PC 中心面相比，A 的法向夹角为 {a0["angle_deg"]:.2f}°，B 为 {b["angle_deg"]:.2f}°。若交线在视野外，定位像上不显示该线。')
    main+=h('两项独立测试各回答一个问题')
    main+=table(['实验','A','B','C'],[
        ['配准 · 58 人','三片刚性基线','三片网络与精配准','全脑自动参照'],
        ['规划 · 22 人','直接迁移图谱','保持层组，重选一层','原三片搜索，必要时回退']],'left')
    main+='<p class="caption">规划实验的所有策略使用同一份配准 B。两个测试集在受试者层面与彼此、训练集和验证集隔离。切片来自公开三维源数据的数值重采样，未操作真实扫描设备。</p>'
    main+=note('<b>怎样使用这项结果</b>　若任务重视横向比较，优先保留固定图谱层组。若重视目标在单层附近的可见性，可比较搜索得到的候选层。应保留原计划供复核，尤其是在 7T 和训练未覆盖的对比度上。')
    return main
def forest():
    bands=[('weighted','主测试'),('reference_stable','C 稳定子集'),('1.5T','1.5T'),('3T','3T'),('7T','7T T1w'),('T1','全部 T1w'),('T2','T2w'),('PD','PDw'),('T1map','定量 T1 图')]
    W=680;yy=37;step=21
    height=yy+len(bands)*step+16
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}">']
    def line(x,y,u,v,color='#cbd8df',width=1):
        out.append(f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="{color}" stroke-width="{width}"/>')
    def text(x,y,s,anchor='start',color='#263f51',weight=400,size=12.5):
        out.append(f'<text x="{x}" y="{y}" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{s}</text>')
    xx=lambda x:262+(x+30)*2.98
    out.append('<rect width="680" height="28" fill="#edf3f5"/>')
    for x,w,k in [(7,'分组','start'),(130,'人','end'),(182,'A','end'),(237,'B','end'),(381,'B 减 A（百分点）','middle'),(666,'差值和 95% 区间','end')]:
        text(x,18,w,k,'#325063',600,11.7)
    out.append(f'<rect y="28" width="680" height="{step+1}" fill="#ebf7f4"/>')
    for t in [-20,0,20,40]:
        line(xx(t),28,xx(t),yy+len(bands)*step-12,'#8ba7b4' if not t else '#d8e1e5',1.25 if not t else .8)
        text(xx(t),height-6,str(t),'middle','#556e7b',400,10.8)
    for j,(key,title) in enumerate(bands):
        row=REG[key];d=row['B-A']['pass']
        y=yy+j*step
        col='#006c64' if d['mean']>=0 else '#a6500e'
        line(0,y+12,W,y+12,'#d7e2e6',.8)
        text(7,y+5,title,weight=600 if j==0 else 400)
        for x,v in [(130,str(row['people'])),(182,rate(row,'A')),(237,rate(row,'B'))]:text(x,y+5,v,'end')
        l,r=[xx(v*100) for v in d['ci']]
        line(l,y+1,r,y+1,col,1.8)
        for t in (l,r):line(t,y-2.3,t,y+4.3,col,1.1)
        out.append(f'<circle cx="{xx(d["mean"]*100)}" cy="{y+1}" r="4.3" fill="{col}" stroke="#fff" stroke-width="1"/>')
        text(666,y+5,sv(d['mean']*100)+'  '+ci(d,100),'end',col,600,12.1)
    return '<div class="figurebox">'+''.join(out)+'</svg></div>'
def registration():
    main=headline('02　/　配准','三片预训练改善了平均表现，优势随条件变化',
        '主测试共 130 份加权像、390 次扰动。达标要求 AC-PC 法向夹角不超过 5°，且沿全脑参照法向的绝对偏移不超过 3 mm。阈值用于课程内比较。')
    main+=h('相对全脑 C 的达标率','点为差值，线为按人配对的 95% 区间')+forest()
    main+=cap('按人等权，配对重抽样 5,000 次。定量 T1 图和 7T T1w 来自同一批 22 人，单独报告。1.5T、3T 有三种加权像，7T 主测只有 T1w。各行存在重叠。')
    main+=h('不同误差告诉我们什么','平均值 · 58 人')
    rows=[]
    for k,title in [('rot_deg','整个位姿的旋转差 (°)'),('angle_deg','AC-PC 法向夹角 (°)'),('normal_offset_mm','AC-PC 法向偏移 (mm)'),('corner_rms_mm','相对 C 的 FOV 角点差 (mm)'),('cc_pass','胼胝体基线达标率')]:
        mult=100 if k=='cc_pass' else 1;dec=1 if mult==100 else 2
        change=MAIN['B-A'][k]
        rows.append([title,*[rate(MAIN,m,k) if mult==100 else num(at(MAIN,m,k)) for m in 'AB'],
            sv(change['mean']*mult,dec)+(' 点' if mult==100 else ''),ci(change,mult,dec)])
    main+=table(['测量项','A','B','B 减 A','95% 区间'],rows,'dense')
    main+=cap('法向偏移差值的区间包含零。收紧至 3° 和 2 mm 后，A 为 44.3%，B 为 42.1%，差值区间同样跨零。')
    main+=h('用已知运动单独核对三种方法')
    main+=table(['方法','旋转恢复误差 (°)','原点位移误差 (mm)','重复摆位角点差 (mm)'],[
          [name,num(at(MAIN,m,'movement_deg')),num(at(MAIN,m,'movement_origin_mm')),num(at(RPT['repeat'],m,'corner_rms_mm'))] for m,name in zip(M,('A　三片刚性','B　三片预训练','C　全脑参照'))],'dense')
    main+=cap('相对运动由原头位和扰动后的估计值计算。重复摆位先撤销已知运动，再比较各次规划的 8 个同名角点间均方根距离。重复性好也可能有固定偏差。')
    main+=note('<b>全脑参照也有误差。</b> 390 次中 107 次触发 C 的多初值或运动恢复警告，主分析全部保留。在剩余 283 次中 A 为 66.5%，B 为 80.4%。C 不能替代独立专家标注。',True)
    return main

def papers():
    info=PLAN['paper'];post=PD['paper']
    main=headline('03　/　论文切片对照','直接迁移的推荐层最接近这组论文切面',
        '先从公开三维数据反查论文插图所在的受试者和层号，再把参考平面还原到原始坐标。共 8 个面板、3 位受试者、12 个面板与目标组合。以下仅描述这组示例。')
    main+=h('从论文图找到对应的实际切面','每组左为论文原图裁块，右为源影像匹配层')
    tiles=''
    for k,author in [('a3_co','Chen'),('wm_co','Saranathan'),('ed_sa','Mikhael')]:
        ref=REF[k];d=OUT/'paper_planes'
        tiles+=img(encode(d/(k+'_paper.png')),author,ref['figure'])
        tiles+=img(encode(d/(k+'_match.png')),ref['volume'].split('_')[0]+' · '+str(ref['plane']['index_0']),'相关 '+num(ref['best']['score'],3))
    main+='<div class="dark papers"><div class="col6">'+tiles+'</div></div>'
    main+=cap('面板依次为 3T 海马冠状位、7T 左丘脑冠状位和左扣带回矢状位。图中层号从 0 起算。显示窗随来源不同。Saranathan 图 1b 横断位的最高相关仅 0.634，与次名相差 0.008，未纳入。')
    main+=h('在目标区域比较推荐层与论文切面','每种策略 36 次扰动')
    main+=table(['规划策略','距离 (mm)','法向夹角','参考点落入 5 mm 窗','事后最近层 (mm)'],[
      [title,num(at(info,m,'paper_rms_mm')),num(at(info,m,'paper_angle_deg'))+'°',pct(at(info,m,'paper_5mm_pct')),num(at(post,m,'reachable_rms_mm'))]
      for title,m in zip(['A　直接迁移','B　重选层','C　三片搜索'],M)])
    main+=cap('将参考面前后 1 mm 内的目标点投影到该面，计算到推荐层的均方根距离。先合并一张面板的目标和姿态，再对每人各面板平均，最后按人等权。三种策略共享方向，夹角在设计上相同。')
    main+=h('同一例中，最接近论文的层未必包含最多目标','UNC10 · 3T · 第 2 次扰动')
    rows=load(media_root('planning')/'UNC10_3T.json')['rows']
    row=next(q for q in rows if q['task']=='hippocampus' and q['trial']==2)
    im=row['ref'];tiles=img(im['img'],'论文面重切','同一视野',im['mask'])
    for m in M:
        q=row['methods'][m];im=row['frames'][q['frame']]
        tiles+=img(im['img'],f'{m}　推荐第 {int(q["preview"])} 层',f'{q["paper_rms_mm"]:.2f} mm · {q["band_rel_pct"]:.1f}%',im['mask'])
    main+='<div class="dark planning"><div class="col4">'+tiles+'</div></div>'
    main+=cap('指令为“观察双侧海马，冠状位，只覆盖目标区，层厚 1 毫米”。黄色是作者的自动分割，仅用于评分。下方数字为距论文面的距离和 5 mm 相对含量。模型层号从 1 起算。图像来自同一份原始 T1 重切。')
    main+=note('<b>区分层组与推荐层。</b> 三种完整层组均覆盖了全部参考点。用论文答案逐层查找，平均最近距离约 0.97 mm。这是事后检查，模型选层时看不到参考图。')
    main+=cap('原始图像出处　'+doi('10.1038/s41597-023-02400-y','Chen 等 2023')+'　'+doi('10.1038/s41597-021-01062-y','Saranathan 等 2021')+'　'+doi('10.1038/sdata.2019.1','Mikhael 等 2019')+'。三图均按 '+a('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')+' 裁切和缩放。')
    return main
def targets():
    main=headline('04　/　目标覆盖与横向比较','三片搜索能增加目标含量，也可能降低一致性',
         '固定配准 B。规划 A 迁移预设层，规划 B 只改推荐层号，规划 C 在原三片上搜索并按可靠匹配平移。参考标注、实采切面与已知头动只在评分时使用。')
    main+=h('以推荐层为中心的 5 mm 内，能看到多少目标？')
    main+=table(['参考与任务','人','场景','A','B','C','C 减 A (百分点)','搜索采用率'],[
        [title,s['people'],s['scenarios'],*[pct(at(s,m,'band_rel_pct')) for m in M],sv(s['C-A']['band_rel_pct']['mean'],2),pct(at(s,'C','search_apply_pct'))]
          for k,title in [('UNC','配对 T1 自动分割'),('UNC/3T','　其中 3T'),('UNC/7T','　其中 7T'),('THA','7T 人工左丘脑'),('ED','1.5T 人工脑回边界')] for s in [PLAN[k]]],'dense',(0,))
    main+=cap('相对含量 = 推荐层前后 2.5 mm 且在层组与 FOV 内的标注点数 / 同一方向任意 5 mm 窗最多包含的标注点数。标注方式不同，分组报告。配对 3T 和 7T 均来自同一批 10 人，不能相加。')
    q=PD['UNC']['actions'];s=PLAN['UNC']
    main+=note(f'<b>搜索提高 {at(s,"C","band_rel_pct")-at(s,"A","band_rel_pct"):.2f} 个百分点</b>，按人配对 95% 区间为 {ci(s["C-A"]["band_rel_pct"],1,2)}。在 300 次任务中有 {q["search_applied"]} 次采用搜索，其中 {q["C"]["improved"]} 次提高、{q["C"]["worse"]} 次下降。另有 {q["no_support"]} 次可见交面不足、{q["other_rejection"]} 次匹配未通过，均保留原方案。')
    main+=h('换场强后，推荐位置仍然一致吗？','3T 与 7T · 10 人 · 150 对规划')
    main+=table(['策略','整组覆盖率','FOV 角点差 (mm)','层组中心差 (mm)','推荐层法向距离 (mm)'],[
      [name,pct(at(s,m,'coverage_pct'),2),num(at(PAIR,m,'corner_rms_mm')),num(at(PAIR,m,'center_mm')),num(at(PAIR,m,'symmetric_offset_mm'))]
      for name,m in zip(('A　直接迁移','B　重选层','C　三片搜索'),M)],'dense')
    main+=cap('整组覆盖率以全部标注点为分母。位置对照先撤销头动，再用作者的仿射矩阵把同人的 3T 规划映至 7T 空间。最后一列对中心差在两侧法向上的绝对投影取均值。映射误差和采集差异也会影响结果。')
    main+=f'<p class="caption">C 相对 A 的角点差增加 {PAIR["C-A"]["corner_rms_mm"]["mean"]:.2f} mm，95% 区间 {ci(PAIR["C-A"]["corner_rms_mm"],1,2)} mm。B 与 A 的 FOV 完全相同。</p>'
    pic=load(media_root('planning')/'HE01_s01.json')['acquired']
    r=PLAN['HE']
    main+='<div class="paired"><div>'+h('实际海马斜冠状扫描提供另一种参照')
    main+='<p>'+a('https://openneuro.org/datasets/ds005115','28andHe')+' 提供同一人 40 次实采 T2 层组。每次由配套 T1 模拟三片，保留原始头位。A、B、C 推荐层中心距实采中面的平均值依次为 '+ '、'.join(num(at(r,m,'actual_mid_offset_mm')) for m in M)+' mm。</p>'
    main+='<p>三种方案与实采层组的夹角均为 15.33°。实采方向垂直于海马长轴，当前规则采用通用冠状位。重选层不能纠正这项方向差异。实采中面也没有被标注为最佳观察层。</p></div>'
    main+=img(pic['img'],'实际 T2 · 第 1 次检查')+'</div>'
    main+=cap('实采层间距 2 mm。39 次为 41 层，第 2 次为 40 层，取两个中央层的中面。40 次记录仅代表 1 人。')
    rp=reposition()['UNC']
    d=rp['methods']['C-A']['symmetric_offset_mm']
    main+=note(f'<b>只改变头位时</b>　上述配对 T1 组在同一份影像上三次扰动，两两对照共 300 对。还原头动后，推荐层间距 A、B 均为 {num(at(rp,"A","symmetric_offset_mm"))} mm，C 为 {num(at(rp,"C","symmetric_offset_mm"))} mm。差值 95% 区间 {ci(d,1,2)} mm。')
    return main
def sources(code):
    main=headline(f'{code:02d}　/　方法与复现','评估如何隔离训练、预测与参考答案',
       '以受试者为拆分单位。同一人不同模态、扫描日期和模拟姿态留在同一组。对原始文件的 SHA-256 及公开受试者键做交叉检查，未发现重复。不同数据库的匿名编号无法保证全球唯一。')
    main+=h('入组与测试规模')
    main+=table(['集合','独立人数','定位源','三片组数','用途'],[
        ['训练','92','204','7,344','网络和外观模板'],
        ['验证','26','62','186','选轮次和优化设置'],
        ['配准主测试','58','130','520','390 次扰动，另有原姿态'],
        ['定量 T1 挑战','同上 22 人','22','88','单独评估'],
        ['规划测试','22','71','284','656 个任务与姿态组合']]+([['历史复核','60','60','240','人工标志，另列']] if code>=6 else [])+([['跨场强补充','11','99','792','两种原点，独立报告']] if code==7 else []),'dense')
    main+=cap('爱丁堡补充资料只取得 2 人的完整原图及人工轮廓，其余 8 人按完整性规则未纳入。论文配对、人工与自动标注、实采几何之间有重复病例，不能把各表人数相加。')
    main+=h('建模与测量')
    for title,text in [
     ('重新训练','原训练位移小于 0.95 mm、旋转约 1° 到 5°。新训练采用 T1w 92 份、T2w 和 PDw 各 56 份。12 人由人工 AFIDs 提供位姿监督，其余使用全脑自动配准和配对序列间的双向配准。'),
     ('三片采样','在 RAS+ 世界坐标绕原点施加刚体运动。每个平移分量绝对值小于 10 mm，合位移可超过 10 mm。随机轴总转角小于 10°。测试取三个等宽角度段各一次，另保留原头位。横断、冠状、矢状片均经原点，面内 1.5 mm、层厚 5 mm，每层七点平均并加噪。'),
     ('配准推理','A 在固定图谱上求六自由度刚性配准。B 用卷积网络估计位姿和对比度，再以学习到的模板精配准。C 用全脑强度图独立作多初值互信息配准。不能把全部提升单独归因于网络。'),
     ('防止泄漏','A、B 仅读取三片和坐标矩阵。先保存并校验全部预测，再用个体标注和参考图评分。从空目录复训，两次均选第 32 轮，导出权重校验值相同。')]:
        main+=f'<div class="refrow"><b>{title}</b><p>{text}</p></div>'
    main+=h('原始资料与复算入口')
    s1=[a('https://brain-development.org/ixi-dataset/','IXI 多中心'),doi('10.18112/openneuro.ds004470.v1.0.1','SNSX'),doi('10.18112/openneuro.ds000030.v1.0.0','UCLA CNP'),doi('10.18112/openneuro.ds001168.v1.0.1','Leipzig 7T')]
    s2=[doi('10.6084/m9.figshare.23706033.v2','Chen 配对数据'),doi('10.5281/zenodo.5044472','Saranathan 手工丘脑'),doi('10.7488/ds/2239','Edinburgh NIH10'),doi('10.18112/openneuro.ds005115.v1.2.0','28andHe')]
    main+='<p class="citations"><b>配准与训练　</b>'+'　·　'.join(s1)+'<br><b>规划与参考　</b>'+'　·　'.join(s2)+'</p>'
    main+=cap('IXI 项目 EPSRC GR/S21533/02，衍生影像遵循 CC BY-SA 3.0。图谱基准为 TemplateFlow MNI152NLin6Asym。全部参考链接、许可与复现命令见 abc_eval 目录内的 README.md。')
    main+='<div class="code">python rescore.py release/01-registration-test.zip --out check01<br>python rescore.py release/02-planning-test.zip --out check02'+('<br>python rescore.py release/05-cross-field-test.zip --out check05' if code==7 else '')+'</div>'
    main+=cap('只需要 Python 和 NumPy。独立脚本从压缩包内的原始几何与预测重算主要指标。复算配准和规划的最大差值均小于 0.000001。')
    return main

def build(with_field=False):
    checked()
    for file in [MAN/'registration_results.json',MAN/'planning_results.json',MAN/'repeatability.json',OUT/'diagnostics/evidence.json',
                 OUT/'diagnostics/reg_evidence.json',OUT/'diagnostics/paired_evidence.json',OUT/'paper_planes/display_audit.json']:
        verify_files(load(file)['files'])
    docs=[('结论与实验设计','cover',cover()),('头位配准','tight rigid',registration()),
         ('论文图像对照','tight',papers()),('标注与实采验证','tight',targets())]
    if (MAN/'manual_results.json').exists():
        from .manual_brief import retrospective
        docs.append(('人工标志回顾性核查','tight human',retrospective()))
    if with_field:
        assert len(docs)==5
        from .field_brief import extra
        docs.append(('跨场强补充实验','tight field',extra()))
    docs.append(('方法与资料','tight refs-page',sources(len(docs)+1)))
    htmlout='<!doctype html><html lang="zh-Hans"><meta charset="utf-8"><title>'+TITLE+'</title><style>'+read(CSS)+'</style><body>'
    for i,(label,cls,content) in enumerate(docs,1):
        htmlout+=f'<section class="page {cls}"><header><b>ATLAS MRI</b><span>BME1332　 /　 {label}</span></header><article>{content}</article><footer><span>离线模拟研究　 /　 仅用于课程评估，不用于临床处方</span><b>{i:02d}　/　{len(docs):02d}</b></footer></section>'
    htmlout+='</body></html>'
    DEST.mkdir(exist_ok=True,parents=True)
    f=DEST/(STEM+'.html')
    f.write_text(htmlout,encoding='utf-8')
    print('Prepared',f.name,len(docs),'pages',flush=True)
    return f
def print_local(source):
    chrome=next(p for p in (Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),
       Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')) if p.is_file())
    d=WORK/'tmp/pdfs';d.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=d,ignore_cleanup_errors=True) as td:
        result=Path(td)/'proof.pdf'
        cmd=[str(chrome),'--headless','--no-first-run','--no-default-browser-check','--disable-extensions','--disable-gpu',
           '--disable-background-networking','--disable-sync','--no-pdf-header-footer','--user-data-dir='+str(Path(td)/'profile'),
           '--print-to-pdf='+str(result),'--virtual-time-budget=5000',source.resolve().as_uri()]
        cp=subprocess.run(cmd,timeout=100,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if cp.returncode or not result.exists():raise RuntimeError(str(cp.returncode)+' '+str(cp.stderr[-340:]))
        out=source.with_suffix('.pdf')
        result.replace(out)
    print('PDF',out,out.stat().st_size,sha(out))
    extra_files=[HERE/'field_brief.py',MAN/'field_results.json'] if '跨场强补充实验' in read(source) else []
    if '人工标志回顾性核查' in read(source):extra_files.extend([HERE/'manual_brief.py',MAN/'manual_results.json'])
    save(OUT/'brief.json',dict(files=sign([source,out,Path(__file__),CSS,*extra_files])))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--field',action='store_true');p.add_argument('--pdf',action='store_true')
    args=p.parse_args()
    src=build(args.field)
    if args.pdf:print_local(src)
