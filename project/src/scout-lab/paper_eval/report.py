"""Produce one offline viewer and the identical printable ten-page illustrated report."""
from . import *
from .windows import PLOTS
from .media import srcurl,enc
from PIL import Image
from html import escape
import re, json, math,statistics
from collections import Counter
ST=read(OUT/'studies.json')
from . import contact
INTER=read(OUT/'intersections.json')
CH_ORIGINAL=ST[0]['excerpt']
q=read(WORK/'blind.json')[0]['request'].split()
ST[0]['excerpt']=' '.join(q[:9])+' … '+' '.join(q[-15:])
SM=read(OUT/'summary.json')
SS=read(OUT/'semantics.json')
TR=read(OUT/'trials.json')
WIN=read(OUT/'panels.json')
SC=read(OUT/'scores.json')
TT=read(OUT/'totals.json')
MED=read(WORK/'media.json')
AM=read(OUT/'anatomy_summary.json')
ZZ=read(OUT/'local_ncc.json')
PN=dict(axial="轴位",coronal="冠状位",sagittal="矢状位")
en=TT['EN'];zh=TT['ZH']
def one(rows,**kw):
    sel=[r for r in rows if all(r[k]==v for k,v in kw.items())]
    assert len(sel)==1,kw
    return sel[0]
def per(k,arm='EN'):return one(SM,id=k+'-'+arm)
def intent(k,arm='EN'):return one(SS,id=k+'-'+arm)
def ph(k):return one(ST,key=k)
def med(k,l):return one(AM,id=k,label=l)['median']
def score(a,c,t=1,arm='EN'):return one(SC,id=a+'-'+arm,window=c,trial=t)
def f(x,n=2):return ('%.*f'%(n,x))if x is not None else '—'
def url(s,u):return f'<a href="{escape(u)}">{escape(s)}</a>'
def ref(c):
    p=one(WIN,key=c)
    x,y,r,b=p['bbox'];w=r-x;h=b-y
    return f'<svg viewBox="0 0 {w} {h}" aria-label="{p["caption"]}"><svg width="{w}" height="{h}" overflow="hidden"><use href="#src-{p["study"]}" x="{-x}" y="{-y}"/></svg></svg>'
def badge(text,paint="green"):return f'<b class="{paint}">{text}</b>'
def header(i,meta,title,lead=''):
    return f'''<section class="page" id="p{i}"><div class="pmeta">{meta}<span>脑 MRI 自动规划　 /　验证 09　　 {i:02} / 10</span></div><h1>{title}</h1>'''+(f'<p class="plead">{lead}</p>'if lead else '')
def foot(t,z="课程模拟　 /　仅供研究"):
    return f'<div class="pfoot"><span>{t}</span><span>{z}</span></div></section>'
def assemble_comments():
    ch=per('CH');tu=per('TU');nf=per('NF','ZH')
    comment={
      'CH':f"角度中位数为 {ch['angle']:.2f}°，8 个参考窗的中心偏移中位数为 {ch['offset']:.2f} mm。补充核对中，双侧海马标注点在三次摆位都被完整覆盖。覆盖足够仍可能与论文层面不同。",
      'ED':"Sol 返回了全部三个脑回。GUI 优先规划双侧额上回冠状位。图 5a 展示左扣带回矢状位，未复现该图的展示重点。三个脑回的公开左侧边界点均落入整套层组。",
      'TU':f"三视图包含所有常规方向。对轴位图，法向夹角中位数为 {tu['angle']:.2f}°，中心偏移中位数为 {tu['offset']:.2f} mm。三次有两次中心达标，但局部视野只覆盖原窗约 {tu['stack_ratio']:.0f}%。",
      'UN':"本系统只做结构图像的模拟重采样。该研究希望开发图像合成方法，仅由这句话无法明确要复现哪一种对比度和哪一张展示图。",
    }
    stops={'UN-EN':'原文提到 T1 到 T2 合成，触发本机序列限制。没有提交 Sol，也没有产生个体扫描。',
      'UN-ZH':'模型将包含配对和影像合成的中文问题判为不支持。两份场强数据都保留为未出图。',
      'TH-ZH':'Sol 将识别核团边界的中文问题判为不支持。图谱能定位丘脑整体，当前模拟器无法单独分割各核团。',
      'NF-EN':'Sol 已返回全脑轴位。但提交时本地规则还需要明确的全脑关键词、具体结构或指定方向，原句未通过这一检查。'}
    comments={a+'-'+b:v for a,v in comment.items()for b in ('EN','ZH')}
    comments.update({'TH-EN':'英文输入选择了双侧丘脑轴位。整组覆盖公开左丘脑标签的 100%，方向与图 1a 冠状位不同。图 1b 也有轴位示意，但个体没有可靠对应。','TH-ZH':stops['TH-ZH'],
        'NF-EN':'去颅骨的英文定义未明确写出“全脑”。同一篇论文的中文结构观察问题能完成规划。两次结果保留在各自组内。',
        'NF-ZH':f"自动推荐的轴位离作者示范层较远，中心偏移中位数为 {nf['offset']:.2f} mm。整组仍然包含全脑掩膜的所有标注点。"})
    return comments,stops
