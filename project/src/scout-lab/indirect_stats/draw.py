"""Generate slide-ready PNG and vector SVG charts, with no network or MRI files."""
from pathlib import Path
import argparse, json, os
from functools import lru_cache
import matplotlib as mpl
mpl.use("Agg")
from matplotlib import pyplot as plt, font_manager as fm
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
import numpy as np

BASE=Path(__file__).resolve().parent
DATA=json.loads((BASE/"results/summary.json").read_text(encoding="utf8"))
BAR={(r["scene"],r["cohort"],r["outcome"],r["method"]):r for r in DATA["bars"]}
TEST={r["key"]:r for r in DATA["tests"]}
def test(*key):
    return TEST[".".join(key)]

W,H=1152,648
INK="#142D43"
SUB="#435D71"
ACC="#006E69"
TEAL="#07837B"
ORANGE="#C06626"
SLATE="#758BA1"
VIOLET="#6866AE"
BLUE="#397BB5"
GRID="#DFE6EC"
FAINT="#F1F5F7"
RULE="#A5B5C0"
PALE="#E9F6F3"
WHITE="#FFFFFF"
LANG="zh"
COL={"agent":TEAL,"labelled":BLUE,"anchor":SLATE,"prior":ORANGE,"rigid":VIOLET,
     "new_auto":SLATE,"new_t1":BLUE,"grid_auto":ORANGE,"grid_t1":TEAL,"old_auto":SLATE}
COHORTS=("SNSX","LHSCPD")
LATIN="en"
mpl.rcParams.update({"svg.fonttype":"path","svg.hashsalt":"scout-indirect-stats-1",
         "savefig.facecolor":WHITE,"lines.solid_capstyle":"butt","axes.unicode_minus":False})
def tr(zh,en):
    return zh if LANG=="zh" else en
def num(value,d=2,signed=False):
    if value is None:return "—"
    n=round(float(value),d)
    if abs(n)<.5*10**-d:n=0
    return (("+" if signed and n>0 else "")+f"{n:.{d}f}").replace("-","−")
def pv(v):
    if v is None:return tr("不可估计","N/E")
    if v<.001:
        a,b=f"{v:.2e}".split("e")
        return a+"e"+str(int(b)).replace("-","−")
    return f"{v:.4f}" if v<1 else "1.0000"
def intv(r):
    return "["+num(r["ci_t_low"])+", "+num(r["ci_t_high"])+"]"
def effect(r):
    return num(r["delta"],2,True)+"  "+intv(r)
def cohort(g):
    return "SNSX   ·   7 T   ·   n = 20" if g=="SNSX" else tr("LHSCPD   ·   1.5 T 增强   ·   n = 40","LHSCPD   ·   1.5 T post-contrast   ·   n = 40")
def method(k,target="pineal"):
    return {"anchor":tr("仅后连合","PC only") if target=="pineal" else tr("仅脑干质心","Stem centroid"),
            "prior":tr("仅解剖关系","Relation only"),"agent":tr("完整 Agent","Full agent"),
            "rigid":tr("刚性配准 A* + C","Rigid A* + C"),"labelled":tr("图谱点直接迁移","Atlas point"),
            "new_auto":tr("原始设置","Original"),"new_t1":tr("仅指定 T1","T1 only"),
            "grid_auto":tr("仅改零点","Center only"),"grid_t1":tr("两项均改","Both changes")}[k]
@lru_cache(None)
def face(lang,bold):
    env=("SCOUT_ZH_" if lang=="zh" else "SCOUT_EN_")+("BOLD" if bold else "FONT")
    if env in os.environ:return os.environ[env]
    name=(("msyhbd.ttc" if bold else "msyh.ttc") if lang=="zh" else ("arialbd.ttf" if bold else "arial.ttf"))
    path=Path("C:/Windows/Fonts")/name
    if path.exists():return str(path)
    candidates=(["Noto Sans CJK SC","Source Han Sans SC","PingFang SC","Microsoft YaHei"] if lang=="zh"
                else ["Arial","Liberation Sans","DejaVu Sans"])
    for family in candidates:
        try:return fm.findfont(fm.FontProperties(family=family,weight="bold" if bold else "normal"),fallback_to_default=False)
        except ValueError:pass
    raise ValueError("Missing font. Set "+env)
