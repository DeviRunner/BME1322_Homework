"""Build a self-contained HTML report and two vector figures from the sealed tables."""
from pathlib import Path
from html import escape as e
import json,base64,collections
from .capture import LAB,PROJECT,OUT,HERE,read,sha
from .score import csvrows
from .run import ARMS
from scan_agent.protocols import CATALOG,RECORDS
DOC=PROJECT/'Atlas-MRI-protocol-guides.html'
FIG=PROJECT/'figures/protocol_guides'
FIG.mkdir(exist_ok=True,parents=True)
COLS=['#71859d','#2067ac','#008475']
INK='#102f45'
GREY='#526c80'
RULE='#d9e4eb'
S=read(OUT/'summary.json')
ROWS=csvrows(OUT/'by_prompt.csv')
REAL=read(OUT/'physical.json')
PAPERS=csvrows(OUT/'papers.csv')
PUB=csvrows(PROJECT/'results/paper_agent/validation_set.csv')
TAGS={'hip-cross':'海马短轴','hip-long':'海马长轴','routine':'常规与厂商协议','profile':'中线及侧面轮廓','override':'保留用户指定条件','stop':'应当停止'}
BASES={'perpendicular':'垂直长轴','parallel':'沿长轴','acpc':'AC–PC','callosal':'胼胝体前后缘','stem':'脑干走行','midline':'大脑纵裂','-':'停止'}
def fmtp(p):return f'{p:.4f}' if p<1 else '1.0000'
def tag(x,y,s,px=20,fill=INK,wt=400,anchor='start'):
    return f'<text x="{x}" y="{y}" font-size="{px}" font-weight="{wt}" fill="{fill}" text-anchor="{anchor}">{e(str(s))}</text>'
def ln(x,y,x2,y2,c=RULE,w=1):
    return f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{w}"/>'
def rect(x,y,w,h,c,r=0):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}" rx="{r}"/>'
def circ(x,y,r,c):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>'
def svg(content,w,h,title):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{e(title)}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Segoe UI, Microsoft YaHei, sans-serif"><title>{e(title)}</title>{rect(0,0,w,h,'#ffffff')}{content}</svg>"""
def chart():
    title='专业知识改善了定位基线选择，检索相对固定规则的增益尚不确定'
    a=tag(34,46,title,31,INK,700)+tag(34,84,'24 个可执行任务，每个任务各有一条中文和英文指令。三个版本共用首轮 Sol 回复、图谱和规划后端。',20,GREY)
    a+=ln(34,108,1226,108)+tag(34,152,'完整规划正确率',25,INK,700)+tag(676,152,'相对提升与 95% 区间',25,INK,700)+ln(634,132,634,442)
    for i in range(5):
        x=191+83*i
        a+=ln(x,184,x,399)+tag(x,425,f'{i*25}%',17,GREY,400,'middle')
    for i in range(6):
        x=844+52*i
        a+=ln(x,184,x,399,'#93aaba' if not i else RULE,2 if not i else 1)+tag(x,425,str(i*10),17,GREY,400,'middle')
    for i,r in enumerate(S['totals']):
        y=216+i*75
        a+=tag(34,y+7,['V1  原始规划','V2  固定规则','V3  知识库检索'][i],20,INK,600)
        x=191;v=r['exact_pct']
        a+=rect(x,y-19,v*3.32,38,COLS[i],4)
        a+=tag(x+v*3.32-10,y+7,str(r['strict'])+'/48',18,'white',700,'end')
        a+=tag(604,y+7,f'{v:.1f}%',21,COLS[i],700,'end')
    for i,j in enumerate((0,1,2)):
        r=S['comparisons'][j];y=216+75*i
        c=COLS[1 if i==0 else 2]
        a+=tag(676,y-1,r['method']+' − '+r['reference'],20,INK,600)
        a+=tag(676,y+23,'p = '+fmtp(r['p_holm']),17,GREY)
        left=844+r['lo']*5.2;right=844+r['hi']*5.2;x=844+r['change_pp']*5.2
        a+=ln(left,y,right,y,c,4)+ln(left,y-8,left,y+8,c,2.5)+ln(right,y-8,right,y+8,c,2.5)+circ(x,y,8,c)
        a+=tag(1218,y+6,f"+{r['change_pp']:.1f}",22,c,700,'end')
    a+=tag(1218,425,'百分点',17,GREY,400,'end')+ln(34,451,1226,451)
    a+=tag(34,490,'按任务进行配对重抽样与双侧精确置换检验。p 值经 Holm 校正。强制停止的 12 条对照另行统计。',19,GREY)
    a+=tag(34,522,'正确须同时匹配目标、侧别、切面、可接受基线及指定层厚。检索多答对的两条指令来自同一个任务。',19,GREY)
    return svg(a,1260,550,title)