CM,STOPS=assemble_comments()
def method():
    return '''<p><b>样本和输入。</b>在已有数据中寻找能追溯原始影像的论文。6 篇来自 6 个案例，含一个公开模板。7 份体数据对应 21 个可核对的图窗。研究目的来自引言性段落，包括 Background &amp; Summary 和 Data description。摘句去掉文献序号，必要时规范空格。界面出现省略号表示节选。模型接收完整句子。中文补充题还限定了结构观察任务，不能解释为单独的翻译效应。</p>
    <p><b>参考窗。</b>用作者提供的个体信息、标注、图像纹理与发布网格反查图窗；该拟合只用于评分。未纳入 Chu 图 1 未能反查的局部窗、Saranathan 图 1b、Chen 图 1b 重复对比图和 Leiden 下载版的图像占位框。21 窗中 8 窗来自同一个海马，不能作独立样本相加。</p>
    <p><b>模拟。</b>以论文对应体数据作为模拟扫描源。每次摆位各轴平移小于 10 mm，总旋转角小于 10°。只给配准 B 三幅过原点的定位像和像素几何。规划 C 只有通过局部检查才修改位置。整脑无局部目标时直接迁移。英文组 12 次均未采用局部修正，10 次提示配准复核。输出不是物理 GRE 信号仿真。方向来自实际图谱规划结果。</p>
    <p><b>切面。</b>按论文统计，只要最终方向落入可核对方位之一就记为方向有对应。三个方向齐全的论文没有方向区分力。若一律假定轴位，方向标签可匹配 3/6 篇，在仅一个可核对方向的三篇中为 0/3。这个静态对照只比较标签，不能代表已完成扫描的系统。</p>
    <p><b>位置。</b>撤销已知头动后计算两个平面法向的锐角。中心偏移是论文图窗几何中心至自动推荐面的垂距。中心达标要求同方向、夹角 ≤5°、偏移 ≤3 mm，且图窗中心投影位于扫描视野内。整窗达标还要求图窗像素投影至少 90% 在视野内，所有像素到推荐平面的均方根距离 ≤3 mm。阈值只用于本课程。只汇总同方向的偏移。</p>
    <p><b>定位与覆盖。</b>图窗覆盖率统计原图窗像素落在有限三维层组中的比例，包含原窗的背景。解剖标注覆盖率是另一项事后核对，评价标注体素中心落入层组的比例。最近层只按图窗中心的法向距离选取，仅作事后诊断。先封存推荐层再读取参考图评分，不根据相似度改选。</p>
    <p><b>图像比较。</b>灰度相关只用于同方向、对比度相同、且有效区域重叠足够的图窗。至少 60% 的有效像素在视野内，至少 250 个像素。只将已采集的推荐层投影回参考窗，禁止图像配准或择优选片。英文组无完整图窗满足灰度条件。沿用早期项目的 Tullo 丘脑局部窗进行补充核查，三次相关为 0.828、0.146、0.899，不能替代完整图窗结果。共用来源会抬高相关性。</p>
    <p><b>外推范围。</b>按能否找到来源图窗回顾性选文，部分数据曾用于先前实验。方向、覆盖、示例图相似性均不能直接衡量诊断价值。六篇不足以作泛化推断，未对重复摆位或切片作独立样本检验。</p>'''.replace('；该拟合','。该拟合')
