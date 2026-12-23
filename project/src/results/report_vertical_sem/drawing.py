"""Editable SVG primitives for the vertical edition of the v6 MRI report."""
from dataclasses import dataclass,field
from html import escape
from pathlib import Path
import csv,json,math,shutil,string
ROOT=Path(__file__).resolve().parents[2]
DEST=ROOT/'figures'/'report_vertical_sem'
R=ROOT/'results'/'report_v6'
H=ROOT/'results'/'protocol_guides'
OLD=ROOT/'figures'/'report_v6'
TMP=ROOT.parent/'tmp'/'figures'/'report-vertical-sem'
for path in (DEST/'PNG',DEST/'SVG',DEST/'PNG'/'panels',DEST/'SVG'/'panels',TMP):
    path.mkdir(parents=True,exist_ok=True)
INK='#212121'
MUT='#373737'
GRID='#D9D9D9'
LINE='#212121'
# RGB values are sampled from the supplied reference, including the outlines.
AQUA='#59D5D9'
PINK='#FAA5A1'
NEUTRAL='#CED2D8'
OUTLINES={AQUA:'#00BFC4',PINK:'#F7756E',NEUTRAL:'#9199A5'}
GRAY=AQUA
TEAL=PINK
BLUE=NEUTRAL
RUST=AQUA
DARK='#212121'
WHITE='#FFFFFF'
ACC='#000000'
SET=(AQUA,PINK,NEUTRAL)
DN=(AQUA,PINK)
ARMS=('V1','V2','V3')
ARMN=('原始方案','固定规则','知识库检索')
VER='V1 原始方案     V2 固定规则     V3 知识库检索'
def read(name,d=R):
    with (d/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def num(n):
    return f'{float(n):.3f}'.rstrip('0').rstrip('.')
def fmt(n,k=2,signed=False,suffix=''):
    return (('+' if signed and n>0 else '')+f'{n:,.{k}f}'+suffix).replace('-', '−')
def pv(n):
    return 'p < 0.001' if float(n)<0.001 else f'p = {float(n):.3f}'
# Errors belong to statistical estimates, never to annotation text or p-value intervals.
Y_NAMES={
 '02b':'正确作答数','02c':'误入规划数',
 '03b':'完整规划正确率差','04a':'与实采 T2 的夹角','04b':'海马质心到推荐面的垂距',
 '04c':'面法向与海马长轴夹角','05c':'角点偏差 A−B',
 '07b':'去除整体平移后的 D','08b':'跨人距离减小量',
 'T1a':'受试者人数','T1b':'全脑体数据量','T1c':'三片定位像数量',
 'T2a':'平均距离','T2b':'平均比例',
 'T3a':'Tullo 图窗法向夹角','T3b':'图窗中心到推荐面的垂距',
 'S02a':'首轮语义处理','S02b':'V3 协议选择',
 'S03a':'生成规划的指令数','S03b':'切面类别正确数','S03c':'完整规划正确数','S03d':'正确暂停数',
 'S04a':'T2 夹角减小量','S04b':'海马质心垂距减小量',
 'S05a':'配准 B 复核情况','S05b':'未提示复核时的切面判定','S05c':'海马实验复核情况',
 'S06':'规划 C 的场景数','S07':'相对离散度 D 的降幅',
 'S08a':'触发复核的人数','S08b':'触发复核的比例',
 'S09a':'成功出图的请求数','S09b':'切面方向匹配数','S09c':'提示复核的扫描数','S09d':'图窗中心达标次数',
 'S10a':'Chu 图窗法向夹角中位数','S10b':'Chu 图窗中心垂距中位数'
}
def set_uncertainty(p,code):
    if not hasattr(set_uncertainty,'registry'):
        set_uncertainty.registry=json.loads((DEST/'uncertainty.json').read_text(encoding='utf-8'))
    records=set_uncertainty.registry.get(code)
    if records is not None: assert len(records)==len(p.bars)
    p.title=Y_NAMES.get(code,p.title)
    p.error_kind=records[0]['kind'] if records else ''
    # Auxiliary intervals and counts remain in the source files, not on the image.
    if p.clusters:p.clusters=[q.split('\n')[0] for q in p.clusters]
    if code=='S04b':p.ticks=[-2.4,-1.6,-.8,0,.8,1.6,2.4]
    if code=='07a':p.ticks=[0,2,4,6,8,10]
    for i,b in enumerate(p.bars):
        b.original_sub=b.sub
        if code=='03a':b.name,b.sub=b.name.split(' ',1)
        elif (b.name not in ('A','B','C','V1','V2','V3')):b.sub=''
        b.tag=''
        b.low=b.high=None
        b.error_record=records[i] if records else {}
        if records:
            rec=records[i]
            assert math.isclose(rec['value'],b.value,rel_tol=1.e-7,abs_tol=1.e-9),(code,i,b.value,rec)
            b.low=b.value-rec['err'];b.high=b.value+rec['err']
            if abs(b.low)<1.e-11:b.low=0
            assert p.ticks[0]-1.e-7<=b.low<=b.high<=p.ticks[-1]+1.e-7,(code,i,b.low,b.high,p.ticks)
def axis_text(d,x,y,label,maxsize,available):
    width=sum(.58 if ord(c)<128 else 1 for c in label)
    size=min(maxsize,int((available-6)/width))
    assert size>=18, (label,size,available)
    d.o.append(f'<text class="metric" transform="rotate(-90)" x="{coord(-y)}" y="{coord(x)}" font-size="{size}" font-weight="600" fill="{INK}" text-anchor="middle">{escape(label)}</text>')
def register(p,code):
    if not hasattr(register,'results'):
        register.results=json.loads((DEST/'comparisons.json').read_text(encoding='utf8'))
    set_uncertainty(p,code)
    p.code=code
    p.pairs=sorted([t for t in register.results if t['show']and t['panel']==code],key=lambda t:(t['j']-t['i'],t['i']))
    for t in p.pairs:
        for idx,field in ((t['i'],'first_stat'),(t['j'],'second_stat')):
            assert math.isclose(p.bars[idx].value,t[field],rel_tol=1.e-9,abs_tol=1.e-9),(code,t,p.bars[idx])
    p.levels=(1 if p.clusters else len(p.pairs))if p.pairs else 0
    if code in ("T2a","T2b"):p.levels=2
    return p.levels
def reserve(n,solo=False):return (n*(49 if solo else 43)+20) if n else 0
def coord(n):
    return str(round(n,3))
@dataclass
class Bar:
    name:str
    value:float
    color:str
    low:float=None
    high:float=None
    label:str=None
    sub:str=''
    tag:str=''
    pid:str=''
    p:str=''
    p2:str=''
    def __post_init__(self):
        self.value=float(self.value)
        if self.low is not None:
            self.low,self.high=float(self.low),float(self.high)
            assert self.low<=self.value<=self.high,(self.name,self.low,self.value,self.high)
        else:assert self.high is None
@dataclass
class Panel:
    slug:str
    title:str
    unit:str
    ticks:list
    bars:list
    source:str
    note:str=''
    digits:int=2
    signed:bool=False
    suffix:str=''
    clusters:list=None
    legend:tuple=()
    line:float=None
    dense:bool=False
    dense_leg:tuple=()
    subtitle:str=''
    def __post_init__(self):
        assert 0 in self.ticks
        assert self.ticks==sorted(self.ticks)
        assert all(self.ticks[0]-1e-7 <= (b.low if b.low!=None else b.value) and (b.high if b.high!=None else b.value)<=self.ticks[-1]+1e-7 for b in self.bars),self
        if self.clusters:assert len(self.bars)==len(self.clusters)*len(self.legend)
    def text(self,b):
        if b.label is not None:return b.label
        return fmt(b.value,self.digits,self.signed,self.suffix)
    @property
    def heading(self):
        return self.title+(f'（{self.unit}）' if self.unit else '')
    @property
    def nrows(self):
        if self.dense:return 1
        if self.clusters:return max(len(x.split('\n')) for x in self.clusters)
        return max(1+bool(b.sub)+bool(b.tag) for b in self.bars)
class Draw:
    def __init__(self,w,h,title):
        self.w,self.h=w,h
        self.o=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}" font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" style="font-variant-numeric:tabular-nums"><title>{escape(title)}</title>']
        self.rect(0,0,w,h,WHITE,cls='background')
    def start(self,id):
        self.o.append('<g id="'+escape(id)+'">')
    def stop(self):
        self.o.append('</g>')
    def line(self,x1,y1,x2,y2,color=GRID,weight=1.3,dash='',cls='rule'):
        extra=f' stroke-dasharray="{dash}"' if dash else ''
        self.o.append(f'<line class="{cls}" x1="{coord(x1)}" y1="{coord(y1)}" x2="{coord(x2)}" y2="{coord(y2)}" stroke="{color}" stroke-width="{weight}"{extra}/>')
    def rect(self,x,y,w,h,fill,cls='',extra=''):
        if cls in ('bar','key') and fill in OUTLINES:
            extra+=f' stroke="{OUTLINES[fill]}" stroke-width="{1.8 if w>25 else 1.1}"'
        self.o.append(f'<rect class="{cls}" x="{coord(x)}" y="{coord(y)}" width="{coord(w)}" height="{coord(h)}" fill="{fill}"{extra}/>')
    def text(self,x,y,s,size=21,weight=400,fill=INK,anchor='start',cls='caption'):
        if s=='':return
        outline=' paint-order="stroke" stroke="#FFFFFF" stroke-width="5" stroke-linejoin="round"' if cls in ('value','pvalue') else ''
        self.o.append(f'<text class="{cls}" x="{coord(x)}" y="{coord(y)}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{outline}>{escape(str(s))}</text>')
    def logo(self,right,y,items,size=19):
        x=right
        for text,color in reversed(items):
            wid=sum(1 if ord(t)>255 else .599 for t in text)*size
            x-=wid
            self.text(x,y,text,size,500,MUT,cls='legend')
            self.rect(x-size-7,y-size*.77,size*.8,size*.8,color,'key')
            x-=size+35
    def finish(self):
        return '\n'.join(self.o+['</svg>'])+'\n'