@lru_cache(None)
def font(size,bold,lang):
    return fm.FontProperties(fname=face(lang,bold),size=size)

class Slide:
    def __init__(self,i,kind,title,sub):
        self.fig=plt.figure(figsize=(16,9),dpi=108,facecolor=WHITE)
        self.title=title
        self.i=i
        self.text(44,29,tr("ATLAS MRI     /     间接定位","ATLAS MRI     /     INDIRECT TARGETING"),13,True,ACC)
        self.text(1108,29,kind+"      •      "+f"{i:02d} / 07",12.5,False,SUB,"right")
        self.line(44,49,1108,49)
        self.text(44,80,title,24.5,True,INK,limit=1064)
        self.text(44,112,sub,13.8,False,SUB,limit=1064)
    def text(self,x,y,label,size=13,b=False,c=INK,ha="left",limit=None,knock=False):
        lang=LANG if any("\u3000"<=q<="\u9fff" or "\uff00"<=q<="\uffef" for q in label) else LATIN
        word=self.fig.text(x/W,1-y/H,label,ha=ha,va="center",fontproperties=font(size,b,lang),
                       color=c,zorder=9,bbox=(dict(facecolor=WHITE,edgecolor="none",pad=1.8) if knock else None))
        if limit:
            used=word.get_window_extent(self.fig.canvas.get_renderer()).width*72/self.fig.dpi
            if used>limit:
                if size*limit/used<10.7:raise ValueError(("label too long",label,size*limit/used))
                word.set_fontsize(size*limit/used)
        return word
    def line(self,x,y,X,Y,c=GRID,lw=.85,order=1):
        self.fig.add_artist(Line2D([x/W,X/W],[1-y/H,1-Y/H],color=c,lw=lw,zorder=order,transform=self.fig.transFigure))
    def rect(self,x,y,w,h,c,order=2):
        if w<=0:return
        self.fig.add_artist(Rectangle((x/W,1-(y+h)/H),w/W,h/H,facecolor=c,edgecolor="none",
                                      transform=self.fig.transFigure,zorder=order))
    def bottom(self,a,b):
        self.line(44,579,1108,579)
        self.text(44,599,a,12.4,False,SUB,limit=1064)
        self.text(44,622,b,12.4,False,SUB,limit=1064)
    def vert(self,x0,x1,bottom,height,ceiling,step,bars,colors,barwidth=67):
        ys=lambda v:bottom-height*v/ceiling
        for v in np.arange(0,ceiling+.001,step):
            self.line(x0,ys(v),x1,ys(v),RULE if v==0 else GRID,.9)
            self.text(x0-9,ys(v),str(int(v)),12,False,SUB,"right")
        centers=[]
        for j,(r,color) in enumerate(zip(bars,colors)):
            x=x0+(x1-x0)*(j+.5)/len(bars)
            centers.append(x)
            m,L,U=[ys(r[k]) for k in ("mean","ci_boot_low","ci_boot_high")]
            assert U>=bottom-height-.05 and L<=bottom+.05
            self.rect(x-barwidth/2,m,barwidth,bottom-m,color)
            self.line(x,L,x,U,INK,1.4,4)
            for u in (L,U):self.line(x-7.5,u,x+7.5,u,INK,1.4,4)
        return centers,ys
    def bracket(self,x,X,y,r):
        self.line(x,y,X,y,SUB,1,6)
        for k in (x,X):self.line(k,y,k,y+6,SUB,1,6)
        p=r["p_holm"]
        self.text((x+X)/2,y-13,"p = "+pv(p),13,True,INK,"center",knock=True)
    def hbar(self,x,y,w,r,cap,col):
        conv=lambda k:x+w*r[k]/cap
        assert r["ci_boot_high"]<=cap+.001
        self.rect(x,y-7,w*r["mean"]/cap,14,col)
        lo,hi=conv("ci_boot_low"),conv("ci_boot_high")
        self.line(lo,y,hi,y,INK,1.35,4)
        for xx in (lo,hi):self.line(xx,y-4,xx,y+4,INK,1.35,4)
    def save(self,stem):
        f=self.fig
        f.canvas.draw()
        boxes=[]
        for item in f.texts:
            if not item.get_text():continue
            bb=item.get_window_extent(f.canvas.get_renderer()).transformed(f.transFigure.inverted())
            assert bb.x0>=0 and bb.x1<=1 and bb.y0>=0 and bb.y1<=1,(item.get_text(),bb)
            for earlier,s in boxes:
                dx=(min(earlier.x1,bb.x1)-max(earlier.x0,bb.x0))*W
                dy=(min(earlier.y1,bb.y1)-max(earlier.y0,bb.y0))*H
                if dx>.8 and dy>.8:raise ValueError(("Text overlap",s,item.get_text(),dx,dy))
            boxes.append((bb,item.get_text()))
        dst=BASE/"figures"/LANG
        dst.mkdir(parents=True,exist_ok=True)
        (BASE/"work").mkdir(exist_ok=True)
        name=f"{self.i:02d}_"+stem
        f.savefig(dst/(name+".png"),dpi=180,metadata={"Title":self.title,"Software":"MRI Scout Lab"})
        f.savefig(dst/(name+".svg"),format="svg",metadata={"Title":self.title,"Creator":"MRI Scout Lab","Date":None})
        f.savefig(BASE/"work"/(LANG+"_"+name+".png"),dpi=78)
        print(LANG,name,flush=True)
        plt.close(f)