def intro():
    rows=[
      ['海马亚区','Chu · 2025','冠状位','双侧海马 · 冠状位',badge('方向相同'),'斜度相差 21.97°，没有一窗达标'],
      ['丘脑核团','Saranathan · 2021','冠状位','双侧丘脑 · 轴位',badge('方向不同','rust'),'图 1b 轴位无法可靠对应个体'],
      ['脑回边界','Mikhael · 2019','矢状位','双侧额上回 · 冠状位',badge('方向不同','rust'),'原图展示三个研究目标中的扣带回'],
      ['基底节与丘脑','Tullo · 2018','三种方向','双侧丘脑 · 轴位',badge('方向相同'),'2/3 次中心达标，视野小于原窗'],
      ['配对全脑 MRI','Chen · 2023','三种方向','本地预检停止',badge('未出图','muted'),'原句提到 T1 到 T2 的影像合成'],
      ['全脑提取','Puccio · 2016','轴位、冠状位','本地语义检查停止',badge('未出图','muted'),'Sol 建议全脑轴位，GUI 未采纳']]
    p=header(1,'主测试　 /　论文英文原句','6 篇研究中 <em>4 篇出图</em>，2 篇选中了可核对的方向',
      '模型只收到研究目的。原文图号、影像窗口、目标方向和层号均不作为提示。')
    p+='<div class="pstat">'+''.join(f'<div><strong>{n}</strong><span>{s}</span></div>'for n,s in
        [('4/6','完成扫描'),('2/6','方向有对应'),('1/6','至少一次中心达标'),('0/6','至少一次整窗达标')])+'</div>'
    p+='<table class="ptable"><colgroup>'+''.join(f'<col style="width:{x}%">'for x in (19,15,22,13,31))+'</colgroup><thead><tr>'+''.join(f'<th>{s}</th>'for s in ['研究问题','可核对方向','最终结果','方向判断','主要发现'])+'</tr></thead><tbody>'
    for a,b,c,g,h,i in rows:p+=f'<tr><td>{a}　<small>{b.split(" · ")[1]}</small></td><td>{c}</td><td>{g}</td><td>{h}</td><td>{i}</td></tr>'
    p+='</tbody></table><div class="pnote"><strong>只有一个可核对方向的 3 篇中，1 篇命中。</strong>每份图像模拟 3 次摆位，英文组输出的 12 套层组中 10 套触发复核。图中方向相同仍可能有角度、位置或覆盖差异。</div>'
    return p+foot('6 篇论文　 /　7 份体数据　 /　21 个可核对窗口　 /　另有 6 道中文结构观察问题，单独计分')
HEAD={
'CH':'同为冠状位，海马切面的法向夹角中位数为 <em>21.97°</em>',
'TH':'Agent 选中丘脑，采用了<em>不同的观察方向</em>',
'ED':'三个研究目标里，Agent 与作者<em>优先展示的脑回不同</em>',
'TU':'丘脑中心有两次接近，<em>原窗大部分仍在视野外</em>',
'UN':'跨序列合成的研究目的<em>触发本地限制</em>',
'NF':'Sol 已建议全脑轴位，<em>GUI 在出图前停止</em>'}
# Use first available same-plane window in the order of the original figure.
CHOSEN=dict(CH='CH2c',TH='wm_co',ED='ed_sa',TU='TU_axial',UN='a3_ax',NF='NF_axial')
EXPLAIN={
 'CH':('8 个冠状窗，3 次摆位','同一角度下，不同前后位置的图窗到推荐面的距离不同。','单次图示使用首个参考窗 2c，不按相似程度挑选。'),
 'TH':('只评价能定位的图 1a','图 1b 也展示了轴位，无法可靠对应已下载个体。只能判断本例与图 1a 的切面不同。','白质抑制 MP-RAGE 属于特殊对比度。'),
 'ED':('额上回排在首位','模型还提到了缘上回和扣带回，最终只为第一个目标推荐一层。图 5a 是左扣带回双褶的示范。','差分图和原生 T1 只比较空间位置。'),
 'TU':('三次摆位的轴位比较','图 3 本身含三个方向。角度和视野大小更有区分度。','使用已经发布的高分辨率模板。'),
 'UN':('两种场强都未启动','引言谈的是由一种图像合成另一种图像。当前 GUI 只提供脑部结构模拟，不能由该原句完成相应任务。','保留在总输入数中，角度与偏移留空。'),
 'NF':('英文主测试未出图','英文句子说明要移除非脑组织。Sol 将它解释为全脑轴位，但本地检查没有确认明确目标。','本页只展示英文组，中文结果另列。')}
