"""Regenerate presentation-scale figures from data/series.json. No image data or network needed."""
import argparse, json, os
from pathlib import Path
from functools import lru_cache
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt, font_manager as fm
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
from matplotlib.colors import to_rgb
from matplotlib.ticker import FuncFormatter

HOME=Path(__file__).resolve().parent
D=json.loads((HOME/'data'/'series.json').read_text(encoding='utf-8'))
W,H=1152,648
INK='#152C3D'
SUB='#43586B'
DIM='#52677A'
GRID='#DCE4EA'
FOG='#F3F6F8'
BLACK='#173346'
WHITE='#FFFFFF'
COL={'A':'#B85D20','B':'#007F79','C':'#5364BB'}
LABEL={'A':'#974208','B':'#006C66','C':'#404E9F'}
ACC='#006F69'
LANG='zh'
FONTS=None
REG=(('三片刚性配准','3-slice rigid'),('三片模型配准','3-slice learned'),('全脑配准','Full volume'))
PLAN=(('图谱直接迁移','Atlas transfer'),('重选推荐层','Slice reselection'),('三片搜索目标','3-slice search'))
mpl.rcParams.update({'svg.fonttype':'path','svg.hashsalt':'scout-abc-2026','axes.unicode_minus':False,
 'lines.solid_capstyle':'butt','savefig.facecolor':WHITE,'text.usetex':False,'figure.max_open_warning':10})

def t(zh,en):return zh if LANG=='zh' else en
def number(x,p=1,signed=False):
    z=round(float(x),p)
    if abs(z)<.5*10**-p:z=0
    return (('+' if signed and z>0 else '')+f'{z:.{p}f}').replace('-','−')
def ci_label(delta,prec=2):
    return number(delta['mean'],prec,True)+'  ['+', '.join(number(f,prec,True) for f in delta['ci'])+']'
def tint(c,amount=.20):
    return tuple(1-(1-f)*amount for f in to_rgb(c))
@lru_cache
def font_file(lang,b):
    explicit=os.environ.get(('SCOUT_ZH_' if lang=='zh' else 'SCOUT_EN_')+('BOLD' if b else 'FONT'))
    if explicit:return explicit
    name=t('msyhbd.ttc' if b else 'msyh.ttc','arialbd.ttf' if b else 'arial.ttf')
    path=Path('C:/Windows/Fonts')/name
    if path.is_file():return str(path)
    families=(['Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','PingFang SC','WenQuanYi Micro Hei']
               if lang=='zh' else ['Arial','Liberation Sans','DejaVu Sans'])
    for family in families:
        try:return fm.findfont(fm.FontProperties(family=family,weight='bold' if b else 'normal'),fallback_to_default=False)
        except ValueError:pass
    raise RuntimeError(f'Please set a font path for {lang}. See README.md')
@lru_cache
def fp(sz,b=False,lang='en'):
    return fm.FontProperties(fname=font_file(lang,b),size=sz)
def tx(fig,x,y,s,size=14,bold=False,color=INK,ha='left',maxw=None,**kwargs):
    a=fig.text(x/W,1-y/H,s,va='center',ha=ha,fontproperties=fp(size,bold,LANG),color=color,**kwargs)
    if maxw is not None:
        bb=a.get_window_extent(fig.canvas.get_renderer())
        used=bb.width*72/fig.dpi
        if used>maxw:
            adjusted=size*maxw/used
            if adjusted<10.4:raise ValueError((s,adjusted))
            a.set_fontsize(adjusted)
    return a
def line(fig,x,y,x2,y2,color=GRID,lw=1):
    fig.add_artist(Line2D([x/W,x2/W],[1-y/H,1-y2/H],color=color,lw=lw,transform=fig.transFigure))
def rect(fig,x,y,w,h,c):
    fig.add_artist(Rectangle((x/W,1-(y+h)/H),w/W,h/H,facecolor=c,edgecolor='none',transform=fig.transFigure))
def base(idx,title,sub,plan=False,n=3):
    fig=plt.figure(figsize=(16,9),dpi=100,facecolor=WHITE)
    title=tx(fig,42,82,title,26 if LANG=='zh' else 27,True,maxw=1068)
    fig._title_string=title.get_text()
    head=t('切片规划','SLICE PLANNING') if plan else t('图像配准','REGISTRATION')
    tx(fig,42,31,f'MRI   /   {head}     {idx:02d}',13,True,ACC)
    right=1110
    items=PLAN if plan else REG
    for m,names in list(zip('ABC',items))[:n][::-1]:
        obj=tx(fig,right,31,m+'  '+t(*names),13.2,True,LABEL[m],'right')
        textw=obj.get_window_extent(fig.canvas.get_renderer()).width*72/fig.dpi
        rect(fig,right-textw-18,25.5,11,11,COL[m])
        right-=textw+54
    assert right>230
    line(fig,42,51,1110,51)
    tx(fig,42,121,sub,15.3,False,SUB,maxw=1065)
    return fig