def primary():
    z=Slide(1,tr("原定比较   /   双侧配对 t 检验","Planned contrasts   /   Two-sided paired t tests"),
            tr("松果体定位误差与三片局部微调","Pineal localization with and without scout-based refinement"),
            tr("定位点到人工标志 AFID 14 的三维距离（mm），越小越好。三种方法共用配准 B，每人取 3 个头位的均值。",
               "3D distance to manual landmark AFID 14 in mm. Lower is better. All methods share registration B. Three poses per participant."))
    z.line(576,138,576,564)
    for j,g in enumerate(COHORTS):
        o=44+546*j
        z.text(o,149,cohort(g),16.2,True)
        methods=["anchor","prior","agent"]
        bs=[BAR["methods",g,"pineal_tre",k] for k in methods]
        xs,fy=z.vert(o+33,o+507,416,193,20,5,bs,[COL[k] for k in methods],74)
        y=min(fy(r["ci_boot_high"]) for r in bs)-16
        for i,m in enumerate(methods):
            z.text(xs[i],434,method(m),13,True,SUB,"center")
            z.text(xs[i],457,num(bs[i]["mean"]),17,True,ACC if i==2 else INK,"center")
        for i,m in enumerate(methods[:2]):
            r=test("methods",g,"pineal_tre","agent",m)
            z.bracket(xs[i],xs[2],y-34*(1-i),r)
        z.line(o,476,o+510,476)
        for x,h,align in [(0,tr("Agent 减对照","Agent minus"),"left"),(307,tr("差值及 95% 区间（mm）","Mean difference [95% CI]"),"right"),
                        (400,"t ("+str(19 if j==0 else 39)+")","right"),(506,tr("原始 p","Raw p"),"right")]:
            z.text(o+x,493,h,12,False,SUB,align)
        for i,m in enumerate(methods[:2]):
            r=test("methods",g,"pineal_tre","agent",m)
            row=519+27*i
            z.text(o,row,method(m),13,True)
            z.text(o+307,row,effect(r),13.4,True,INK,"right")
            z.text(o+400,row,num(r["t"]),13.4,False,INK,"right")
            z.text(o+506,row,pv(r["p_raw"]),13.4,False,INK,"right")
    z.bottom(tr("柱为受试者均值，误差线为按人重采样的 95% 区间。括号上方为四项原定比较经 Holm 校正的 p 值，下表列出未校正的配对差 t 区间。",
                "Bars show means with participant bootstrap 95% CIs. Brackets show Holm p across four planned tests. Tables use unadjusted paired t intervals."),
             tr("仅后连合直接使用邻近标志。仅解剖关系根据丘脑和后连合估计位置。完整 Agent 再用三张定位像上的可见结构微调。",
                "PC only uses the posterior commissure. The relation adds thalamic geometry. The full agent then refines the estimate using visible scout anatomy."))
    z.save("pineal_planned")