READOUT={
 'CH':('原图来自同一人的 7 T T2。只给模拟器原生 T1，未把作者勾画或 T2 送入模型。事后检查发现双侧海马标注点全部落在层组中。','中文题也选了海马冠状位，生成同一几何。常规冠状位没有复现论文所用的斜冠状方向。'),
 'TH':('事后核对显示三次层组都覆盖了全部公开的左丘脑标注点。该结果只证明包含丘脑整体，没有验证每个丘脑核是否可见。','中文问题要求辨认核团边界，Sol 判为不支持。英文与中文问题分别计分。'),
 'ED':('三次层组均覆盖左侧三个脑回的公开人工边界点。覆盖整脑可以兼顾多个目标，单张推荐图仍然需要明确优先级。','中文题也优先扫描额上回。三次推荐面均未与左缘上回的边界标注直接相交。'),
 'TU':('三次轴位的中心偏移依次为 0.82、10.16、1.29 mm。图示三类核团的标注体素有 88.4% 落入层组（中位数）。','中文题同样得到丘脑轴位。模型把尾状核列在最前，本地解析保留了明确提到的丘脑。'),
 'UN':('论文图 1a 比较同一个人的 3 T 和 7 T 影像，每个场强均给出三个方向。左侧仅示首个轴位窗，六个图窗全保留在验证集内。','中文结构题同时提及影像合成，Sol 也判为超出范围。没有改成指定切面的命令来替代。'),
 'NF':('作者用轴位和冠状位演示掩膜修正。125 人的两个方向各自独立检索，均指向同一人，来源相关分别为 0.983 和 0.977。','中文题明确要求全脑，生成了轴位层组。原图中心偏移中位数 48.74 mm，但脑掩膜的标注点全部落入层组。')}
def example(i,c):
    k=c['key'];s=per(k);w=CHOSEN[k];t=score(k,w);intent0=intent(k);a=MED.get(t['run']);r=one(WIN,key=w)
    p=header(i,c['name']+'　 /　'+c['area'],HEAD[k])
    cue="节选，实际输入完整句子"if "…" in c['excerpt']else"英文原句"
    p+=f'<div class="pinput"><div class="pecho">{escape(c["excerpt"])}</div><small>{c["heading"]}　第 {c["para"]} 段　 /　{cue}</small></div>'
    p+='<div class="pimages">'
    def fig(title,label,img,note,act=''):
        return f'<figure class="pimg"><div class="titleline {act}"><b>{title}</b><span>{label}</span></div><div class="black">{img}</div><figcaption>{note}</figcaption></figure>'
    p+=fig('论文原图',r['caption']+" · "+PN[r['plane']],ref(w),r['type']+'　 /　'+EXPLAIN[k][2])
    if a:
        p+=fig('原句自动推荐层',intent0['name']+" · "+PN[intent0['plane']],f'<img src="{a["previewPNG"]}">',f'第 1 次摆位　 /　第 {a["preview"]} 层，共 {a["n"]} 层　 /　'+('提示复核'if a['review']else'无复核提示'),'act')
    else:
        label='本地预检停止'if k=='UN'else'语义检查停止'
        hint='涉及本机不支持的 T2 相关任务。'if k=='UN'else'本地规则要求明确的全脑或具体解剖目标。'
        p+=fig('英文组输出','未扫描',f'<div class="no"><b>{label}</b>{hint}</div>','保留这次停止，不替换题目或使用其他扫描结果。','act')
    tit,ex,_=EXPLAIN[k]
    p+=f'<div class="pdetail"><h3>{tit}</h3>'
    if s['orientation_match']:
        nums=[('法向夹角中位数',f(s['angle'])+'°'),('中心偏移中位数',f(s['offset'])+' mm'),('原窗落入层组',f(s['stack_ratio'],1)+'%')]
    elif a:nums=[('首次摆位的法向夹角',f(t['angle_deg'])+'°'),('同向切面','0 / 3 次')]
    else:nums=[('语义模型','未调用' if k=='UN' else '全脑轴位'),('自动成图','0 / 3 次'if k=='NF'else '0 / 6 次')]
    for n,v in nums:p+=f'<div class="key">{n}<b>{v}</b></div>'
    p+=f'<p>{ex}</p></div></div>'
    p+=f'<div class="pdesc"><div><strong>定位与切面</strong>{READOUT[k][0]}</div><div><strong>补充测试　 /　中文结构观察问题</strong>{READOUT[k][1]}</div></div>'
    return p+foot(f'{url(c["doi"],c["url"])}　 /　{c["fig"]}　 /　原图裁示，CC BY 4.0',url('原论文图版',c['paper'])+'　 /　'+url('作者数据',c['data']))