def foot(fig,a,b):
    line(fig,42,554,1110,554)
    tx(fig,42,582,a,14.1,True,INK,maxw=1065)
    tx(fig,42,613,b,12.65,False,SUB,maxw=1065)
def section(fig,x,width,index,title,note='',y=167):
    tx(fig,x,y,index,13,True,ACC)
    tx(fig,x+34,y,title,16.5,True,INK,maxw=width-34)
    if note:tx(fig,x,y+27,note,12.8,False,SUB,maxw=width)
def axframe(fig,start,width,top,bottom,xlim,ylim,yticks,plottext=True):
    # start, width include a gutter for tick labels
    x0=start+37
    x1=start+width-5
    ax=fig.add_axes((x0/W,1-bottom/H,(x1-x0)/W,(bottom-top)/H),facecolor='none')
    ax._geo=(x0,x1,top,bottom)
    for spine in ax.spines.values():spine.set_visible(False)
    ax.set_axisbelow(True)
    ax.set_xticks([])
    ax.set_yticks(yticks)
    ax.set_ylim(*ylim)
    ax.set_xlim(*xlim)
    ax.yaxis.grid(True,color=GRID,lw=.86)
    ax.tick_params(axis='both',length=0,pad=7,labelcolor=DIM)
    if not plottext:ax.set_yticklabels([])
    for tick in ax.get_yticklabels():tick.set_fontproperties(fp(12.2,False,LANG))
    ax.axhline(0,color='#9FAFBC',lw=1.0,zorder=1,clip_on=False)
    return ax
def xfig(ax,x):
    x0,x1,*_=ax._geo
    lo,hi=ax.get_xlim()
    return x0+(x-lo)*(x1-x0)/(hi-lo)
def lab(ax,x,y,s,bold=True,color=INK,size=12.4):
    ax.text(x,y,s,ha='center',va='bottom',fontproperties=fp(size,bold,LANG),color=color,clip_on=False,zorder=6)
def err(ax,x,lo,hi,span=.054):
    ax.vlines(x,lo,hi,lw=1.2,color=BLACK,zorder=4)
    ax.hlines([lo,hi],x-span,x+span,lw=1.2,color=BLACK,zorder=4)
def bars(fig,start,width,keys,names,under=None,top=212,bottom=467,order=None,fmt=1,emphasis=None,soft_last=False):
    groups=[D[k] for k in keys]
    cnt=len(groups)
    methods=order or list(groups[0]['methods'])
    nm=len(methods)
    ax=axframe(fig,start,width,top,bottom,(-.5,cnt-.5),(0,113),[0,25,50,75,100])
    if soft_last:
        ax.axvspan(cnt-1.49,cnt-.5,facecolor=FOG,zorder=-1)
    within=.73 if nm==2 else .79
    step=within/nm
    for j,(g,title) in enumerate(zip(groups,names)):
        for i,m in enumerate(methods):
            s=g['methods'][m]
            x=j+(i-(nm-1)/2)*step
            ax.bar(x,s['mean'],width=step*.81,color=COL[m],linewidth=0,zorder=3)
            if s['ci']:
                err(ax,x,*s['ci'],step*.145)
            y=(s['ci'] or [0,s['mean']])[1]
            lab(ax,x,y+1.95,number(s['mean'],fmt),True,LABEL[m],12.7 if nm==2 else 12.1)
        xx=xfig(ax,j)
        tx(fig,xx,bottom+22,title,13.7,True,INK,'center',maxw=(width-45)/cnt-4)
        text=under[j] if under is not None else f"n = {g['people']}"
        if text:tx(fig,xx,bottom+47,text,12.3,False,DIM,'center',maxw=(width-40)/cnt-3)
    return ax
def jitter(v,range_,radius=.14,seed=60):
    # Deterministic horizontal separation, never move an observation along the value axis.
    v=np.asarray(v)
    order=np.argsort(v,kind='stable')
    x=np.zeros(len(v))
    choices=np.array([0]+[z*i for i in range(1,5) for z in (1,-1)])*radius/4
    rng=np.random.default_rng(seed)
    for i,ix in enumerate(order):
        near=order[:i]
        close=near[abs(v[near]-v[ix])<.026*range_]
        scores=[np.sum((x[close]-a)**2<(radius/4*1.06)**2) for a in choices]
        x[ix]=choices[np.argmin(np.array(scores)+abs(choices)*1.1+rng.uniform(0,.07,len(choices)))]
    return x