def physical():
    rows=csvrows(OUT/'physical_subjects.csv')
    values=[[r for r in rows if r['arm']==arm]for arm in ARMS]
    assert all(x['angle_deg']==y['angle_deg'] and x['offset_mm']==y['offset_mm'] for x,y in zip(values[1],values[2]))
    a=tag(27,40,'18 人的方向误差均减小，推荐层更靠近质心的有 5 人',30,INK,700)
    a+=tag(27,76,'同一条海马研究问题，每人三次摆位取均值。V2 与 V3 在所有摆位均选择相同的斜冠状位。',20,GREY)
    a+=ln(27,99,1232,99)
    a+=tag(27,139,'与实采 T2 层面的夹角',23,INK,700)+tag(643,139,'推荐层至双侧海马质心的平均垂距',23,INK,700)
    a+=circ(37,176,6,COLS[0])+tag(53,182,'V1 原始规划',18,GREY)+circ(208,176,6,COLS[2])+tag(223,182,'V2、V3 知识指导',18,GREY)
    a+=tag(643,182,'每行对应同一人，数值越小表示几何偏差越小。',18,GREY)
    for j,(metric,base,ticks,unit) in enumerate([('angle_deg',45,range(0,26,5),'°'),('offset_mm',664,range(0,17,4),' mm')]):
        v=[[float(r[metric]) for r in g] for g in values]
        maxx=max([*v[0],*v[1]])
        if maxx>max(ticks):ticks=range(0,int(maxx+5),4)
        scale=510/max(ticks)
        for x in ticks:
            u=base+x*scale
            a+=ln(u,202,u,560)+tag(u,586,str(x)+unit,16,GREY,400,'middle')
        for i,(l,r) in enumerate(zip(v[0],v[1])):
            y=216+19.5*i
            a+=ln(base+scale*l,y,base+scale*r,y,'#9fbbc7',2.5)+circ(base+scale*l,y,4.7,COLS[0])+circ(base+scale*r,y,5.1,COLS[2])
        a+=tag(base,633,('17.50° → 4.30°     ·     18 / 18 人减小' if not j else '8.11 mm → 8.39 mm     ·     5 / 18 人减小'),21,INK,700)
    return svg(a,1260,661,'海马切面方向和推荐层位置的逐人配对比较')

def link(url,label):
    return f'<a href="{e(url)}" rel="noreferrer noopener" target="_blank">{e(label)}</a>'
def guide(k,loc):
    s=CATALOG['sources'][k]
    return link(s['url'],s['title']+' · '+loc)
def start(label,n):
    return f'<section class="sheet" id="s{n}"><div class="line"><b>ATLAS MRI　 /　{label}</b><span>协议知识库　·　1.0</span></div>'
def end(n):
    return f'<footer><span>脑 MRI 规划智能体　 /　教学模拟与回顾性评估</span><b>0{n}　/　03</b></footer></section>'
def table(names,rows,cls=''):
    return '<div class="tablewrap"><table class="'+cls+'"><thead><tr>'+''.join('<th>'+str(h)+'</th>' for h in names)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(t)+'</td>' for t in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def img(data,kind='svg+xml'):
    return 'data:image/'+kind+';base64,'+base64.b64encode(data).decode('ascii')