def bar():
    p=header(9,'深入比较　 /　同一海马的八个位置','在同一套层组内，<em>推荐层与最近层是两个问题</em>',
      'Chu 图 2c 至 2j　 /　每根柱表示图窗中心到固定推荐层的垂距，取三次摆位中位数，单位为 mm。')
    p+='<div class="pstrip">'
    for j,refc in enumerate([x for x in WIN if x['study']=='CH']):
        samples=[score('CH',refc['key'],n)for n in [1,2,3]]
        v=statistics.median(r['offset_mm']for r in samples)
        alt=statistics.median(r['nearest_offset_mm']for r in samples)
        p+=f'''<div>{ref(refc['key'])}<div style="margin:6px 0 10px"><b>{refc['caption']}</b></div><div class="chbar"><span style="height:{v*6.1:.1f}px"></span><b>{v:.2f}</b></div>
        <div style="margin-top:8px;color:#007569">最近 {alt:.2f}</div></div>'''
    p+='</div><div class="pdesc" style="margin-top:20px"><div><strong>推荐层在查看论文图前确定</strong>三次均推荐第 27 层。八个图窗与三次摆位的偏移中位数为 11.64 mm。柱下方的数字是看过参考图后才可得到的最近层距离。</div><div><strong>距离接近仍可能倾斜</strong>即使某一层恰好穿过图窗中心，整组的角度也没有改变。三次夹角分别为 23.86°、20.26° 和 21.97°。</div></div>'
    return p+foot('Chu 等，2025，图 2c–j，CC BY 4.0。淡绿色表示中心偏移 ≤3 mm 的范围，不包括角度要求。','24 个图窗与摆位组合　 /　同一人')
def last():
    p=header(10,'方法与来源　 /　计分边界','如何解释<em>这六篇论文</em>的结果')
    blocks=[
      ('01　引言与验证集','每篇只取一句引言性原文。固定中文结构问题作对照。21 个图窗来自 7 份体数据，其中一个为公开模板。按能否回溯原图选文，部分个体曾用于其他实验。'),
      ('02　全自动模拟','按论文选择扫描源，每份体数据模拟 3 次摆位。各轴平移小于 10 mm，总旋转小于 10°。配准 B 只读过原点的三片。英文组 12 次均保留了图谱迁移，未触发 C 的局部修正。'),
      ('03　从选方向到整窗达标','方向相同、法向夹角 ≤5°、中心垂距 ≤3 mm 且中心投影在视野内，记为中心达标。整窗还需至少 90% 的像素在面内，距推荐面的均方根距离 ≤3 mm。均为课程阈值。'),
      ('04　保留失败与不确定性','只在同方向时汇总层位偏移。不用最近层代替推荐层，不把重复摆位当独立样本。英文组没有完整图窗符合预设灰度比较条件。中文组 4/6 出图，3/6 方向有对应。'),
    ]
    p+='<div class="pmethods">'+''.join(f'<div><h3>{h}</h3><p>{s}</p></div>'for h,s in blocks)+'</div>'
    p+='<h2>原文、图版和研究数据</h2><div class="article-refs">'
    for s in ST:
        p+=f'<div><b>{s["name"]}　·　{s["area"]}</b><br>{url(s["doi"],s["url"])}　 /　{url(s["fig"],s["paper"])}　 /　{url("数据",s["data"])}</div>'
    p+='</div><p class="pnote">若只猜轴位，标签即可对应 3/6 篇，在仅一个可核对方向的 3 篇中为 0/3。三个方向齐全的图版无法单独检验选向能力。样本量小，不据此推断临床有效性。</p>'
    return p+foot('图版在 CC BY 4.0 许可下按参考窗口展示。出版配图可能用于说明研究方法，并未定义唯一的理想扫描面。',url('CC BY 4.0','https://creativecommons.org/licenses/by/4.0/'))