def box_columns(fig,start,width,key,ceiling,ticks,bottom=445,top=224,dense=False):
    group=D[key]
    methods=list(group['methods'])
    ax=axframe(fig,start,width,top,bottom,(-.5,len(methods)-.5),(-ceiling*.017,ceiling),ticks)
    for i,m in enumerate(methods):
        info=group['methods'][m]
        x=i-.105
        lo,hi=info['low'],info['high']
        col=COL[m]
        bw=.31
        ax.vlines(x,lo,hi,color=col,lw=1.55,zorder=2)
        ax.hlines([lo,hi],x-.093,x+.093,color=col,lw=1.55,zorder=2)
        ax.add_patch(Rectangle((x-bw/2,info['q1']),bw,info['q3']-info['q1'],facecolor=tint(col,.28),ec=col,lw=1.6,zorder=3))
        ax.hlines(info['median'],x-bw/2,x+bw/2,color=INK,lw=2.05,zorder=4)
        pts=info['v']
        ax.scatter(i+.205+jitter(pts,ceiling,radius=.135),pts,s=(14 if len(pts)>20 else 21),
                   c=col,alpha=(.57 if len(pts)>20 else .76),lw=0,zorder=6,clip_on=False)
        mid=xfig(ax,i)
        tx(fig,mid,bottom+18,m,14.7,True,LABEL[m],'center')
        tx(fig,mid,bottom+44,number(info['mean'],2),15.1 if dense else 16.3,True,INK,'center')
        tx(fig,mid,bottom+69,number(info['median'],2),12.8,False,SUB,'center')
    left=xfig(ax,-.5)-4
    tx(fig,left,bottom+44,t('均值','Mean'),11.6,False,SUB,'right')
    tx(fig,left,bottom+69,t('中位数','Median'),11.6,False,SUB,'right')
    return ax
def each_bar(fig,start,width,key,ceiling,ticks,top=218,bottom=459):
    group=D[key]
    ax=axframe(fig,start,width,top,bottom,(-.5,2.5),(0,ceiling),ticks)
    for i,m in enumerate('ABC'):
        info=group['methods'][m]
        x=i-.104
        col=COL[m]
        ax.bar(x,info['mean'],.455,color=col,linewidth=0,zorder=3)
        if info['ci']:err(ax,x,*info['ci'],span=.094)
        pts=info['v']
        ax.scatter(i+.24+jitter(pts,ceiling,.12),pts,s=(16 if len(pts)>20 else 27),
                   color=col,alpha=.64 if len(pts)>20 else .94,lw=0,zorder=5,clip_on=False)
        mid=xfig(ax,i)
        tx(fig,mid,bottom+23,m,14,True,LABEL[m],'center')
        tx(fig,mid,bottom+50,number(info['mean'],2)+('%' if group['unit']=='%' else ''),16.1,True,INK,'center')
    return ax
def save(fig,name):
    dest=HOME/'figures'/LANG
    dest.mkdir(parents=True,exist_ok=True)
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    texts=list(fig.texts)
    for ax in fig.axes:texts+=ax.texts+ax.get_yticklabels()
    boxes=[]
    for a in texts:
        if not a.get_text():continue
        rect=a.get_window_extent(renderer).transformed(fig.transFigure.inverted())
        if rect.x0<0 or rect.x1>1 or rect.y0<0 or rect.y1>1:raise ValueError(('clipping',name,a.get_text(),rect))
        for other,tag in boxes:
            width=min(other.x1,rect.x1)-max(other.x0,rect.x0)
            height=min(other.y1,rect.y1)-max(other.y0,rect.y0)
            if width*W>.5 and height*H>.5:raise ValueError(('label overlap',name,a.get_text(),tag,width*W,height*H))
        boxes.append((rect,a.get_text()))
    fig.savefig(dest/(name+'.png'),dpi=160,metadata={'Title':fig._title_string,'Software':'MRI Scout Lab'})
    fig.savefig(dest/(name+'.svg'),format='svg',metadata={'Title':fig._title_string,'Creator':'MRI Scout Lab','Date':None})
    plt.close(fig)
    print(LANG,name)


