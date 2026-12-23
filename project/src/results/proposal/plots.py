"""Rebuild the four paired and diagnostic figures from exported tables (no model or MRI needed)."""
from pathlib import Path
import argparse,csv,os,json
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
from matplotlib.colors import LinearSegmentedColormap

BASE=Path(__file__).resolve().parent
SRC=BASE/'out' if (BASE/'out/fov.csv').exists() else BASE
FIGS=BASE.parents[1]/'figures/proposal' if SRC!=BASE else BASE/'figures'
def read(name):
    with (SRC/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def where(rows,**filter):return [r for r in rows if all(r[k]==v for k,v in filter.items())]
def vec(rows,col):return np.array([float(r[col]) for r in rows])
def one(rows,col,**filter):
    selection=where(rows,**filter);assert len(selection)==1
    return float(selection[0][col])
def setup():
    for p in ['C:/Windows/Fonts/msyh.ttc','C:/Windows/Fonts/msyhbd.ttc']:
        if Path(p).exists():fm.fontManager.addfont(p)
    available={r.name for r in fm.fontManager.ttflist}
    font=next((s for s in [os.getenv('CJK_FONT'),'Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','PingFang SC','SimHei','WenQuanYi Zen Hei'] if s in available),None)
    if not font:raise RuntimeError('Install a Simplified Chinese font, then specify its family name in CJK_FONT.')
    mpl.rcParams.update({'font.family':font,'font.size':11.5,'text.color':INK,'axes.labelcolor':INK,'xtick.color':INK,
            'ytick.color':INK,'axes.unicode_minus':False,'axes.titlesize':13.5,'axes.titleweight':'bold','axes.titlepad':12,
            'pdf.fonttype':42,'ps.fonttype':42,'legend.frameon':False,'figure.dpi':120,'axes.linewidth':.8,
            'lines.solid_capstyle':'round','axes.edgecolor':'#A7BBC6','axes.spines.right':False,'axes.spines.top':False,
            'axes.spines.left':False,'xtick.major.size':0,'ytick.major.size':0,'xtick.major.pad':7,'ytick.major.pad':6})
INK='#182F42';GREY='#536B7B';GRID='#D9E4EA';OLD='#527493';NEW='#007D72';RUST='#B94727';GOLD='#C78329'
VIEWS=['axial','sagittal'];VLAB=['轴位','正中矢状位']
METHODS=['keyword','gui','lr','hybrid'];NAMES=['关键词','本地 GUI','逻辑回归','混合规则']
CLASSES=['轴位','矢状位','澄清','转人工']
def grid(a,axis='y'):
    a.set_axisbelow(True);a.grid(axis=axis,color=GRID,linewidth=.78)
def finish(fig,name):
    FIGS.mkdir(exist_ok=True,parents=True)
    for ext in ('png','pdf'):
        fig.savefig(FIGS/(name+'.'+ext),dpi=250,facecolor='white',metadata={'Creator':'Atlas MRI / proposal validation'})
    plt.close(fig)
def bb(a,x,vals,color,width=.42,jitter=.077):
    a.boxplot([vals],positions=[x],widths=width,manage_ticks=False,showfliers=False,patch_artist=True,
        boxprops=dict(facecolor=mpl.colors.to_rgba(color,.12),edgecolor=color,linewidth=1.6),
        medianprops=dict(color=color,linewidth=2.5),whiskerprops=dict(color=color,linewidth=1.35),
        capprops=dict(color=color,linewidth=1.35),zorder=3)
    a.scatter(x+np.random.default_rng(3321).uniform(-jitter,jitter,len(vals)),vals,s=10,
        color=color,alpha=.40,linewidths=0,zorder=2)
def compare(fov):
    fig,axes=plt.subplots(1,2,figsize=(10.4,4.85))
    fig.subplots_adjust(left=.073,right=.992,bottom=.17,top=.875,wspace=.23)
    tick=['固定','自适应'];methods=['fixed','adaptive']
    for i,(v,title) in enumerate(zip(VIEWS,VLAB)):
        a=axes[i];grid(a)
        group=[where(fov,method=k,view=v) for k in methods]
        assert len(group[0])==len(group[1])==125 and [g['id'] for g in group[0]]==[g['id'] for g in group[1]]
        x,y=[vec(g,'mae') for g in group]
        shifts=np.random.default_rng(3321).uniform(-.10,.10,len(x))
        a.plot(np.stack([shifts,1+shifts]),np.stack([x,y]),color='#69869C',alpha=.15,linewidth=.63,zorder=1)
        for j,(c,X) in enumerate(zip([OLD,NEW],[x,y])):
            bb(a,j,X,c,.40,.10)
        a.set_xticks([0,1],[f'{label}   {np.median(X):.2f} mm' for label,X in zip(tick,[x,y])])
        for l,c in zip(a.get_xticklabels(),[OLD,NEW]):l.set_color(c);l.set_weight('bold')
        a.set_xlim(-.47,1.47);a.set_ylim(0,10.42)
        a.set_title(f'{title}    ·    {sum(y<x)}/125 人误差下降',loc='left')
        if not i:a.set_ylabel('四边留量平均绝对误差（mm）',labelpad=9)
    fig.text(.53,.018,'细线连接同一人的两种候选框。箱内横线与下方数字均为中位数，箱体覆盖中间 50% 的人。',ha='center',color=GREY,fontsize=10.7)
    finish(fig,'01_fov_pairs')
def outcomes(fov):
    fig,axes=plt.subplots(1,2,figsize=(10.4,4.52))
    fig.subplots_adjust(left=.06,right=.987,bottom=.19,top=.782,wspace=.22)
    for i,(v,title) in enumerate(zip(VIEWS,VLAB)):
        a=axes[i];grid(a)
        a.set_title(title,loc='left')
        for j,(k,clr,label) in enumerate(zip(['fixed','adaptive'],[OLD,NEW],['固定尺寸','自适应尺寸'])):
            g=where(fov,method=k,view=v)
            h=[int(sum(vec(g,key))) for key in ['all4','cut','wide']]
            cols=a.bar(np.arange(3)+(j-.5)*.35,h,width=.31,color=clr,label=label)
            a.bar_label(cols,labels=[str(q) for q in h],padding=3,fontsize=12,color=clr,fontweight='bold')
        a.set_xticks([0,1,2],['四边合格','发生裁切','留白过多'])
        a.set_ylim(0,139);a.set_yticks([0,25,50,75,100,125])
        if not i:a.set_ylabel('人数（共 125 人）')
    fig.legend(*axes[0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.51,1.008),ncols=2)
    fig.text(.52,.012,'合格要求四边均在 0–10 mm。裁切和留白过多可同时出现，三列不一定相加为 125。',ha='center',color=GREY,fontsize=10.7)
    finish(fig,'02_fov_counts')
def location(fov):
    fig,axes=plt.subplots(1,2,figsize=(10.4,4.2))
    fig.subplots_adjust(left=.085,right=.99,top=.862,bottom=.215,wspace=.22)
    for i,(v,title) in enumerate(zip(VIEWS,VLAB)):
        a=axes[i];g=where(fov,method='adaptive',view=v)
        a.axhspan(0,10,color='#E9F6F4');a.axhline(5,color=NEW,linewidth=1.1,ls='--')
        a.axhline(0,color='#AAAFB7',lw=1)
        labs=['左侧','右侧','前方','后方'] if not i else ['前方','后方','头顶','下方']
        for j,k in enumerate(['left','right','top','bottom']):
            y=vec(g,k);col=RUST if i==1 and j==2 else OLD
            bb(a,j,y,col,.54,.17)
            a.text(j,16.35,f'{np.median(y):.2f}',ha='center',va='center',color=col,fontsize=11.4,fontweight='bold')
        a.set_yticks([-5,0,5,10,15]);a.set_ylim(-6,17.8);a.set_xlim(-.54,3.54)
        a.set_xticks(range(4),labs);a.set_title(title,loc='left')
        if not i:a.set_ylabel('有符号留边（mm）')
    fig.text(.53,.03,'每个点代表 1 人，顶部数字为中位数。绿色带为允许范围，虚线为 5 mm 目标，负值表示裁切。',ha='center',color=GREY,fontsize=10.6)
    finish(fig,'03_fov_margins')
def language(res):
    fig,axes=plt.subplots(1,2,figsize=(10.4,4.0),gridspec_kw={'width_ratios':[1.15,1]})
    fig.subplots_adjust(left=.127,right=.975,bottom=.218,top=.841,wspace=.214)
    y=np.arange(4)
    colors=['#879BA9',OLD,NEW,'#7175A1']
    for i,(a,metric,title) in enumerate(zip(axes,['macro_f1','incorrect_plans'],['四类宏平均 F1   ·   越高越好','本应停止却进入规划   ·   越少越好'])):
        a.set_yticks(y,NAMES if not i else ['']*4)
        a.set_ylim(3.58,-.58);a.set_title(title,loc='left',fontsize=12.6);grid(a,'x')
        vals=[res['methods'][m][metric] for m in METHODS]
        if i==0:
            bars=a.barh(y,vals,height=.49,color=colors,zorder=2)
            for j,(v,m) in enumerate(zip(vals,METHODS)):
                l,h=res['methods'][m]['bootstrap']
                a.plot([l,h],[j,j],color=INK,lw=1.7,marker='|',markersize=9,mew=1.8,zorder=3)
                a.text(h+.023,j,f'{v:.3f}',va='center',fontsize=11.8,fontweight='bold')
            a.set_xlim(0,1.095);a.set_xticks(np.arange(0,1.01,.25),['0','0.25','0.5','0.75','1'])
        else:
            a.set_xlim(-.5,19.72);a.set_xticks([]);a.spines['bottom'].set_visible(False)
            for j,v in enumerate(vals):
                for step in range(20):
                    a.add_patch(Rectangle((step-.38,j-.21),.75,.42,facecolor=RUST if step<v else '#DFE9EF',edgecolor='none'))
                a.text(19.38,j-.307,f'{v} / 20',ha='right',va='bottom',fontsize=10.5,color=RUST,fontweight='bold')
    fig.text(.52,.032,'左图使用全部 40 条合成指令，线段为分层重采样 95% 区间。右图仅看 20 条应澄清或转人工的指令。',ha='center',color=GREY,fontsize=10.55)
    finish(fig,'04_semantics')
def confusion(res):
    fig,axes=plt.subplots(1,2,figsize=(10.4,4.53))
    fig.subplots_adjust(left=.09,right=.985,bottom=.173,top=.85,wspace=.27)
    cm=LinearSegmentedColormap.from_list('ok',['#EFF5F6','#007368'])
    cm2=LinearSegmentedColormap.from_list('bad',['#FCF5F2','#D7785D'])
    for i,(a,m,title) in enumerate(zip(axes,['gui','lr'],['本地 GUI','逻辑回归'])):
        r=res['methods'][m];a.set_xlim(-.5,3.5);a.set_ylim(3.5,-.5)
        a.set_title(title+'    ·    '+str(r['correct'])+' / 40',loc='left')
        for z,line in enumerate(r['confusion']):
            assert line[-1]==0
            for j,v in enumerate(line[:4]):
                bg=cm(v/10.) if z==j else cm2(v/6.) if v else '#F1F5F7'
                a.add_patch(Rectangle((j-.5,z-.5),1,1,facecolor=bg,edgecolor='white',lw=2.7))
                a.text(j,z,str(v),color='white' if z==j and v>=6 else INK if v else '#8194A1',
                       fontsize=13.5,ha='center',va='center',fontweight='bold' if v else 'normal')
        a.set_xticks(range(4),CLASSES);a.set_yticks(range(4),CLASSES)
        for s in a.spines.values():s.set_visible(False)
    fig.text(.535,.012,'行表示预设动作，列表示预测动作。每行 10 条，绿色为正确，橙色为错分。',ha='center',fontsize=10.8,color=GREY)
    finish(fig,'05_confusion')
def main():
    setup()
    fov=where(read('fov'),role='nfbs',pose='1')
    lang=json.loads((SRC/'language.json').read_text(encoding='utf8'))
    compare(fov);outcomes(fov);location(fov);language(lang);confusion(lang)
    print('Figures in',FIGS)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=FIGS)
    FIGS=p.parse_args().out
    main()