def twins(history=False):
    scene="history" if history else "methods"
    methods=("old_auto","new_auto") if history else ("labelled","agent")
    colors=(SLATE,TEAL) if history else (BLUE,TEAL)
    labels=[tr("旧头位","Old poses"),tr("新头位","New poses")] if history else [tr("直接迁移","Direct"),tr("间接定位","Indirect")]
    z=Slide(7 if history else 2,tr("事后对照   /   头位变化","Post hoc   /   Pose comparison") if history else tr("探索性比较   /   相同配准结果","Exploratory   /   Same registration"),
       tr("不同随机头位下的 B 配准与松果体定位","Registration B and pineal targeting across two sets of random poses") if history else
       tr("图谱点直接迁移与间接定位的误差比较","Direct atlas points and indirect targeting"),
       tr("同一批受试者分别使用两组随机头位，模型参数保持不变。两轮均以人工标志为评分参考。","The same participants were assessed in two sets of random poses. Model weights and manual references were unchanged.") if history else
       tr("每对柱共用同一份 B 配准结果。直接迁移使用已知图谱点，间接定位用邻近结构与规划 C。三维误差以 mm 计，越小越好。",
          "Each pair shares the same B transform. Direct transfer uses an atlas point. The agent uses nearby structures and strategy C. Lower error is better."))
    for group in [0,1]:
        x=44+542*group
        outcome=(("acpc_pass","pineal_tre") if history else ("pineal_tre","pmj_tre"))[group]
        rate=outcome=="acpc_pass"
        title={"acpc_pass":tr("AC–PC 达标率（%）","AC–PC pass rate (%)"),"pineal_tre":tr("松果体（mm）","Pineal gland (mm)"),
               "pmj_tre":tr("中脑脑桥交界（mm）","Pontomesencephalic junction (mm)")}[outcome]
        z.text(x,148,title,16.4,True)
        z.line(x,166,x+521,166)
        for j,g in enumerate(COHORTS):
            o=x+264*j
            z.text(o+129,188,cohort(g),12.8,True,SUB,"center",limit=251)
            bs=[BAR[scene,g,outcome,k] for k in methods]
            xs,ys=z.vert(o+32,o+248,419,163,100 if rate else 20,25 if rate else 5,bs,colors,55)
            r=test(scene,g,outcome,methods[1],methods[0])
            bracket=min(ys(b["ci_boot_high"]) for b in bs)-21
            if min(abs(bracket-ys(v)) for v in np.linspace(0,100 if rate else 20,5))<6:bracket-=9
            z.bracket(*xs,bracket,r)
            for i,b in enumerate(bs):
                z.text(xs[i],438,labels[i],12.7,True,SUB,"center",limit=103)
                z.text(xs[i],462,num(b["mean"],1 if rate else 2)+("%" if rate else ""),16,True,INK,"center")
            z.line(o+5,481,o+250,481)
            unit=tr(" 个百分点"," pp") if rate else " mm"
            z.text(o+130,505,"Δ  "+num(r["delta"],2,True)+unit,15.5,True,ACC,"center")
            z.text(o+130,531,"t("+str(r["df"])+") = "+num(r["t"])+"     "+tr("原始 p","Raw p")+" = "+pv(r["p_raw"]),12.4,False,SUB,"center",limit=248)
    z.line(576,137,576,551)
    if history:
        z.bottom(tr("差值为新头位减旧头位。柱为均值，误差线为按人重采样的 95% 区间。括号上方为四项比较经 Holm 校正的双侧配对 t 检验 p 值。",
                    "Change is new minus old. Bars show means with participant bootstrap 95% CIs. Brackets show two-sided paired t tests with Holm adjustment across four contrasts."),
                 tr("AC–PC 达标要求层面夹角 ≤5° 且法向偏移 ≤3 mm。两轮松果体定位均用相同的间接定位代码，旧头位结果为事后重放。",
                    "AC–PC requires angle ≤5° and normal shift ≤3 mm. The same indirect planner was replayed on the old poses. Non-significance does not establish equivalence."))
    else:
        z.bottom(tr("差值为间接定位减直接迁移。柱为均值，误差线为按人重采样的 95% 区间。括号上方为 28 项补充比较中经 Holm 校正的双侧配对 t 检验 p 值。",
                    "Difference is indirect minus direct. Bars show means with participant bootstrap 95% CIs. Brackets show Holm p for two-sided paired t tests across 28 supplementary contrasts."),
                 tr("直接迁移只在评分时使用图谱标志。两种方法均与个体人工点比较。配对差不能拆解为各误差来源的绝对大小。",
                    "The atlas point was available for scoring only. Both predictions were assessed against individual manual landmarks. Differences do not isolate individual error sources."))
    z.save("pose_comparison" if history else "indirect_vs_direct")