def registration():
    fig=base(1,t('三片模型在主测试集上的达标率比刚性配准高 11.7 个百分点',
                 'The learned method gained 11.7 points in overall pass rate'),
             t('以全脑配准 C 为参考，AC–PC 切面夹角 ≤ 5° 且法向偏移 ≤ 3 mm 记为达标。主测含 58 人的 390 次模拟扰动。',
               'Reference C used the full volume. AC–PC agreement required a plane angle ≤ 5° and a normal offset ≤ 3 mm. Main test, 58 people and 390 poses.'),n=2)
    section(fig,42,516,'01',t('各场强的达标率（%）','Pass rate by field strength (%)'),
            t('1.5 T 和 3 T 来自 IXI，7 T 仅含 Leipzig 的 T1w。','IXI at 1.5 T and 3 T. The 7 T group contains Leipzig T1w only.'))
    section(fig,598,512,'02',t('各对比度的达标率（%）','Pass rate by contrast (%)'),
            t('灰底的定量 T1 图是额外测试，不计入总体。','Quantitative T1 maps (shaded) are outside the main test.'))
    bars(fig,42,516,[f'reg/{g}/pass' for g in ('all','1.5T','3T','7T')],[t('主测总体','Overall'),'1.5 T','3 T','7 T'])
    bars(fig,598,512,[f'reg/{g}/pass' for g in ('T1','T2','PD','T1map')],['T1w','T2w','PDw',t('定量 T1','T1 map')],soft_last=True)
    foot(fig,t('按人配对后，B − A 为 +11.7 个百分点，95% 置信区间为 +2.5 至 +20.7。7 T 组为 −4.5 个百分点，区间跨过零。',
               'Paired B − A was +11.7 percentage points (95% CI +2.5 to +20.7). The 7 T estimate was −4.5 points and its interval included zero.'),
         t('柱高为逐人达标率的均值，误差线为按人重采样的 95% 置信区间。对比度组有重复受试者。主测保留 C 提示复核的 107 次扰动。',
           'Bars show means across participants with 95% bootstrap intervals. Contrast groups overlap. All 107 flagged reference poses were retained.'))
    save(fig,'01_registration')
def motion():
    fig=base(2,t('三片模型减小了头动恢复误差和重复定位偏差','The learned method reduced motion errors and improved repeatability'),
             t('58 人均接受相同的三档模拟扰动。前两项用施加的已知运动核对三种方法，第三项在撤销头动后比较同一图像的不同定位结果。',
               'All 58 participants had three simulated poses. The first two panels use known motion. The last compares repeated placements after undoing motion.'))
    items=[
      ('reg/all/movement_deg',t('旋转恢复误差（°）','Rotation error (°)'),t('估计旋转与实际施加旋转的夹角','Estimated versus applied rotation'),23,[0,5,10,15,20]),
      ('reg/all/movement_origin_mm',t('原点位移误差（mm）','Translation error (mm)'),t('在扫描坐标原点计算位移误差','Displacement error at scanner origin'),32,[0,5,10,15,20,25,30]),
      ('reg_repeat/all/corner_rms_mm',t('视野角点偏差（mm）','FOV corner RMS (mm)'),t('三次定位两两配对，计算角点距离均方根','Pairwise RMS distance of FOV corners'),90,[0,20,40,60,80])]
    for i,(key,title,note,hi,ticks) in enumerate(items):
        x=42+367*i
        section(fig,x,334,f'0{i+1}',title,note)
        box_columns(fig,x,334,key,hi,ticks)
    foot(fig,t('误差越小越好。三片模型的平均视野角点偏差比刚性配准小 13.29 mm，配对差值 B − A 的 95% 置信区间为 −18.46 至 −8.33 mm。',
               'Lower is better. Mean FOV corner RMS was 13.29 mm lower with B than A (paired 95% CI for B − A, −18.46 to −8.33 mm).'),
        t('每个点代表一人，保留全部极端值。箱体为第 25 至 75 百分位，横线为中位数，须延伸到 1.5 倍四分位距内最远的观测值。',
          'One dot per participant, including extremes. Boxes show the middle 50%, lines show medians and whiskers extend to the last value within 1.5 IQR.'))
    save(fig,'02_motion_fov')
def planning():
    fig=base(3,t('三种规划策略在不同指标上各有优势','The leading planning strategy varied with the endpoint'),
            t('三种策略共用配准 B 的头位估计和同一切片方向。前两图看推荐层离参考面多远，右图看推荐层附近包含多少目标组织。',
              'All three strategies used the learned registration and the same plane orientation. The first two panels measure distance, the third measures target content.'),True)
    items=[
        ('plan/paper/paper_rms_mm',t('距论文切面的 RMS（mm）','Published plane RMS (mm)'),t('越低越好   ·   3 人，8 个反查切面','Lower is better   ·   3 people, 8 matched panels'),8.5,[0,2,4,6,8]),
        ('plan/HE/actual_mid_offset_mm',t('距实扫中层的偏移（mm）','Acquired midplane offset (mm)'),t('越低越好   ·   1 人，40 次海马 T2 实扫','Lower is better   ·   1 person, 40 T2 sessions'),8.5,[0,2,4,6,8]),
        ('plan/UNC/band_rel_pct',t('5 mm 相对目标含量（%）','Relative 5 mm content (%)'),t('越高越好   ·   UNC 10 人，5 个目标','Higher is better   ·   10 people, 5 UNC targets'),105,[0,25,50,75,100])]
    for i,(key,title,note,hi,ticks) in enumerate(items):
        x=42+367*i
        section(fig,x,334,f'0{i+1}',title,note)
        each_bar(fig,x,334,key,hi,ticks)
    foot(fig,t('论文切面上 A 的平均距离最小，实扫个案中 B 最接近中层。UNC 组的 C 比 A 多包含 2.91 个百分点的目标组织。',
               'A was closest to the published planes, B to the acquired midplane in one case. In UNC, C gained 2.91 points in relative content over A.'),
         t('柱高为均值，点代表个人或单次实扫。前两组仅作描述。右图以同方向最佳 5 mm 窗为分母，误差线为按人重采样的 95% 置信区间。',
           'Bars show means. Dots show people or T2 sessions. The first two comparisons are descriptive. UNC uses the best parallel 5 mm band and 95% bootstrap intervals.'))
    save(fig,'03_planning')