def sheet1():
    out=start('三种方法的配对比较',1)
    out+='<h1>定位知识能帮助模型选对基线吗？</h1><p class="lead">固定规则把 48 条指令中的正确数从 <b>29 提到 43</b>。检索版答对 45 条，多出的两条是同一个海马长轴任务的中英文表述。</p>'
    out+='<p>三版共用 GPT-6.2 Sol 的首轮判断。V1 沿用原有基线。V2 按脑区和关键词选协议。V3 在本机检索最多四个候选，遇到多个适用协议时再由 Sol 选择，允许保留原方案。</p>'
    out+='<img class="graph" alt="三版规划准确率与配对差异" src="'+img(chart().encode())+'">'
    out+='<h2>提升出现在哪些任务</h2>'
    out+=table(['任务','条数','V1 原始规划','V2 固定规则','V3 知识库检索'],
               [[TAGS[r['family']],r['n'],r['V1'],r['V2'],r['V3']] for r in S['subgroups'][:-1]]+
               [['正确总数',48,*[v['strict']for v in S['totals']]]],'summary')
    out+='<p>只看切面大类，三版分别为 <b>44、45、45 / 48</b>。增益主要来自同一切面内的倾角和基线选择。剔除全部海马任务后，三版分别为 21、25、25 / 26，新增答对的四条均涉及西门子常规轴位。</p>'
    out+='<div class="note"><b>怎样解读结果</b>　固定规则与检索均优于原版。检索相对固定规则增加 4.17 个百分点，配对区间为 0 至 12.50，校正后 p = 1.0000。现有样本无法区分两种知识方案的总体效果。</div>'
    out+='<p class="small">这是按指南编写的探索性测试。24 个任务中 11 个以海马为目标，知识条目与题目由同一方整理。答案在调用模型前锁定，未经过独立技师盲评。结果不能外推到所有脑区或实际设备。</p>'
    return out+end(1)
def sheet2():
    out=start('切面与位置',2)
    out+='<h1>方向更接近实采，位置没有改善</h1><p class="lead">将同一篇海马研究的英文问题交给三个版本，分别在 18 人 × 3 次摆位中回放。每对方案使用相同的原点三片、B 配准矩阵和 C 规划后端。</p>'
    out+='<img class="graph" alt="18 人逐一对照" src="'+img(physical().encode())+'">'
    measures=[('angle_deg','与实采 T2 夹角','°'),('pca_deg','法向与分割长轴夹角','°'),('offset_mm','质心至推荐层的垂距',' mm'),('coverage_pct','海马分割体素覆盖率','%')]
    v=[]
    for code,name,unit in measures:
        lines=[z for z in REAL['summary']if z['metric']==code]
        q=lines[1]
        delta=f"{q['delta_v1']:+.2f} [{q['lo']:+.2f}, {q['hi']:+.2f}]"
        v.append([name,*[f"{x['mean']:.2f}"+unit for x in lines],delta])
    out+=table(['人均指标','V1','V2','V3','V2 或 V3 减 V1 [95% 区间]'],v,'geometry')
    out+='<p class="small">覆盖率差值用百分点表示。先将三次摆位按人平均，再按人重抽样 20,000 次。图像层面取自所发布的 7 T T2 网格，经已有的同人配准映射至 T1。分割以左右海马分别计算三维主轴和质心，排除内嗅皮层。两项参照都不等于唯一的临床最优方案。</p>'
    out+='<div class="note"><b>为什么两版得到相同结果</b>　V2 和 V3 都选择了垂直海马长轴的斜冠状位。同一摆位下两个版本的显示像素完全相同，54 组均如此。V1 是沿脑干的常规冠状位。基线变化后，程序会重算视野、层数与推荐层。</div>'
    out+='<p><b>什么时候会选到不同的基线？</b>　用户要求尽量在同一轴面上看清海马的头、体和尾时，V2 仍沿用 AC–PC。V3 将这一描述匹配到海马纵向观察，选择平行海马长轴的斜轴位。这个任务在本次试验中只评分了语义和规划参数。</p>'
    out+='<p class="small">同一批受试者已用于先前的手动规则试验。本次检查自动选择能否复现几何效果。54 次摆位有 35 次产生配准复核提示，全部保留。所用数据来自 '+link('https://www.nature.com/articles/s41597-025-04586-9','Chu 等，2025')+'，排除此前作为示例的 10、12 号。</p>'
    return out+end(2)