def methods_for(target):
    pmj=target=="pmj"
    z=Slide(4 if pmj else 3,tr("补充比较   /   五种定位方式","Supplementary   /   Five methods"),
          tr("中脑脑桥交界的定位误差与命中率","Localization at the pontomesencephalic junction") if pmj else
          tr("松果体的定位误差与命中率","Pineal localization error and hit rate"),
          tr("命中指三维距离不超过 5 mm。每项检验将完整 Agent 与该行方法配对比较。两列中的误差线均为按人重采样的 95% 区间。",
             "A hit is a 3D distance ≤5 mm. Each row is paired with the full agent. Whiskers show participant bootstrap 95% CIs for the means."))
    methods=["anchor","prior","agent","rigid","labelled"]
    z.text(44,148,tr("方法","Method"),13.8,True)
    for i,(metric,cap) in enumerate([("tre",30 if pmj else 20),("within5",100)]):
        x=211+482*i
        wd=247
        name=tr("平均误差（mm）↓","Mean error (mm) ↓") if i==0 else tr("5 mm 命中率（%）↑","5 mm hit rate (%) ↑")
        z.text(x,148,name,14.6,True)
        z.text(x+316,148,tr("均值","Mean"),12.6,True,SUB,"right")
        z.text(x+416,148,"Holm p",12.6,True,SUB,"right")
        for value in np.linspace(0,cap,4 if cap==30 else 5):
            xpos=x+value/cap*wd
            z.text(xpos,170,str(int(value)),11.4,False,SUB,"center")
        for j,g in enumerate(COHORTS):
            y0=193+j*194
            if i==0:
                z.rect(44,y0-12,1064,25,FAINT,0)
                z.text(52,y0,cohort(g),13,True)
            for value in np.linspace(0,cap,4 if cap==30 else 5):
                xpos=x+value/cap*wd
                z.line(xpos,y0+18,xpos,y0+161,RULE if not value else GRID,.8)
            for im,m in enumerate(methods):
                y=y0+32+im*29.5
                if i==0:
                    if m=="agent":z.rect(44,y-13,1064,26,PALE,0)
                    z.text(51,y,method(m,target),13.3,m=="agent",ACC if m=="agent" else INK,limit=151)
                s=BAR["methods",g,target+"_"+metric,m]
                z.hbar(x,y,wd,s,cap,COL[m])
                z.text(x+316,y,num(s["mean"],1 if i else 2),13.8,True,INK,"right")
                p=None if m=="agent" else test("methods",g,target+"_"+metric,"agent",m)["p_holm"]
                lbl=tr("参照","Reference") if m=="agent" else pv(p)
                z.text(x+416,y,lbl,12.6,p is not None and p<.05,ACC if p is not None and p<.05 else SUB,"right",limit=94)
    z.line(648,135,648,177)
    if pmj:
        z.bottom(tr("双侧配对 t 检验的 p 值在 28 项补充比较内做 Holm 校正。仅解剖关系和完整 Agent 的 5 mm 命中率逐人相同，配对差无变异。",
                    "Two-sided paired t tests use Holm adjustment across 28 supplementary contrasts. N/E indicates zero variance in paired differences for the 5 mm hit rate."),
                 tr("A* 在 4 次刚性配准未返回结果时使用了补救步骤。直接迁移仅作评分对照。各组保留全部受试者及头位。", 
                    "A* includes recovery for four failed rigid registrations. Direct transfer is a scoring control. All participants and poses were retained."))
    else:
        z.bottom(tr("双侧配对 t 检验。完整 Agent 与仅后连合、仅解剖关系的误差比较沿用四项原定检验校正。其余比较在 28 项补充比较内做 Holm 校正。",
                    "Paired t tests are two-sided. Error vs PC or relation only uses the four planned Holm tests. The other tests use the 28-contrast supplementary Holm family."),
                 tr("A* 在 4 次刚性配准未返回结果时使用了补救步骤。直接迁移仅作评分对照。绿色粗体 p 值小于 0.05，不代表效果方向。", 
                    "A* includes recovery for four failed rigid registrations. Direct transfer is a scoring control. Bold p values are below 0.05 and do not show direction."))
    z.save(target+"_methods")