def repeatability():
    fig=base(4,t('三片搜索提高了目标含量，但推荐层位置更不稳定','Target search increased relative content but reduced repeatability'),
             t('UNC 同一组 10 人、5 个目标。左侧两图比较同一图像的不同头位，右侧两图用同一人的 3 T 和 7 T 扫描进行配对。',
               'The same 10 UNC participants and five targets. The two left panels compare poses of the same image. The right panels compare matched 3 T and 7 T scans.'),True)
    for x,header in [(42,t('同一图像，不同头位   ·   300 对','Across simulated poses   ·   300 pairs')),
                     (592,t('同一受试者，3 T 与 7 T   ·   150 对','Across 3 T and 7 T scans   ·   150 pairs'))]:
        tx(fig,x,165,header,16,True,INK,maxw=515)
        line(fig,x,183,x+515,183)
    for i,(x,g,metric,ceiling,ticks) in enumerate([(42,'poses','corner_rms_mm',17,[0,4,8,12,16]),(307,'poses','symmetric_offset_mm',14,[0,3,6,9,12]),
                (592,'fields','corner_rms_mm',17,[0,4,8,12,16]),(857,'fields','symmetric_offset_mm',14,[0,3,6,9,12])]):
        title=t('视野角点 RMS（mm）','FOV corner RMS (mm)') if i%2==0 else t('推荐层偏移（mm）','Slice offset (mm)')
        tx(fig,x+126,205,title,14,True,SUB,'center',maxw=246)
        box_columns(fig,x+3,249,f'stability/{g}/{metric}',ceiling,ticks,bottom=449,top=229,dense=True)
    foot(fig,t('B 只重选层号，因此与 A 的视野相同。与 A 相比，C 的推荐层平均偏移在重复头位下增加 1.40 mm，跨场强时增加 2.46 mm。',
               'B changes the selected slice only, keeping the same FOV as A. Compared with A, C increased slice offset by 1.40 mm across poses and 2.46 mm across fields.'),
        t('偏差越小代表一致性越好。每点为一人的配对均值。箱体为四分位距，横线为中位数，须长按 1.5 倍四分位距规则计算。跨场强使用公开仿射对齐。',
          'Lower values indicate better agreement. Dots show participant means. Boxes show quartiles and medians with 1.5 IQR whiskers. Cross-field pairs use the released affine.'))
    save(fig,'04_plan_repeatability')