def sheet3():
    out=start('论文回放与判断边界',3)
    out+='<h1>加入知识后，哪些问题仍未解决？</h1><p class="lead">六篇论文各取英文研究语句与中文改述。三个版本均有 8 / 12 条生成扫描，5 / 12 条与至少一个相应论文图窗的切面类别一致。</p>'
    out+='<div class="films">'
    for arm,tagline in [('V1','V1　常规冠状位'),('V2','V2 与 V3　海马斜冠状位')]:
        im=img((HERE/'work/publications'/(arm+'.png')).read_bytes(),'png')
        out+='<figure><img src="'+im+'" alt="'+tagline+'"><figcaption>'+tagline+'</figcaption></figure>'
    out+='</div><p class="small">同一受试者、同一摆位的模拟 T1 推荐层，采用原始显示窗，无人工重选层。图源为 '+link('https://www.nature.com/articles/s41597-025-04586-9','Chu 等人的 7 T 数据')+'，12 号受试者、第一次摆位。此人未进入第 2 页的 18 人统计。</p>'
    out+='<p>海马示例与论文图窗的夹角中位数由 <b>21.97° 降至 5.16°</b>，中心垂距由 11.64 变为 12.00 mm。其余五篇的规划未变。对有输出的 81 次图窗比较，三个版本分别有 4、8、8 次满足同类切面、夹角 ≤ 5°、中心垂距 ≤ 3 mm 且中心在视野内。多图窗、摆位和双语结果相关，只作描述。论文排版和裁剪也会影响比较。</p>'
    out+='<h2>把语义、协议和成像分开看</h2>'
    out+='<p><b>原语义任务。</b> 沿用既有 40 条四分类测试，三个版本都答对 30 条，宏 F1 均为 0.7614。这套测试没有冠状位或基线标签。12 条新增的撤销、冲突、超出范围等指令，三版均全部停止。</p>'
    out+='<p><b>失败位置。</b> 48 条规划题有 3 条没进入知识库。两条被旧层厚解析拦截，一条英文海马亚区问题被首轮模型拒绝。检索版在剩余 45 条中均找到可接受基线，26 条需要模型进行第二轮选择。候选覆盖率不等于端到端成功率。</p>'
    out+='<p><b>运行成本。</b> 新增首轮 46 次，旧题和论文读取已有回复。检索版跨三套任务另调用 41 次，中位耗时约 7.8 秒。共 87 次已完成请求，输入 102,324、输出 2,148 tokens。临时连接失败仅重试尚未取得回复的请求。</p>'
    out+='<p class="small"><b>统计设计。</b> 以 24 个任务为单位做双侧配对标签交换，按任务重抽样 20,000 次取百分位区间，并对三次检验作 Holm 校正。固定规则与检索版均用相同的协议目录，检索版增加候选排序和第二次受限模型选择，未单独分离两种作用。未向模型或检索库提供测试论文图窗、答案、人工分割或个体坐标。</p>'
    out+='<p class="small"><b>主要定位资料。</b> '+ '　'.join(guide(*v) for v in [('ui','第 5、9–10 页'),('si','图 1–3'),('cma','颅脑（一）（三）'),('uiv','第 5–6 页'),('siv','第 1 页')])+'</p>'
    return out+end(3)