def controls():
    z=Slide(5,tr("事后对照   /   LHSCPD 增强组","Post hoc   /   LHSCPD post-contrast"),
            tr("模板选择与模拟扫描零点对定位结果的影响","Template selection and simulated scan centering"),
            tr("40 人，120 个头位。B 权重与规划 C 固定，使用相同的随机扰动与噪声。改变零点时重新采集三片定位像。",
               "40 participants, 120 poses. The same B weights, strategy C, pose draws and noise were used. Moving the origin requires new simulated scouts."))
    modes=["new_auto","new_t1","grid_auto","grid_t1"]
    names=[tr("松果体平均误差（mm）↓","Mean pineal error (mm) ↓"),
           tr("松果体 5 mm 命中率（%）↑","Pineal hit rate at 5 mm (%) ↑"),
           tr("AC–PC 达标率（%）↑","AC–PC pass rate (%) ↑")]
    for j,signal in enumerate(("pineal_tre","pineal_within5","acpc_pass")):
        x=44+360*j
        z.text(x+174,151,names[j],15.6,True,INK,"center",limit=345)
        bs=[BAR["controls","LHSCPD",signal,m] for m in modes]
        xs,ys=z.vert(x+32,x+342,355,171,20 if j==0 else 100,5 if j==0 else 25,
                     bs,[COL[k] for k in modes],46)
        for i,b in enumerate(bs):
            z.text(xs[i],374,method(modes[i]),12,True,SUB,"center",limit=76)
            z.text(xs[i],398,num(b["mean"],2 if j==0 else 1)+("" if j==0 else "%"),
                   14.8,True,INK,"center")
            if i>0:
                r=test("controls","LHSCPD",signal,modes[i],"new_auto")
                yy=461+(i-1)*27
                if j==0:z.text(49,yy,method(modes[i]),12.9,True)
                col=192+j*309
                unit=" mm" if j==0 else tr(" 个百分点"," pp")
                z.text(col+109,yy,num(r["delta"],2,True)+unit,13,True,INK,"right")
                z.text(col+254,yy,"p = "+pv(r["p_holm"]),12.8,False,SUB,"right")
        if j<2:z.line(x+354,139,x+354,405)
    z.rect(44,417,1064,28,FAINT,0)
    z.text(49,431,tr("相对原始设置","vs original"),12.7,True)
    for j,name in enumerate([tr("误差变化","Error change"),tr("5 mm 命中率变化","Hit rate change"),tr("AC–PC 达标率变化","Pass rate change")]):
        col=192+j*309
        z.text(col+109,431,name,12.4,True,SUB,"right",limit=145)
        z.text(col+254,431,"Holm p",12.4,True,SUB,"right")
    z.line(44,534,1108,534)
    z.text(44,555,tr("原始设置使用文件原点与自动模板。指定 T1 使用已知的模拟源序列，改零点使用图像网格中心。两项均改属于事后模拟条件。",
                     "Original uses the file origin and automatic routing. T1 uses the known source contrast. Centering uses the image grid midpoint. These are post hoc simulations."),
          12.7,False,SUB,limit=1064)
    z.bottom(tr("柱为均值，误差线为按人重采样的 95% 区间。表中均与原始设置做双侧配对 t 检验，p 值在 40 项控制条件比较内做 Holm 校正。",
                "Bars show means with participant bootstrap 95% CIs. Two-sided paired t tests compare each condition with the original. Holm adjustment covers 40 control contrasts."),
             tr("5 mm 命中按三维距离计算。AC–PC 达标要求层面夹角 ≤5° 且法向偏移 ≤3 mm。调整模拟条件的结果不能替代原始评估。",
                "Hits use a 3D distance ≤5 mm. AC–PC requires angle ≤5° and normal shift ≤3 mm. Altered simulation conditions are separate from the original evaluation."))
    z.save("lhscpd_controls")