def targets():
    fig=base(5,t('重选层对小脑和尾状核的影响方向相反','Slice reselection had opposite effects in the cerebellum and caudate'),
             t('UNC 组 10 人，每人有 3 T 和 7 T 两次扫描。相对含量是推荐层前后各 2.5 mm 内的目标体素数占同方向最佳 5 mm 窗的比例。',
               'All 10 UNC participants had 3 T and 7 T scans. Relative content compares target voxels in the selected 5 mm band with the best parallel 5 mm band.'),True)
    section(fig,42,664,'01',t('各目标的 5 mm 相对含量（%）','Relative content by target (%)'),
            t('每个目标有 60 个配对场景，每人权重相同。','60 matched scenarios per target. Each person carries equal weight.'))
    section(fig,735,375,'02',t('对比 A 的差值（百分点）','Change from A (points)'),
            t('竖线为零，右侧表示目标相对含量增加。','Positive values indicate higher relative content.'))
    keys=['plan/UNC/'+q+'/band_rel_pct' for q in ('caudate','putamen','thalamus','hippocampus','cerebellum')]
    names=t(['尾状核','壳核','丘脑','海马','小脑'],['Caudate','Putamen','Thalamus','Hippocampus','Cerebellum'])
    extra=[t('C − A  ','C − A  ')+number(D[k]['paired']['C-A']['mean'],1,True) for k in keys]
    bars(fig,42,662,keys,names,under=extra)
    x0=820
    ax=fig.add_axes((x0/W,1-472/H,227/W,(472-224)/H),facecolor='none')
    ax.set_xlim(-10,10)
    ax.set_ylim(-.5,2.5)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():spine.set_visible(False)
    ax.set_yticks([])
    ax.set_xticks([-10,-5,0,5,10])
    ax.set_xticklabels(['−10','−5','0','+5','+10'])
    for a in ax.get_xticklabels():a.set_fontproperties(fp(12,False,LANG))
    ax.tick_params(length=0,pad=7,labelcolor=SUB)
    ax.xaxis.grid(True,color=GRID,lw=.8)
    ax.axvline(0,color=SUB,lw=1.3)
    for j,(g,label) in enumerate([('',t('总体','All')),('/3T','3 T'),('/7T','7 T')]):
        d=D['plan/UNC'+g+'/band_rel_pct']
        y=2-j
        tx(fig,735,472-(y+.5)*(472-224)/3,label,13.3,True,INK)
        for pos,m in enumerate('BC'):
            info=d['paired'][m+'-A']
            lo,hi=info['ci']
            yy=y+.148-.296*pos
            yp=472-(yy+.5)*(472-224)/3
            tx(fig,803,yp,m,12.8,True,LABEL[m],'right')
            ax.hlines(yy,lo,hi,color=COL[m],lw=2.6,zorder=2)
            ax.scatter(info['mean'],yy,s=75,c=COL[m],marker='o' if m=='B' else 'D',edgecolor=WHITE,lw=1.0,zorder=3)
            tx(fig,1109,yp,number(info['mean'],2,True),13.1,True,LABEL[m],'right')
    tx(fig,932,518,t('配对差值及 95% 置信区间','Paired differences and 95% intervals'),12.3,False,SUB,'center')
    foot(fig,t('相对 A，B 在小脑增加 14.2 个百分点，在尾状核下降 27.4 个百分点。C 的平均增幅在海马最大，为 9.8 个百分点。',
               'Against A, B gained 14.2 points in the cerebellum and lost 27.4 in the caudate. C had its largest mean gain in the hippocampus (+9.8 points).'),
        t('柱为逐人均值，左图误差线和右图区间均按人重采样。C 在 300 个场景中有 114 个接受搜索结果，其余沿用 A。分组比较未校正多重检验。',
          'Means and 95% intervals use participants as the sampling unit. C accepted 114 of 300 searches and kept A otherwise. Subgroup intervals are unadjusted.'))
    save(fig,'05_targets')
def leiden():
    fig=base(6,t('同一批受试者在不同扫描协议下，配准表现差异明显','Registration performance varied by acquisition protocol'),
             t('Leiden 独立测试，11 人完成全部 9 种采集。三片穿过图像网格中心，每种协议及对比度各有 33 次扰动。按相对 C 的 AC–PC 达标率比较。',
               'Leiden, 11 people with all nine acquisitions and 33 perturbations per acquisition type. Scouts intersect at the image grid center. AC–PC agreement uses C.'),n=2)
    for i,(pr,head) in enumerate([('lf',t('64 mT','64 mT')),('lr',t('3 T 低分辨率','3 T low resolution')),('hr',t('3 T 高分辨率','3 T high resolution'))]):
        x=42+367*i
        section(fig,x,334,f'0{i+1}',head,t('达标率（%）','Pass rate (%)'))
        kk=[f'leiden/grid/{pr}/{q}/pass' for q in ['T1','T2','FLAIR']]
        sub=[t('复核 ','Flag ')+f"{D[k]['reference_flags']}/33" for k in kk]
        bars(fig,x,334,kk,['T1w','T2w','FLAIR'],under=sub)
    foot(fig,t('在 3 T 低分辨率 T1w 上，B 仅 2 次达标，A 有 26 次达标。64 mT 的 FLAIR 有 28 次全脑配准需要复核，解读时应保留这一限制。',
               'On low-resolution 3 T T1w, B passed 2 of 33 poses and A passed 26. For 64 mT FLAIR, 28 of the 33 full-volume references were flagged.'),
         t('柱为逐人均值与 95% 重采样区间。“复核”指全脑参考 C 触发复核的次数。64 mT 文件原点偏离中心约 171 mm，原点测试另列。',
           'Bars show participant means and 95% bootstrap intervals. Flag counts refer to C. The 64 mT header origin was about 171 mm off center and was tested separately.'))
    save(fig,'06_crossfield')
