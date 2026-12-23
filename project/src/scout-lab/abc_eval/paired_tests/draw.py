"""The four overview panels with adjusted p values, plus a full 10-comparison table."""
import json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'plots'))
import figures as f
from figures import t,tx,line,rect,number,INK,ACC,SUB,GRID,FOG,COL,LABEL,WHITE
f.HOME=HERE
ALL=json.loads((HERE/'results'/'comparisons.json').read_text(encoding='utf-8'))
R=[r for r in ALL if r['holm_family']=='overview']
KEYS=list(dict.fromkeys(r['series'] for r in R))
assert len(R)==10 and len(KEYS)==4
def pstr(v):
    if v<.0001:
        a,b=f'{v:.2e}'.split('e')
        return a+'e'+str(int(b)).replace('-','−')
    return f'{v:.4f}'
def page(name,subtitle):
    z=f.plt.figure(figsize=(16,9),dpi=100,facecolor=WHITE)
    z._title_string=name
    tx(z,42,29,t('MRI   /   配对 t 检验','MRI    /    PAIRED t TESTS'),13.5,True,ACC)
    tx(z,1110,29,t('探索性分析    ·    双侧检验    ·    10 项比较统一做 Holm 校正',
                       'Exploratory analysis    ·    Two-sided tests    ·    Holm adjustment across 10 comparisons'),12.8,False,SUB,'right')
    line(z,42,49,1110,49)
    tx(z,42,80,name,25,True,INK,maxw=1067)
    if subtitle:tx(z,42,115,subtitle,14.2,False,SUB,maxw=1067)
    return z
def bracket(z,x1,x2,y,value):
    line(z,x1,y,x2,y,SUB,1.1)
    for x in [x1,x2]:line(z,x,y,x,y+6,SUB,1.1)
    label='p < 0.001' if value<.001 else 'p = '+pstr(value)
    tx(z,(x1+x2)*.5,y-13,label,12.4,True,ACC if value<.05 else INK,'center')
def overview():
    z=page(t('脑 MRI 定位与规划的受试者内比较','Within-participant comparisons of MRI localization and planning'),None)
    for start,caption,methods in [(42,t('配准方法    /    58 人','Registration    /    58 participants'),f.REG),
                                   (601,t('规划策略    /    UNC 10 人','Planning    /    10 UNC participants'),f.PLAN)]:
        tx(z,start,122,caption,16.2,True,INK)
        left=start
        for m,names in zip('ABC',methods):
            rect(z,left,149,10,10,COL[m])
            obj=tx(z,left+16,154,m+'  '+t(*names),13,True,LABEL[m])
            left+=40+obj.get_window_extent(z.canvas.get_renderer()).width*72/z.dpi
        assert left<start+543
        line(z,start,174,start+508,174)
    line(z,575,107,575,544,GRID)
    headers=[t('AC–PC 达标率（%）↑','AC–PC pass rate (%) ↑'),t('视野角点 RMS（mm）↓','FOV corner RMS (mm) ↓'),
             t('5 mm 相对目标含量（%）↑','Relative 5 mm content (%) ↑'),t('推荐层偏移（mm）↓','Slice offset (mm) ↓')]
    for j,x in enumerate([42,305,601,864]):
        width=245
        tx(z,x+width/2,196,headers[j],14.5,True,INK,'center',maxw=width-6)
        key=KEYS[j]
        methods=f.D[key]['methods']
        top,bottom=251,432
        if j%2==1:
            ceil=90 if j==1 else 7
            ticks=[0,20,40,60,80] if j==1 else [0,2,4,6]
            ax=f.box_columns(z,x+3,width-3,key,ceil,ticks,bottom=bottom,top=top,dense=True)
        else:
            ax=f.axframe(z,x,width,top,bottom,(-.5,len(methods)-.5),(0,102),[0,25,50,75,100])
            for i,m in enumerate(methods):
                s=methods[m]
                ax.bar(i,s['mean'],width=.58,color=COL[m],edgecolor='none',zorder=3)
                f.err(ax,i,*s['ci'],span=.095)
                mid=f.xfig(ax,i)
                tx(z,mid,bottom+18,m,14.7,True,LABEL[m],'center')
                tx(z,mid,bottom+44,number(s['mean'],2),15.1,True,INK,'center')
                tx(z,mid,bottom+69,number(s['median'],2),12.8,False,SUB,'center')
            left=f.xfig(ax,-.5)-4
            tx(z,left,bottom+44,t('均值','Mean'),11.6,False,SUB,'right')
            tx(z,left,bottom+69,t('中位数','Median'),11.6,False,SUB,'right')
        contrast='B-A' if j<2 else 'C-A'
        test=next(r for r in R if r['series']==key and r['contrast']==contrast)
        bracket(z,f.xfig(ax,0),f.xfig(ax,1 if j<2 else 2),238,test['p_holm'])
        u=t(' 个百分点',' pp') if test['units']=='pp' else ' mm'
        tx(z,x+width/2,532,contrast.replace('-',' − ')+'    '+number(test['delta'],2,True)+u,13.25,True,ACC,'center')
    f.foot(z,t('括号标出所比较的两种方法，图中 p 值均已校正。配准达标以全脑 C 为参考。规划策略共用配准 B，重复定位偏差越小越好。',
               'Brackets mark the selected pairs and show Holm-adjusted p values. Pass rates use C as reference. Plans use registration B. Smaller offsets indicate better repeatability.'),
            t('每人等权。柱为均值和按人重采样的 95% 区间。箱线图每点一人，箱体为中间 50%，横线为中位数，须按 1.5 倍四分位距计算。箭头表示更优的方向。',
              'Bars show means and participant bootstrap 95% intervals. Boxes show quartiles and medians with 1.5 IQR whiskers. One dot per participant. Arrows indicate the preferred direction.'))
    f.save(z,'01_paired_overview')