def contrasts():
    z=Slide(6,tr("事后对照   /   配对差与区间","Post hoc   /   Paired differences"),
        tr("增强组的三维误差变化与配对 t 检验","Paired changes in 3D error in the post-contrast cohort"),
        tr("LHSCPD 1.5 T，40 人。用左侧条件的误差减去右侧条件的误差。负数表示左侧条件下平均更接近人工标志。",
           "LHSCPD 1.5 T, n = 40. Error in the first condition minus error in the second. Negative values favor the first condition."))
    header=[(46,tr("比较条件","Conditions"),"left"),(411,tr("均值差（mm）","Difference (mm)"),"center"),
            (752,tr("差值及 95% 区间","Difference [95% CI]"),"right"),(847,"t (39)","right"),
            (967,tr("原始 p","Raw p"),"right"),(1103,"Holm p","right")]
    for x,label,align in header:z.text(x,145,label,12.8,True,SUB,align)
    conv=lambda v:310+226*(v+18)/30
    for v in [-18,-12,-6,0,6,12]:z.text(conv(v),164,num(v,0),11.3,False,SUB,"center")
    keys=[("new_t1","new_auto"),("grid_auto","new_auto"),("grid_t1","new_auto"),
          ("grid_auto","new_t1"),("grid_t1","new_t1"),("grid_t1","grid_auto")]
    for i,signal in enumerate(["pineal_tre","pmj_tre"]):
        y0=185+i*193
        z.rect(44,y0-11,1064,23,FAINT,0)
        z.text(50,y0,tr("松果体","Pineal gland") if i==0 else tr("中脑脑桥交界","Pontomesencephalic junction"),13,True)
        for v in [-18,-12,-6,0,6,12]:z.line(conv(v),y0+15,conv(v),y0+171,RULE if v==0 else GRID,1.2 if v==0 else .8)
        for j,(L,R) in enumerate(keys):
            r=test("controls","LHSCPD",signal,L,R)
            y=y0+30+25.7*j
            z.text(49,y,method(L)+"  −  "+method(R),12.9,False,INK,limit=238)
            l,h=conv(r["ci_t_low"]),conv(r["ci_t_high"])
            assert l>=conv(-18) and h<=conv(12),(l,h,r)
            z.line(l,y,h,y,SUB,1.55,3)
            for x in (l,h):z.line(x,y-3,x,y+3,SUB,1.15,3)
            z.rect(conv(r["delta"])-3.7,y-3.7,7.4,7.4,TEAL if r["p_holm"]<.05 else SLATE,4)
            for x,txt,bold in ((752,effect(r),True),(847,num(r["t"]),False),(967,pv(r["p_raw"]),False),(1103,pv(r["p_holm"]),r["p_holm"]<.05)):
                z.text(x,y,txt,12.9,bold,ACC if x==1103 and bold else INK,"right",limit=193 if x==752 else 105)
    z.bottom(tr("横线是均值差的未校正 95% 配对 t 区间。双侧 p 值在 40 项控制条件比较内做 Holm 校正，绿色粗体表示校正后 p < 0.05。",
                "Lines are unadjusted 95% paired t intervals. Two-sided p values use Holm adjustment across 40 control contrasts. Bold teal values indicate adjusted p < 0.05."),
             tr("仅指定 T1 固定匹配模板。仅改零点使用图像网格中心重新采集。全部比较复用同一批人，结果用于解释已观察到的偏差。",
                "T1 only fixes the matching template. Center only reacquires scouts at the grid center. All comparisons reuse the same participants and are exploratory."))
    z.save("lhscpd_paired_tests")

def main():
    global LANG
    parser=argparse.ArgumentParser()
    parser.add_argument("--lang",choices=["zh","en","both"],default="both")
    parser.add_argument("--only",type=int,nargs="+",default=range(1,8))
    args=parser.parse_args()
    sections=[primary,twins,lambda:methods_for("pineal"),lambda:methods_for("pmj"),controls,contrasts,lambda:twins(True)]
    for LANG in (["zh","en"] if args.lang=="both" else [args.lang]):
        for j,section in enumerate(sections,1):
            if j in args.only:section()

if __name__=="__main__":main()