def manual():
    fig=base(7,t('全脑配准与人工标志建立的参考面也有偏差','Full-volume registration also deviated from the landmark reference'),
             t('回顾性复核使用历史留出受试者的人工解剖标志，按夹角 ≤ 5° 且法向偏移 ≤ 3 mm 判断 AC–PC 达标。两组均与主测分开统计。',
               'Retrospective AC–PC review on historical holdouts. Passing required an angle ≤ 5° and a normal offset ≤ 3 mm. Both cohorts are separate from the main test.'))
    for i,(field,caption) in enumerate([('SNSX',t('SNSX  ·  7 T，20 人','SNSX  ·  7 T, 20 people')),('LHSCPD',t('LHSCPD  ·  1.5 T 增强，40 人','LHSCPD  ·  1.5 T enhanced, 40 people'))]):
        x=42+551*i
        section(fig,x,517,f'0{i+1}',caption,t('达标率（%）','Pass rate (%)'))
        g=D[f'manual/{field}/pass']
        ax=axframe(fig,x,517,212,467,(-.53,1.53),(0,113),[0,25,50,75,100])
        for j,(key,cap) in enumerate([('pass',t('对照人工标志','Manual reference')),('c_pass',t('对照全脑 C','Full-volume reference'))]):
            group=D[f'manual/{field}/{key}']
            nm=len(group['methods'])
            step=.242
            for h,(m,s) in enumerate(group['methods'].items()):
                xx=j+(h-(nm-1)/2)*step
                ax.bar(xx,s['mean'],width=step*.83,color=COL[m],linewidth=0,zorder=3)
                err(ax,xx,*s['ci'],step*.15)
                lab(ax,xx,s['ci'][1]+1.7,number(s['mean'],1),True,LABEL[m],12.9)
            tx(fig,xfig(ax,j),489,cap,13.7,True,INK,'center')
            tx(fig,xfig(ax,j),514,t('比较 A、B、C','A, B and C') if not j else t('只比较 A、B','A and B only'),12.3,False,DIM,'center')
    foot(fig,t('在 1.5 T 增强组，全脑 C 对人工参考的达标率为 61.7%。两组人群与扫描方案不同，不能把差距单独归因于场强。',
               'On 1.5 T enhanced scans, C agreed with the landmark reference in 61.7% of poses. Cohorts and protocols differed as well as field strength.'),
         t('人工坐标系由 32 个公开标志构建，未逐例手绘完整视野。柱为逐人均值，误差线为按人重采样的 95% 置信区间。无解计为未达标。',
           'The reference frame used 32 landmarks without manually drawn FOVs. Bars show participant means and 95% bootstrap intervals. Failed estimates counted as misses.'))
    save(fig,'07_manual_reference')
def reference():
    fig=base(8,t('AC–PC 和胼胝体两种基线下，三片模型的总体达标率均更高',
                 'The learned method had higher overall agreement for both baselines'),
             t('主测 58 人，按两种基线分别迁移相同的图谱计划。以全脑配准 C 为参考，夹角 ≤ 5° 且法向偏移 ≤ 3 mm 时达标。',
               'The same 58 participants and atlas plans under two baselines. Passing required a plane angle ≤ 5° and a normal offset ≤ 3 mm relative to C.'),n=2)
    section(fig,42,380,'01',t('两种基线的达标率（%）','Pass rate by baseline (%)'),
        t('误差线为 95% 置信区间。','Whiskers show 95% confidence intervals.'))
    names=['AC–PC',t('胼胝体','Corpus callosum')]
    bars(fig,42,374,['reg/all/pass','reg/all/cc_pass'],names,
         under=[t('B − A  +11.7 个百分点','B − A  +11.7 points'),t('B − A  +12.8 个百分点','B − A  +12.8 points')],bottom=467)
    items=[(459,2,'angle_deg',t('AC–PC 夹角（°）','AC–PC angle (°)'),22,[0,5,10,15,20]),
           (814,3,'normal_offset_mm',t('AC–PC 法向偏移（mm）','AC–PC offset (mm)'),25,[0,5,10,15,20,25])]
    for x,i,k,name,top,ticks in items:
        section(fig,x,292,f'0{i}',name,t('越低越好，每点代表一人。','Lower is better. One dot per person.'))
        box_columns(fig,x,292,'reg/all/'+k,top,ticks)
    foot(fig,t('AC–PC 夹角平均减小 1.24°。法向偏移平均减小 0.37 mm，配对差值 B − A 的 95% 置信区间为 −1.30 至 +0.75 mm。',
               'The mean AC–PC angle fell by 1.24°. The mean normal offset fell by 0.37 mm, with a 95% paired interval of −1.30 to +0.75 mm for B − A.'),
        t('两种基线共享配准结果。柱为逐人均值，区间按人重采样。箱体为第 25 至 75 百分位，中线为中位数，须长按 1.5 倍四分位距规则计算。',
           'Both baselines share the same registration. Bars show participant means with bootstrap intervals. Boxes show quartiles and medians with 1.5 IQR whiskers.'))
    save(fig,'08_anatomical_baselines')