def appendix():
    buf='<section class="sheet appendix" id="detail"><div class="line"><b>逐条核对</b><span>交互附录</span></div><h1>查看 60 条新指令的实际决定</h1>'
    buf+='<p>选择筛选条件，展开指令即可查看每个版本使用的目标、侧别、基线和层厚。停止任务单独计分。</p>'
    groups=[(k,[r for r in ROWS if r['id']==k]) for k in dict.fromkeys(r['id']for r in ROWS)]
    buf+='<div class="filters"><input id="query" type="search" placeholder="搜索问题或脑区" aria-label="搜索指令"><select id="status" aria-label="筛选版本差异">'+''.join(f'<option value="{k}">{s}</option>'for k,s in [
        ('all','所有结果'),('diff','知识版修正原方案'),('only','仅检索版答对'),('failure','检索版未完成'),('stop','应当停止')])+'</select></div><p class="small" id="count" role="status"></p><div id="items">'
    for k,g in groups:
        z=g[0]
        assert [v['arm'] for v in g]==list(ARMS)
        labels=[v['correct']=='1' for v in g]
        states=['all']
        if z['goal']=='STOP':states.append('stop')
        if not labels[0] and any(labels[1:]):states.append('diff')
        if labels==[False,False,True]:states.append('only')
        if not labels[2]:states.append('failure')
        goal='停止' if z['goal']=='STOP' else z['goal']+' · '+z['sides']+' · '+' 或 '.join(BASES[v] for v in z['allowed'].split('|'))+(' · '+z['thickness']+' mm' if z['thickness']!='-' else '')
        buf+=f'<details data-status="{" ".join(states)}"><summary><span>{e(k)}</span><b>{e(z["question"])}</b><i>'+''.join('<small class="'+('ok' if ok else 'no')+'">'+a+(' ✓' if ok else ' ×')+'</small>' for a,ok in zip(ARMS,labels))+'</i></summary>'
        buf+='<div class="record"><b>预设答案　</b>'+e(goal)
        for v in g:
            pick=' · '.join([v['target'],v['side'],BASES.get(v['basis'],v['basis']),v['mm']+' mm']) if v['produced']=='1' else '已停止'
            meta=RECORDS.get(v['protocol'],{}).get('title','')
            if v['via']=='model':meta+='（模型选择）'
            buf+='<p><b>'+v['arm']+'</b>　'+e(pick)+'　'+e(meta)
            if v['reason']:buf+='　'+e(v['reason'])
            buf+='</p>'
        buf+='</div></details>'
    buf+='</div><h2>论文回放索引</h2><p class="small">论文研究语句和图窗沿用既有实验。三版的输出状态和切面类别相同，海马组的定位基线发生变化。</p>'
    def paper(key):
        r=next(v for v in PAPERS if v['id']==key and v['arm']=='V3')
        if r['output']=='0':return '停止'
        return {'axial':'轴位','sagittal':'矢状位','coronal':'冠状位'}[r['plane']]+(' · 匹配' if r['correct_plane']=='1' else ' · 未匹配')
    buf+=table(['论文','观察任务','英文问题','中文问题'],[[link('https://doi.org/'+z['doi'],z['name']),z['area'],paper(z['key']+'-EN'),paper(z['key']+'-ZH')]for z in PUB])
    buf+='<h2>定位知识库</h2><p class="small">收录 10 条可执行定位协议和 8 条只供复核或查阅的说明。展开条目可查看出处。模拟器不会下发设备指令。</p>'
    for c in CATALOG['protocols']:
        body='　'.join( link(CATALOG['sources'][r['source']]['url']+('#page='+str(r['page']) if 'page' in r else ''),
                        CATALOG['sources'][r['source']]['title']+' · '+r['location']) for r in c['refs'])
        buf+='<details class="rule"><summary><span>'+('参考' if c['basis']=='none' else '规划')+'</span><b>'+e(c['title'])+'</b></summary><div class="record">'+e(c['when'])+'<p>'+e(c['guide'])+'</p><p>'+e(c['coverage'])+' '+e(c['limit'])+'</p>'+body+'</div></details>'
    return buf+'</section>'
def main():
    (FIG/'comparison.svg').write_text(chart(),encoding='utf8')
    (FIG/'anatomy.svg').write_text(physical(),encoding='utf8')
    template=(HERE/'template.html').read_text('utf8')
    DOC.write_text(template.replace('<!--REPORT-->',sheet1()+sheet2()+sheet3()+appendix()),encoding='utf8')
    print(DOC)
if __name__=='__main__':main()