def panel(d,p,letter,x,y,w,h,solo=False,rows=None,levels=None):
    narrow=w<489
    small=w<552
    wide=w>=800
    d.start('panel-'+letter)
    leg=p.legend or p.dense_leg
    head=25 if narrow else (26 if small else (28 if not solo else 31))
    if letter and p.code not in ('S06','S07'):
        d.text(x,y+head,letter,head+7,700,ACC,cls='letter')
    if leg:d.logo(x+w-6,y+head-1,leg,20 if w<820 else 22)
    room=reserve(p.levels if levels is None else levels,solo)
    top=y+(82 if not solo else 97)+room
    rows=rows or p.nrows
    bottom=y+h-49-(rows-1)*29
    right=x+w-8
    left=x+(125 if 1000<=max(p.ticks) else (112 if p.ticks[0]<0 or p.code.startswith('S04') else 100))
    if wide:left+=7
    if p.line is not None:right-=4
    spine=y+(50 if not solo else 54)
    axis_text(d,x+(25 if narrow else (27 if not solo else 31)),(spine+bottom)/2,p.heading,24 if narrow else (26 if not solo else 29),bottom-spine)
    area=bottom-top
    lo,hi=p.ticks[0],p.ticks[-1]
    def Y(v):return top+(hi-v)/(hi-lo)*area
    zero=Y(0)
    d.start(letter+'-axis')
    d.line(left,spine,left,bottom,INK,2.0,cls='spine')
    for tick in p.ticks:
        yt=Y(tick)
        if tick:
            d.o.append(f'<line class="grid" x1="{coord(left)}" x2="{coord(right)}" y1="{coord(yt)}" y2="{coord(yt)}" stroke="{GRID}" stroke-width="1.4"/>')
        if not tick or tick==lo:d.line(left,yt,right,yt,LINE,1.9,cls='zero')
        d.line(left,yt,left+7,yt,INK,1.6,cls='tickmark')
        ticktext=fmt(tick,0) if tick==int(tick) else num(tick).replace('-','−')
        d.text(left-12,yt+7,ticktext,19 if narrow else (20 if not solo else 22),400,MUT,'end','tick')
    d.stop()
    n=len(p.bars)
    g=len(p.clusters) if p.clusters else n
    per=n//g
    step=(right-left)/g
    gap=step*.065 if per>1 else 0
    bw=min(159 if wide else 111, step*(.575 if per==1 else .35))
    if p.dense:bw=step*(.78 if n>26 else .69)
    numsize=(21 if narrow else (23 if small else (24 if not solo else 28)))
    if p.clusters:numsize=22 if not solo else 26
    labsize=20 if narrow else (21 if small else (22 if not solo else 24))
    centers=[];tops=[]
    for i,b in enumerate(p.bars):
        rank=i//per
        within=i%per
        cx=left+(rank+.5)*step+(within-(per-1)*.5)*(bw+gap)
        centers.append(cx)
        tops.append(Y(b.high if b.high is not None else b.value))
        bar_y=Y(b.value)
        ht=abs(zero-bar_y)
        if abs(ht)<.000004:ht=0
        d.start(letter+'-bar-'+str(i+1))
        extra=f' data-label="{escape(b.name)}" data-value="{b.value:.15g}" data-x="{coord(cx)}" data-zero="{coord(zero)}"'
        d.rect(cx-bw/2,min(zero,bar_y),bw,ht,b.color,'bar',extra)
        if b.low is not None:
            cap=min(bw*(.59 if p.dense else .44),32)*.5
            hy,ly=Y(b.high),Y(b.low)
            weight=1.45 if ly-hy<4 else (1.85 if p.dense else 2.15)
            rec=b.error_record
            d.o.append(f'<g class="uncertainty" data-kind="{rec["kind"]}" data-se="{rec["err"]:.14g}" data-n="{rec["n"]}">')
            d.line(cx,hy,cx,ly,DARK,weight,cls='error')
            for ey in (hy,ly):d.line(cx-cap,ey,cx+cap,ey,DARK,weight,cls='error')
            d.stop()
        if not p.dense:
            label=p.text(b)
            ty=Y(b.high if b.high is not None else b.value)-11 if b.value>=0 else Y(b.low if b.low is not None else b.value)+29
            if p.line is not None and ty-numsize-3<Y(p.line)<ty+9:ty=Y(p.line)-12
            d.text(cx,ty,label,numsize,700,INK,'middle','value')
        if not p.clusters:
            if not p.dense or n<=20 or (i+1)%10==0 or i in (0,n-1):
                d.text(cx,bottom+35+(29 if lo<0 and not p.dense else 0),b.name,18 if p.dense and n<=20 else (19 if p.dense else labsize),400 if p.dense else 600,MUT if p.dense else INK,'middle','category')
            if b.sub:d.text(cx,bottom+64,b.sub,19 if small else (20 if not solo else 22),400,MUT,'middle','category-sub')
            if b.tag:d.text(cx,bottom+93+(29 if lo<0 else 0),b.tag,20 if not solo else 22,400,MUT,'middle','detail')
        if not p.clusters and not p.dense:d.line(cx,bottom,cx,bottom-6,INK,1.35,cls='tickmark')
        d.stop()
    if p.pairs:
        size=(21 if not solo else 25)
        if narrow:size=20
        # One bracket for each genuine comparison, only between its two bar centres.
        for level,t in enumerate(p.pairs):
            i,j=t['i'],t['j']
            x1,x2=centers[i],centers[j]
            dy=49 if solo else 43
            if p.clusters:
                by=min(tops[i],tops[j])-(72 if solo else 60)
            else:
                by=min(tops)-(72 if solo else 60)-level*dy
            label=pv(t['p_holm'])
            depth=13 if solo else 11
            d.o.append(f'<g class="pair" data-code="{p.code}" data-i="{i}" data-j="{j}" data-p="{t["p_holm"]:.16g}">')
            d.o.append(f'<path class="bracket" d="M {coord(x1)} {coord(by+depth)} V {coord(by)} H {coord(x2)} V {coord(by+depth)}" fill="none" stroke="#000000" stroke-width="2.2" stroke-linejoin="miter"/>')
            if p.code in ('T2a','T2b'):
                fmtp=lambda p:('p = '+f'{p:.6f}' if p<.0001 else 'p = '+f'{p:.4f}')
                d.text((x1+x2)/2,by-(49 if solo else 43),'10 项   '+fmtp(t['p_holm']),size,400,'#111111','middle','pvalue')
                d.text((x1+x2)/2,by-10,'344 项   '+fmtp(t['p344']),size,400,'#111111','middle','pvalue')
            else:
                d.text((x1+x2)/2,by-10,label,size,400,'#111111','middle','pvalue')
            d.stop()
    if p.clusters:
        for j,cat in enumerate(p.clusters):
            d.line(left+(j+.5)*step,bottom,left+(j+.5)*step,bottom-6,INK,1.35,cls='tickmark')
            for k,part in enumerate(cat.split('\n')):
                d.text(left+(j+.5)*step,bottom+35+29*k,part,labsize if not k else (19 if not solo else 21),600 if not k else 400,INK if not k else MUT,'middle','category' if not k else 'detail')
    if p.line is not None:
        d.line(left,Y(p.line),right,Y(p.line),'#333333',2.4,'10 6','threshold')
    if lo>=0:d.line(left,zero,right,zero,INK,1.85,cls='zero')
    d.stop()