def overview():
    fig=plt.figure(figsize=(16,9),dpi=100,facecolor=WHITE)
    title=t('脑 MRI 自动定位与切片规划','Automated brain MRI localization and slice planning')
    fig._title_string=title
    tx(fig,42,31,t('MRI   /   两组模拟实验','MRI   /   TWO SIMULATION STUDIES'),13.4,True,ACC)
    tx(fig,1110,31,t('每人等权     ·     箭头表示更优的方向','Equal weight per person     ·     Arrows indicate the preferred direction'),12.7,False,SUB,'right')
    line(fig,42,51,1110,51)
    tx(fig,42,83,title,26,True,maxw=1066)
    line(fig,575,115,575,548,GRID)
    for start,caption,methods in [(42,t('配准方法    /    58 人，390 次头位扰动','Registration    /    58 people, 390 perturbed poses'),REG),
                                   (601,t('规划策略    /    UNC 10 人，5 个目标','Planning    /    10 UNC participants, 5 targets'),PLAN)]:
        tx(fig,start,132,caption,17.2,True,INK,maxw=510)
        left=start
        for m,names in zip('ABC',methods):
            rect(fig,left,159,10,10,COL[m])
            labtext=tx(fig,left+16,164,m+'  '+t(*names),13.15,True,LABEL[m])
            left+=40+labtext.get_window_extent(fig.canvas.get_renderer()).width*72/fig.dpi
        assert left<start+540
        line(fig,start,184,start+508,184)
    keys=['reg/all/pass','reg_repeat/all/corner_rms_mm','plan/UNC/band_rel_pct','stability/poses/symmetric_offset_mm']
    headers=[t('AC–PC 达标率（%）↑','AC–PC pass rate (%) ↑'),t('视野角点 RMS（mm）↓','FOV corner RMS (mm) ↓'),
             t('5 mm 相对目标含量（%）↑','Relative 5 mm content (%) ↑'),t('推荐层偏移（mm）↓','Slice offset (mm) ↓')]
    for j,x in enumerate([42,305,601,864]):
        width=245
        tx(fig,x+width/2,209,headers[j],14.1,True,SUB,'center',maxw=width-6)
        key=keys[j]
        d=D[key]
        is_box=j%2==1
        methods=list(d['methods'])
        top,bottom=239,428
        if is_box:
            ceiling=90 if j==1 else 7
            ticks=[0,20,40,60,80] if j==1 else [0,2,4,6]
            box_columns(fig,x+3,width-3,key,ceiling,ticks,bottom=bottom,top=top,dense=True)
        else:
            ax=axframe(fig,x,width,top,bottom,(-.5,len(methods)-.5),(0,102),[0,25,50,75,100])
            for i,m in enumerate(methods):
                s=d['methods'][m]
                ax.bar(i,s['mean'],width=.58,color=COL[m],edgecolor='none',zorder=3)
                err(ax,i,*s['ci'],span=.095)
                mid=xfig(ax,i)
                tx(fig,mid,bottom+18,m,14.7,True,LABEL[m],'center')
                tx(fig,mid,bottom+44,number(s['mean'],2),15.1,True,INK,'center')
                tx(fig,mid,bottom+69,number(s['median'],2),12.8,False,SUB,'center')
            left=xfig(ax,-.5)-4
            tx(fig,left,bottom+44,t('均值','Mean'),11.6,False,SUB,'right')
            tx(fig,left,bottom+69,t('中位数','Median'),11.6,False,SUB,'right')
    for x,s in [(42,t('B 相比 A 的达标率高 11.7 个百分点，视野角点偏差小 13.29 mm。',
                       'B vs A gained 11.7 points in pass rate and reduced corner RMS by 13.29 mm.')),
                (601,t('C 相比 A 的目标含量高 2.91 个百分点，推荐层偏移大 1.40 mm。',
                        'C vs A gained 2.91 points in content and increased slice offset by 1.40 mm.'))]:
        tx(fig,x,534,s,13.5,True,ACC,maxw=508)
    line(fig,42,557,1110,557)
    tx(fig,42,583,t('配准达标以全脑 C 为参考，夹角 ≤ 5° 且法向偏移 ≤ 3 mm。规划共用配准 B。两项重复定位偏差均在撤销已知头动后计算。',
            'Pass criterion relative to full-volume C, angle ≤ 5° and offset ≤ 3 mm. Plans share registration B. Both repeatability measures undo the known motion first.'),
       13.5,False,INK,maxw=1065)
    tx(fig,42,613,t('柱为均值，误差线为按人重采样的 95% 置信区间。箱线图每点代表一人，箱体为中间 50%，横线为中位数，须按 1.5 倍四分位距计算。',
           'Bars show means with 95% participant bootstrap intervals. Boxes show quartiles and medians with 1.5 IQR whiskers. Each dot represents one participant.'),
       12.7,False,SUB,maxw=1065)
    save(fig,'00_overview')
def main():
    global LANG
    p=argparse.ArgumentParser()
    p.add_argument('--lang',choices=['zh','en','both'],default='both')
    p.add_argument('--only',type=int,nargs='+')
    args=p.parse_args()
    funcs=[overview,registration,motion,planning,repeatability,targets,leiden,manual,reference]
    for LANG in (['zh','en'] if args.lang=='both' else [args.lang]):
        for i,fn in enumerate(funcs):
            if not args.only or i in args.only:fn()
if __name__=='__main__':main()