def present_studyset():
    # The pre-inference archive is unchanged. Limit the viewport to the exact validated rectangle.
    raw=(OUT/'validation_set.html').read_text(encoding='utf8')
    def render(m):
        x,y,w,h,k=m.groups()
        return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="论文图窗"><svg width="{w}" height="{h}" overflow="hidden"><use x="-{x}" y="-{y}" href="#pic-{k}"/></svg></svg>'
    newer,n=re.subn(r'<svg viewBox="(\d+) (\d+) (\d+) (\d+)" role="img" aria-label="[^"]*"><use href="#pic-(\w+)"/></svg>',render,raw)
    assert n==21,n
    newer=newer.replace('figure svg{','figure>svg{').replace('.n4 svg{','.n4>figure>svg{').replace('.n1 svg{','.n1>figure>svg{')
    newer=newer.replace(CH_ORIGINAL,ST[0]['excerpt'])
    newer=newer.replace('完整题面可在本地 blind.json 中复核。','完整题面由实际输入文件保存，可按段落和校验值复核。')
    (PROJECT/'Atlas-MRI-paper-inputs.html').write_text(newer,encoding='utf8')
def main():
    assert (en['completed'],en['matched'],en['single_match'],en['review'],en['strict'],en['strict_window'])==(4,2,1,10,2,0)
    assert (zh['completed'],zh['matched'],zh['single_match'],zh['review'])==(4,3,1,8)
    assert [round(per('CH')[q],2) for q in ['angle','offset']]==[21.97,11.64]
    assert [round(per('TU')[q],2) for q in ['angle','offset']]==[4.72,1.29]
    assert [round(r['ncc'],3)for r in ZZ if r['id']=='TU-EN']==[.828,.146,.899]
    assert round(med('TU-EN','wholeROI'),1)==88.4
    assert not [r for r in SC if r['arm']=='EN' and r.get('NCC')!=None]
    present_studyset()
    pages=intro()+contact.page(header,foot,one,ref,CHOSEN,PN,ph,score,MED,WIN,INTER)+''.join(example(i,c)for i,c in enumerate(ST,3))+bar()+last()
    body=(D/'explore.html').read_text(encoding='utf8')
    defs=[]
    for k,p in PLOTS.items():
        with Image.open(p)as im:w,h=im.size
        defs.append(f'<image id="src-{k}" href="{srcurl(p)}" width="{w}" height="{h}"/>')
    raw=read(LAB/'scan_agent/masks.json')
    data=dict(studies=ST,summary=SM,semantics=SS,scores=SC,totals=TT,media=MED,cross=INTER,panels=WIN,comment=CM,stops=STOPS,
        names={k:v['name']for k,v in raw.items()},src={v['code']:v['series'] for v in read(WORK/'sources.json')})
    films=[]
    for h in sorted(set(x['film'] for x in MED.values())):
        films.append(f'<script type="application/octet-stream" id="film-{h}">{enc((WORK/"films"/(h+".gz")).read_bytes())}</script>')
    for k,v in dict(PCSS=(D/'print.css').read_text(encoding='utf8'),METHOD=method(),PAGES=pages,FIGURES=''.join(defs),
        SCRIPT=(D/'explore.js').read_text(encoding='utf8'),JSON=json.dumps(data,separators=(',',':'),ensure_ascii=False).replace('</','<\\/'),
        FILMS=''.join(films)).items():body=body.replace('__'+k+'__',v)
    WEB.write_text(body,encoding='utf8',newline='\n')
    print(WEB,round(WEB.stat().st_size/2**20,1),'MiB')
if __name__=='__main__':main()