ALL=[]
VALUES=[]
def save(name,title,src,comment,panels,section,kind,letter='',parent=''):
    path=('panels/' if kind=='单项图' else '')+name
    if src is not None:(DEST/'SVG'/(path+'.svg')).write_text(src,encoding='utf-8')
    ALL.append(dict(name=name,path=path,title=title,section=section,kind=kind,parent=parent,note=comment,panels=panels))
def original(name,title,note):
    for ext in ('png','svg'):
        shutil.copyfile(OLD/(name+'.'+ext),DEST/ext.upper()/(name+'.'+ext))
    save(name,title,None,'',[],name[:2],'原图')
def compound(name,title,context,rows,note='',*,section='',width=1400,kind='主图',rowheights=None):
    section=section or name[:2]
    allp=[p for r in rows for p in r]
    names=[]
    for i,p in enumerate(allp):
        ident=string.ascii_uppercase[i]
        subname=name.split('_')[0]+ident.lower()+'_'+p.slug if len(allp)>1 else name
        names.append(subname)
        register(p,subname.split('_')[0])
        for j,b in enumerate(p.bars):
            glabel=p.clusters[j//len(p.legend)].split('\n')[0] if p.clusters else ''
            er=b.error_record
            VALUES.append({'图文件':name,'子图':subname,'面板':ident,'指标':p.title,'单位':p.unit or '无量纲','组别':glabel,'柱标签':b.name,'受试者编号':b.pid,'值':b.value,'图上标注':p.text(b) if not p.dense else '','误差类型':er.get('kind',''),'标准误':er.get('err'),'误差线下端':b.low,'误差线上端':b.high,'统计单位数':er.get('n'),'单位说明':er.get('unit',''),'重抽样次数':er.get('reps'),'随机种子':er.get('seed'),'校正p':b.p,'344项校正p':b.p2,'横轴标签':b.sub,'颜色':b.color,'来源':p.source,'误差来源':er.get('source','')})
    hs=rowheights or [450+29*(max(p.nrows for p in row)-1)+30*any(p.ticks[0]<0 and not p.dense for p in row) for row in rows]
    levels=[max(p.levels for p in row)for row in rows]
    hs=[max(v,395)+reserve(lev) for v,lev in zip(hs,levels)]
    h=24+sum(hs)+(len(rows)-1)*34
    d=Draw(width,h,title)
    y=17
    index=0
    for ri,r in enumerate(rows):
        if ri:
            d.line(25,y-22,width-25,y-22,GRID,1.3)
        n=len(r)
        gap=37
        w=(width-50-(n-1)*gap)/n
        x=25
        for ci,p in enumerate(r):
            if ci:d.line(x-gap/2,y+2,x-gap/2,y+hs[ri]-9,GRID,1.5)
            panel(d,p,string.ascii_uppercase[index],x,y,w,hs[ri],rows=max(q.nrows for q in r),levels=levels[ri])
            x+=w+gap
            index+=1
        y+=hs[ri]+34
    save(name,title,d.finish(),'',names if len(allp)>1 else [],section,kind)
    ALL[-1]['context']=context
    ALL[-1]['error']=next((p.error_kind for p in allp if p.error_kind),'')
    if len(allp)<2:return
    for i,(p,subname) in enumerate(zip(allp,names)):
        letter=string.ascii_uppercase[i]
        w=1370 if p.dense else 960
        ph=528+reserve(p.levels,True)+29*(p.nrows-1)+30*(p.ticks[0]<0 and not p.dense)
        h=ph+30
        t=Draw(w,h,title+' · '+p.heading)
        panel(t,p,letter,27,21,w-54,ph,True)
        save(subname,p.heading,t.finish(),'',[],section,'单项图',letter,name)
        ALL[-1]['context']=context
        ALL[-1]['error']=p.error_kind
def finish():
    with (DEST/'values.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=VALUES[0].keys());w.writeheader();w.writerows(VALUES)
    assert len({m['name'] for m in ALL})==len(ALL)
    (DEST/'index.json').write_text(json.dumps(ALL,ensure_ascii=False,indent=2),encoding='utf-8')
    print(len(ALL),'figures including',sum(x['kind']=='单项图' for x in ALL),'single panels;',len(VALUES),'unique bars')
