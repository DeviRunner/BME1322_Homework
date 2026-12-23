"""Data-driven SVG report figures, independent of the application and the API."""
import csv,math,json,html,base64
from pathlib import Path
from xml.etree import ElementTree as ET
from recompute import D,read,cohort,dist
import numpy as np
from PIL import Image
FIG=D.parents[1]/'figures'/'report_v6'
FIG.mkdir(exist_ok=True,parents=True)
E=D/'evidence'
INK='#16364B';MUT='#496275';GRAY='#8096A7';GRID='#D2DFE5';BG='#EFF7F5'
TEAL='#00776A';BLUE='#396D9B';RUST='#A84424';WHITE='white';POINT='#8C5798'
def file_data(p):
    mt='jpeg' if p.suffix=='.jpg' else 'png'
    return 'data:image/'+mt+';base64,'+base64.b64encode(p.read_bytes()).decode('ascii')
def pick(file,**kw):
    q,=[r for r in read(file)if all(r[k]==v for k,v in kw.items())]
    return q
def pc(x):
    return '<0.0001'if float(x)<1e-4 else f"{float(x):.4f}"
class Canvas:
    def __init__(self,h,slug,title):
        self.name=slug
        self.content=[f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{html.escape(title)}" viewBox="0 0 1280 {h}" width="1280" height="{h}" style="font-family:Microsoft YaHei, sans-serif;font-variant-numeric:tabular-nums"><title>{html.escape(title)}</title>']
        self.box(0,0,1280,h,WHITE)
    def add(self,s):self.content.append(s)
    def box(self,x,y,w,h,c,rad=0):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rad}" fill="{c}"/>')
    def t(self,x,y,txt,s=25,c=INK,b=400,a='start'):
        self.add(f'<text x="{x}" y="{y}" font-size="{s}" fill="{c}" font-weight="{b}" text-anchor="{a}">{html.escape(str(txt))}</text>')
    def dot(self,x,y,r,col,opacity=1,edge='none',sw=0):
        self.add(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{col}" opacity="{opacity}" stroke="{edge}" stroke-width="{sw}"/>')
    def line(self,x,y,x2,y2,c=GRID,w=2,ds=''):
        attr=f' stroke-dasharray="{ds}"'if ds else ''
        self.add(f'<line x1="{x}" x2="{x2}" y1="{y}" y2="{y2}" stroke="{c}" stroke-width="{w}"{attr}/>')
    def image(self,img,x,y,w,h):
        self.add(f'<image width="{w}" height="{h}" x="{x}" y="{y}" preserveAspectRatio="none" href="{file_data(img)}"/>')
    def bars(self,left,right,ticks,h,rows,ms,values,col):
        scale=lambda v:left+(right-left)*float(v)/ticks[-1]
        for tick in ticks:
            x=scale(tick);self.line(x,87,x,h,GRID,1.7);self.t(x,74,str(tick),22,MUT,400,'middle')
        for y,m in zip(rows,ms):
            if m is None:continue
            a,lo,hi=values(m)
            x0,x1,x2=map(scale,(lo,hi,a))
            self.box(left,y-14,x2-left,28,col[m])
            self.line(x0,y,x1,y,INK,3.4)
            for x in [x0,x1]:self.line(x,y-10,x,y+10,INK,3.4)
            self.t(right+115,y+9,f'{a:.2f}',27,TEAL if col[m]==TEAL else INK,700,'end')
    def save(self):
        s=''.join(self.content)+'</svg>'
        ET.fromstring(s)
        (FIG/(self.name+'.svg')).write_text(s,encoding='utf8')
def workflow():
    """The upper route produces an atlas plan. Only the lower route estimates the head pose."""
    kb=json.loads((D.parents[1]/'scout-lab/scan_agent/protocols.json').read_text(encoding='utf8'))['protocols']
    used=sum(p['basis']!='none' for p in kb)
    f=Canvas(396,'01_workflow','从研究请求到模拟扫描。V1 保留原方案，V2 使用固定规则，V3 检索后按需请 Sol 选择。图谱规划与三片配准 B 共同决定个体规划 C。')
    def block(x,y,w,a,b,accent=False):
        f.box(x,y,w,112,BG if accent else '#EFF4F7',4)
        f.t(x+w/2,y+44,a,29,TEAL if accent else INK,700,'middle')
        f.t(x+w/2,y+86,b,24,MUT,400,'middle')
    def arrow(a,b,y):
        f.line(a,y,b-12,y,MUT,3);f.add(f'<path d="M {b} {y} l-16 -8 v16 Z" fill="{MUT}"/>')
    def down(x,y):
        f.add(f'<path d="M {x} {y} l-8 -16 h16 Z" fill="{MUT}"/>')
    block(0,78,232,'研究请求','结构或科学问题')
    block(277,78,242,'语义解析','本地预检与可选 Sol')
    block(1010,78,270,'图谱规划','复核或自动执行')
    # The control route bypasses the KB. Knowledge-guided routes share only the eligible entries.
    f.line(398,78,398,21,MUT,2.8);f.line(398,21,629,21,MUT,2.8)
    f.t(764,30,'V1　沿用原方案',25,MUT,600,'middle')
    f.line(900,21,1145,21,MUT,2.8);f.line(1145,21,1145,64,MUT,2.8);down(1145,76)
    f.box(564,49,401,174,BG,5)
    f.t(764.5,86,'定位知识库',29,TEAL,700,'middle')
    f.t(764.5,119,f'{used} 条可执行，{len(kb)-used} 条仅供查阅',24,MUT,400,'middle')
    f.line(586,133,943,133,'#B8D7D3',2)
    for y,lab,detail,c in [(169,'V2','固定规则（默认）',TEAL),(206,'V3','检索后按需请 Sol 选择',INK)]:
        f.t(600,y,lab,25,c,700);f.t(665,y,detail,25,c,600 if c==TEAL else 400)
    block(0,280,232,'三张定位像','原点处正交采样')
    block(277,280,242,'模型配准 B','六自由度头位',True)
    block(564,280,401,'个体规划 C','迁移层组，在三片内搜索目标',True)
    block(1010,280,270,'模拟扫描','层组影像与坐标')
    for y in (134,336):
        for a,b in [(232,274),(519,561),(965,1007)]:arrow(a,b,y)
    f.line(1145,190,1145,249,MUT,3);f.line(1145,249,765,249,MUT,3)
    f.line(765,249,765,265,MUT,3);down(765,278)
    f.t(735,258,'图谱层组',23,MUT,500,'end')
    f.save()

def guide_rows(name):
    return read('../protocol_guides/'+name)
def protocols():
    f=Canvas(288,'03_protocols','完整规划正确率和按任务配对的正确率差。横线给出 95% 重抽样区间。')
    totals=guide_rows('totals');pairs=guide_rows('comparisons')
    f.t(4,33,'完整规划正确率',28,INK,700)
    f.t(662,33,'正确率差及 95% 区间（百分点）',27,INK,700)
    f.t(1273,33,'校正 p',25,MUT,600,'end')
    f.line(638,8,638,280,GRID,2)
    left=lambda v:195+float(v)*3.08
    right=lambda v:810+float(v)*5.2
    for xmap,ticks in [(left,range(0,101,25)),(right,range(0,51,10))]:
        for k in ticks:
            x=xmap(k);f.line(x,86,x,277,GRID if k else GRAY,1.8)
            f.t(x,73,str(k)+('%' if xmap==left else ''),22,MUT,400,'middle')
    for i,(row,name,col) in enumerate(zip(totals,['原始方案','固定规则','知识库检索'],[GRAY,TEAL,BLUE])):
        y=115+i*65;end=left(row['exact_pct'])
        f.t(4,y+9,row['arm']+' '+name,25,TEAL if i==1 else INK,600 if i==1 else 500)
        f.box(195,y-19,end-195,38,col if i else '#667F92',2)
        f.t(end-11,y+9,row['strict']+'/'+row['n'],24,WHITE,700,'end')
        f.t(623,y+9,f"{float(row['exact_pct']):.2f}%",25,TEAL if i==1 else INK,700,'end')
    for i,row in enumerate(pairs):
        y=115+i*65;col=TEAL if i==0 else BLUE
        x0,x1,x=[right(row[k])for k in ('lo','hi','change_pp')]
        f.t(662,y+9,row['method']+' − '+row['reference'],25,INK,500)
        f.line(x0,y,x1,y,col,4)
        for xy in (x0,x1):f.line(xy,y-10,xy,y+10,col,3)
        f.dot(x,y,9,col)
        f.t(1164,y+9,f"{float(row['change_pp']):+.2f}",24,col,700,'end')
        f.t(1274,y+9,f"{float(row['p_holm']):.4f}",24,INK,500,'end')
    f.save()

def anatomy():
    f=Canvas(371,'04_anatomy','按相同受试者顺序比较斜冠状位与常规冠状位。T2 夹角在每人均减小，只有 5 人的推荐层更接近双侧海马质心。')
    raw=guide_rows('physical_subjects')
    tab={(x['arm'],int(x['person'])):x for x in raw}
    who=sorted({k[1] for k in tab},key=lambda i:float(tab['V2',i]['angle_deg'])-float(tab['V1',i]['angle_deg']))
    assert len(who)==18
    f.line(638,6,638,369,GRID,2)
    for i,k,title,unit,ticks in [(0,'angle_deg','与实采 T2 层面的夹角','°',range(0,29,4)),(1,'offset_mm','推荐层到双侧海马质心的平均垂距',' mm',range(0,21,4))]:
        s=659*i
        f.t(4+s,33,title,27,INK,700)
        scale=lambda v:s+25+float(v)*547/ticks[-1]
        for t in ticks:
            x=scale(t);f.line(x,84,x,313,GRID,1.65)
            f.t(x,72,str(t)+unit,21,MUT,400,'middle')
        av=[]
        for j,person in enumerate(who):
            a,b,c=[float(tab[label,person][k]) for label in ('V1','V2','V3')]
            assert abs(b-c)<1.e-8
            av.append([a,b])
            x,z=scale(a),scale(b);y=90+j*12.75
            f.line(x,y,z,y,'#95B5C5',3.1)
            f.dot(x,y,4.9,'#667F92')
            f.dot(z,y,5.5,TEAL,1,WHITE,0.95)
        avg0,avg1=np.mean(av,axis=0)
        better=sum(a>b+1e-8 for a,b in av)
        f.t(s+5,357,f'均值  {avg0:.2f}{unit} → {avg1:.2f}{unit}',25,INK,600)
        f.t(s+609,357,f'{better} / {len(av)} 人减小',25,TEAL if i==0 else RUST,700,'end')
    f.save()

def semantic():
    f=Canvas(270,'02_language','本地、完整 Agent 和 Sol 对同一批 40 条中文指令的判断')
    f.box(0,144,1280,56,BG)
    f.t(7,33,'判题方式',27,INK,700);f.t(245,33,'宏平均 F1',27,INK,700)
    for x,s in ((878,'答对 / 40'),(1128,'误入规划 / 20')):f.t(x,33,s,27,INK,700,'middle')
    for n in range(6):
        x=248+n*76
        f.line(x,85,x,260,GRID,1.7);f.t(x,72,f'{n/5:.1f}',21,MUT,400,'middle')
    for j,(m,name,col) in enumerate([('local','仅用本地',GRAY),('agent','完整 Agent',TEAL),('sol','仅用 Sol',BLUE)]):
        q=pick('language',method=m)
        y=110+j*62
        x=lambda fr:248+float(fr)*380
        a=x(q['ci_low']);b=x(q['ci_high']);v=float(q['macro_f1'])
        f.t(7,y+10,name,27,TEAL if j==1 else INK,700 if j==1 else 500)
        f.box(248,y-14,x(v)-248,28,col)
        f.line(a,y,b,y,INK,3)
        for u in (a,b):f.line(u,y-10,u,y+10,INK,3)
        for xx,txt in [(727,f"{v:.4f}"),(878,q['correct']),(1128,q['any_false_plan'])]:f.t(xx,y+10,txt,28,TEAL if j==1 else INK,700,'middle')
    f.save()
def compare(reg):
    tags={'A':GRAY,'B':TEAL if reg else BLUE,'C':BLUE if reg else TEAL}
    f=Canvas(481 if reg else 275,'05_registration'if reg else '06_planning','三种配准方法的达标率、重摆位偏差与逐人变化'if reg else'同方向下三种切片策略的目标含量与推荐层偏移')
    names=['A   三片刚性','B   模型配准','C   全脑配准'] if reg else ['A   直接迁移','B   层组内重选','C   局部搜索']
    ys=[112,174,236]
    f.box(0,ys[1 if reg else 2]-29,1280,56,BG)
    f.t(7,33,'配准方法' if reg else'规划方法',27,INK,700)
    for i,m in enumerate('ABC'):f.t(7,ys[i]+10,names[i],27,TEAL if tags[m]==TEAL else INK,700 if tags[m]==TEAL else 500)
    panels=[('AC-PC 切面达标率（%）','pass',[0,25,50,75,100]),('视野角点偏差（mm）','corner_rms_mm',[0,10,20,30])] if reg else [('5 mm 窗目标相对含量（%）','band_rel_pct',[0,25,50,75,100]),('推荐层偏移（mm）','symmetric_offset_mm',[0,1,2,3,4,5])]
    for i,(title,k,ticks)in enumerate(panels):
        x=266+500*i
        f.t(x,33,title,27,INK,700)
        def vals(m):
            v=pick('bar_means',measure=k,method=m)
            return [float(v[key])for key in ('mean','low','high')]
        f.bars(x,x+(352 if i==0 else 376),ticks,265,ys,['A','B',None]if reg and i==0 else 'ABC',vals,tags)
    if reg:
        f.t(275,245,'全脑参照不与自身比较',23,MUT)
        a,b=[{q['person']:float(q['value']) for q in read('paired') if q['method']==m and q['measure']=='corner_rms_mm'}for m in ('A','B')]
        delta=sorted([a[k]-b[k]for k in a],reverse=True)
        assert len(delta)==58 and sum(v>0 for v in delta)==53
        f.line(0,282,1280,282,GRID,2)
        f.t(7,319,'每人一柱',26,INK,700)
        f.t(7,359,'A 减 B（mm）',23,MUT)
        f.t(7,401,'53 人偏差减小',24,TEAL,700)
        f.t(7,443,'5 人偏差增大',24,RUST,700)
        sy=lambda v:406-1.28*v
        for v in [80,40,0,-40]:
            f.t(247,sy(v)+8,str(v),21,MUT,400,'end')
            f.line(266,sy(v),1270,sy(v),MUT if not v else GRID,1.6)
        for i,v in enumerate(delta):
            y=sy(v)
            f.box(268+i*17.25,min(y,406),13.5,max(abs(406-y),1),TEAL if v>0 else RUST)
    f.save()
def relative():
    f=Canvas(392,'07_relative','NFBS 四个左侧脑区在两个画面中的位置及三队列相对坐标离散度')
    output,labels=cohort('NFBS')
    legends=[('L caudate','尾状核',BLUE),('L putamen','壳核','#A86516'),('L thalamus','丘脑',TEAL),('L hippocampus','海马',POINT)]
    for i,(tag,name,col) in enumerate(legends):
        x=[27,187,321,457][i];f.dot(x,360,8,col);f.t(x+18,369,name,24,INK)
    for j,(_,uv,_) in enumerate(output):
        x=49+j*291;w=246;y=59
        f.t(x+w/2,31,['NFBS 原始实采','NFBS  Agent'][j],26,BLUE if not j else TEAL,700,'middle')
        f.box(x,y,w,w,'#F4F7F9')
        fx=lambda a:x+(a-32.5)/35*w;fy=lambda a:y+(a-27.5)/35*w
        for a in [35,50,65]:
            f.line(fx(a),y,fx(a),y+w,GRID if a!=50 else GRAY,1.5)
            f.t(fx(a),y+w+25,f'{a}%',19,MUT,400,'middle')
        for b in [30,45,60]:
            f.line(x,fy(b),x+w,fy(b),GRID,1.5)
            if j==0:f.t(43,fy(b)+6,f'{b}%',19,MUT,400,'end')
        for tag,name,col in legends:
            xy=uv[:,labels.index(tag)]
            for u,v in xy:
                assert x<=fx(u)<=x+w and y<=fy(v)<=y+w
                f.dot(fx(u),fy(v),3.65,col,.55)
    f.line(612,5,612,377,GRID,2)
    f.t(642,33,'同名点的跨人离散度（百分点）',27,INK,700)
    cols=[644,915,1062,1209]
    for j,label in enumerate(['队列','实采','Agent','校正 p']):f.t(cols[j],90,label,24,MUT,700,'middle'if j else 'start')
    for i,g in enumerate(['NFBS','SNSX','IXI']):
        r=pick('relative',cohort=g);y=143+73*i
        f.line(640,y-36,1274,y-36,GRID,1.6)
        low=float(r['delta_pp'])<0
        for j,t in enumerate([g,f"{float(r['original_pp']):.2f}",f"{float(r['agent_pp']):.2f}",pc(r['p_holm'])]):
            f.t(cols[j],y+10,t,26 if j!=3 else 24,(TEAL if low else RUST)if j==2 else INK,700 if j!=3 else 500,'middle'if j else 'start')
    f.line(640,326,1274,326,GRID,1.6);f.t(641,369,'NFBS、IXI 用双侧八区，SNSX 用 32 个人工标志。',24,MUT)
    f.save()
def physical():
    f=Canvas(374,'08_acquisition','NFBS 125 人实采框和规划框中的全脑投影与三队列物理坐标离散度')
    data=json.loads((E/'contours.json').read_text('utf8'))
    for j in (0,1):
        col=[BLUE,TEAL][j];x=6+j*328;y=51;w=308
        f.t(x+w/2,32,['原始实采','Agent 等宽显示'][j],26,col,700,'middle')
        f.box(x,y,w,w,'#F4F8FA')
        def tr(q):return x+w*(.5+q[0]/256),y+w*(.5-q[1]/256)
        arr=[]
        for row in data:
            u=row[j];arr.append(u['center'])
            st=' '.join(f'{a:.2f},{b:.2f}'for a,b in map(tr,u['outline']))
            f.add(f'<polygon points="{st}" fill="none" stroke="{col}" stroke-opacity=".24" stroke-width=".8"/>')
        m=x+w/2;l=y+w/2
        f.line(m-13,l,m+13,l,INK,2);f.line(m,l-13,m,l+13,INK,2)
        for q in arr:f.dot(*tr(q),2.9,col,.78,WHITE,.42)
        ref=pick('frames',cohort='NFBS')
        val=float(ref[['acquired_D_mm','gui_D_mm'][j]])
        assert abs(dist(np.array(arr).reshape(-1,1,2))-val)<1e-5
    f.t(681,35,'同名点的跨人距离（mm）',27,INK,700)
    cols=[681,911,1055,1211]
    for j,label in enumerate(['队列','实采','Agent','校正 p']):f.t(cols[j],91,label,24,MUT,700,'middle' if j else 'start')
    for i,g in enumerate(['NFBS','SNSX','IXI']):
        r=pick('frames',cohort=g);y=147+80*i
        f.line(680,y-36,1277,y-36,GRID,1.6)
        for j,t in enumerate([g,f"{float(r['acquired_D_mm']):.2f}",f"{float(r['gui_D_mm']):.2f}",pc(r['p_holm'])]):
            f.t(cols[j],y+12,t,26 if j!=3 else 23,(TEAL if float(r['change_mm'])<0 else RUST)if j==2 else INK,700 if j!=3 else 500,'middle'if j else 'start')
    f.line(680,352,1277,352,GRID)
    f.save()
def paper():
    f=Canvas(540,'09_paper','Tullo 等图 3 轴位窗与第一次摆位中自动推荐层的空间关系')
    data=json.loads((E/'tullo.json').read_text('utf8'))
    f.add('<desc>'+html.escape(data['source']+' '+data['license']+' '+data['adaptation'])+'</desc>')
    for i,(x,t)in enumerate([(202,'论文图 3 的轴位窗'),(640,'Agent 推荐层'),(1074,'冠状定位像')]):
        f.t(x,32,t,27,TEAL if i==1 else INK,700,'middle')
    l,t,r,b=data['bbox'];cw=r-l;ch=b-t
    scale=2.72;pw=cw*data['du']*scale;ph=ch*data['dv']*scale
    ox=202-pw/2;oy=63
    f.box(0,51,404,425,'#0B1923',2)
    f.add(f'<defs><clipPath id="tu"><rect x="{ox}" y="{oy}" width="{pw}" height="{ph}"/></clipPath></defs>')
    with Image.open(E/'tullo3.jpg')as im: iw,ih=im.size
    f.add('<g clip-path="url(#tu)">')
    f.image(E/'tullo3.jpg',ox-l*pw/cw,oy-t*ph/ch,iw*pw/cw,ih*ph/ch)
    f.add('</g>')
    pts=[(ox+px*pw/cw,oy+py*ph/ch)for px,py in data['corners']]
    assert max(y for x,y in pts)<475
    line=' '.join(f'{x:.2f},{y:.2f}'for x,y in pts)
    for col,wd in [('#071620',6),('#35E6C7',3.3)]:f.add(f'<polygon points="{line}" fill="none" stroke="{col}" stroke-width="{wd}"/>')
    f.box(433,51,414,425,'#0B1923',2)
    aw,ah=[v*scale for v in data['size']];x=640-aw/2;y=255-ah/2
    f.image(E/'preview.png',x,y,aw,ah)
    f.add(f'<rect x="{x}" y="{y}" width="{aw}" height="{ah}" fill="none" stroke="#35E6C7" stroke-width="3.3"/>')
    for start in [13,451]:
        f.line(start,95,start+20*scale,95,'#071620',10);f.line(start,95,start+20*scale,95,WHITE,5)
        f.add(f'<text x="{start}" y="85" font-size="21" font-weight="600" stroke="#0A1520" stroke-width="3" paint-order="stroke" fill="white">20 mm</text>')
    f.box(875,51,404,425,'#0B1923',2)
    x=875;y=61;size=404
    f.image(E/'coronal.png',x,y,size,size)
    for i,(col,pattern) in enumerate([('#ffc660','12 8'),('#35E6C7','')]):
        u,v,p,q=[(x if j%2==0 else y)+size*r/161 for j,r in enumerate(data['lines'][i])]
        f.line(u,v,p,q,'#0B1421',7,pattern);f.line(u,v,p,q,col,3.8,pattern)
    f.t(201,518,'绿框为推荐视野的投影',24,MUT,500,'middle')
    f.t(640,518,'第 17 层，96 × 88 mm',24,MUT,500,'middle')
    for x,txt,col,dash in [(880,'论文面','#A75F18','12 7'),(1081,'推荐面',TEAL,'')]:
        f.line(x,510,x+57,510,col,4,dash);f.t(x+71,518,txt,24,MUT)
    f.save()
if __name__=='__main__':
    for fun in [workflow,semantic,protocols,anatomy,lambda:compare(True),lambda:compare(False),relative,physical,paper]:fun()
    print('Nine plots exported as SVG.')