def details():
    z=page(t('脑 MRI 配准与规划的 10 项配对比较','Ten paired comparisons of MRI registration and planning'),
           t('差值按前者减后者计算。达标率和目标含量越高越好，视野角点偏差和推荐层偏移越低越好。',
             'Differences subtract the second method from the first. Higher pass rates and target content are preferable. Lower RMS and slice offset are preferable.'))
    titles=[t('指标','Measure'),t('比较','Pair'),t('平均差','Mean diff.'),t('95% 置信区间','95% CI'), 't',t('原始 p','Raw p'),t('Holm 校正 p','Holm p')]
    col=[42,340,481,646,803,946,1107]
    align=['left','center','right','center','right','right','right']
    widths=[245,85,102,207,65,122,135]
    line(z,42,136,1110,136)
    for i,s in enumerate(titles):tx(z,col[i],154,s,13,True,SUB,align[i],maxw=widths[i])
    groups=[(191,t('配准    ·    58 人，df = 57        A  三片刚性配准        B  三片模型配准        C  全脑配准',
                   'Registration    ·    58 participants, df = 57           A  3-slice rigid           B  3-slice learned           C  Full volume')),
            (342,t('规划    ·    UNC 10 人，df = 9        A  图谱直接迁移        B  重选推荐层        C  三片搜索目标',
                   'Planning    ·    10 UNC participants, df = 9           A  Atlas transfer           B  Slice reselection           C  3-slice search'))]
    for y,s in groups:
        rect(z,41,y-16,1070,32,FOG)
        tx(z,51,y,s,13.5,True,INK,maxw=1048)
    name=[t('AC–PC 达标率（百分点）','AC–PC pass rate (pp)'),t('视野角点 RMS（mm）','FOV corner RMS (mm)'),
           t('5 mm 目标含量（百分点）','Relative 5 mm content (pp)'),t('推荐层偏移（mm）','Repeat slice offset (mm)')]
    for i,r in enumerate(R):
        y=224+i*28 if i<=3 else 375+(i-4)*29
        index=KEYS.index(r['series'])
        new=i==0 or r['series']!=R[i-1]['series']
        if new and i not in [0,4]:line(z,42,y-14,1110,y-14,GRID,.85)
        p=5 if 0<abs(r['delta'])<.001 else 2
        values=[name[index] if new else '',r['contrast'].replace('-',' − '),number(r['delta'],p,True),
                '['+number(r['lower95'],p,True)+',  '+number(r['upper95'],p,True)+']',
                number(r['t'],2),pstr(r['p_raw']),pstr(r['p_holm'])]
        for j,s in enumerate(values):
            if not s:continue
            sig=r['p_holm']<.05 and j==6
            tx(z,col[j],y,s,13.4 if j!=3 else 13.0,j in [0,2] or sig,ACC if sig else INK,align[j],maxw=widths[j])
    f.foot(z,t('绿色粗体表示校正后 p < 0.05。AC–PC 达标率以 C 为参考，只检验 B 和 A。其余三项指标均比较全部三对方法。',
               'Bold teal values indicate Holm p < 0.05. Pass rates use C as the reference and only compare B with A. All pairs are tested for the remaining outcomes.'),
           t('区间为未校正的双侧配对 t 区间，可能与校正后 p 值给出不同判断。百分率差用百分点表示。10 项比较来自原总图，属于事后探索。',
             'Intervals are unadjusted, two-sided paired t intervals and can differ from the adjusted test decision. Rate differences are in percentage points (pp). The analysis is post hoc.'))
    f.save(z,'02_paired_tests')
if __name__=='__main__':
    for lang in ('zh','en'):
        f.LANG=lang
        overview()
        details()
