"""Static report figures. Reuse the project's bilingual plotting style."""
import csv
import numpy as np
from proposal_eval.plots import setup, mpl, plt, INK, NEW, OLD, GREY, GRID, RUST
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib import patheffects
from . import RES, LOCAL, VIEWS, GROUP


def load_rows(name,**match):
    with (RES/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return [r for r in csv.DictReader(f) if all(r[k]==v for k,v in match.items())]


def text(fig,x,y,label,size=11,color=INK,bold=False,align='left',**extra):
    return fig.text(x,y,label,fontsize=size,color=color,weight='bold' if bold else 'normal',
                    va='center',ha=align,**extra)


def rule(fig,y,x1=.043,x2=.957):
    fig.add_artist(Line2D([x1,x2],[y,y],transform=fig.transFigure,color=GRID,lw=.85))


def finish(fig,name):
    for ext in ['png','svg']:
        fig.savefig(RES/(name+'.'+ext),dpi=165,facecolor='white',
                    metadata={'Date':None} if ext=='svg' else None)
    plt.close(fig)


def main_plot():
    rows = load_rows('summary')
    lab = ['LHSCPD   轴位','LHSCPD   矢状位','SNSX       轴位','SNSX       矢状位']
    assert [(r['cohort'],r['view']) for r in rows]==[(g,v) for g in GROUP.values() for v in VIEWS]
    fig = plt.figure(figsize=(13.8,7.1))
    text(fig,.043,.928,'自适应 FOV 后，同名解剖标志点的跨人位置更集中',21,bold=True)
    text(fig,.043,.861,'每组 20 人，每人 32 个人工共识标志点。固定三片配准结果、切面和中心，只改变视野宽高。',11.8,GREY)
    rule(fig,.805)
    text(fig,.043,.751,'A   两人间同名点的位置差',13,bold=True)
    for x,c,label in [(.304,OLD,'固定'),(.371,NEW,'自适应')]:
        fig.add_artist(Rectangle((x,.744),.013,.014,transform=fig.transFigure,facecolor=c))
        text(fig,x+.018,.751,label,10.7)
    text(fig,.505,.751,'B   自适应减固定',13,bold=True)
    text(fig,.743,.751,'相对变化',10.4,GREY,False,'center')
    text(fig,.841,.751,'差值及 95% 区间',10.4,GREY,False,'center')
    text(fig,.939,.751,'校正 p',10.4,GREY,False,'center')
    bottom,height = .238,.468
    bars = fig.add_axes([.181,bottom,.272,height])
    forest = fig.add_axes([.505,bottom,.188,height])
    for ax in (bars,forest):
        ax.set_ylim(-.54,3.54)
        ax.set_yticks([])
        ax.tick_params(labelsize=9.8,colors=GREY)
        ax.set_axisbelow(True)
        ax.grid(axis='x',lw=.78,color=GRID)
    bars.set(xlim=(0,4.58),xticks=[0,1,2,3,4])
    forest.set(xlim=(-.365,.051),xticks=[-.3,-.2,-.1,0.])
    forest.axvline(0,color=GREY,lw=1.25,linestyle='--')
    for j,r in enumerate(rows):
        y = 3-j
        fy = bottom+height*(y+.54)/4.08
        text(fig,.043,fy,lab[j],11.4,bold=True)
        for off,key,c in [(.145,'reference_D',OLD),(-.145,'candidate_D',NEW)]:
            v = float(r[key])
            bars.barh(y+off,v,height=.235,color=c)
            bars.text(v+.075,y+off,f'{v:.2f}',ha='left',va='center',fontsize=10.1,color=c,weight='bold',
                      bbox=dict(facecolor='white',edgecolor='none',pad=.1))
        d,lo,hi,pc,p = (float(r[x]) for x in ['change_pp','low_pp','high_pp','relative_change_pct','holm_p'])
        color = NEW if p<.05 else GREY
        forest.plot([lo,hi],[y,y],color=color,lw=2.3)
        forest.vlines([lo,hi],y-.073,y+.073,color=color,lw=1.5)
        forest.scatter([d],[y],s=68,marker='o' if p<.05 else 'D',c=color,zorder=3)
        text(fig,.743,fy,f'{pc:+.1f}%',11.3,color,True,'center')
        # Avoid rounding the small positive upper bound for LHSCPD sagittal to zero.
        upper = f'{hi:+.4f}' if abs(hi)<.005 else f'{hi:.2f}'
        text(fig,.843,fy,f'{d:.2f}  [{lo:.2f}, {upper}]',10.15,INK,False,'center')
        text(fig,.939,fy,f'{p:.4f}',10.8,color,True,'center')
    text(fig,.317,.157,'均方根距离 D（百分点）',10.7,GREY,False,'center')
    text(fig,.599,.157,'差值（百分点，负值更集中）',10.7,GREY,False,'center')
    rule(fig,.118)
    text(fig,.043,.078,'以图像宽、高的百分比定义位置。D 越小，同一标志点在不同人画面中的位置越接近。投影点可以位于中心层之外。',10.4,GREY)
    text(fig,.043,.038,'首次模拟头位。区间来自 20,000 次按人配对重抽样。对 D² 的差做双侧配对置换检验，四项比较用 Holm 校正。',10.4,GREY)
    finish(fig,'position')


def regions():
    group = np.load(LOCAL/'mean_3t_axial.npy',allow_pickle=False)
    fig = plt.figure(figsize=(14.1,7.35))
    text(fig,.041,.931,'同一轴位上，哪些结构的位置更稳定？',20,bold=True)
    text(fig,.041,.866,'UNC 同一批 10 人的 3T 和 7T 扫描。按各人规划的中央 5 mm 层取分割截面，比较同侧、同名结构的截面质心。',11.8,GREY)
    rule(fig,.814)
    colors = ['#ffc957','#66e6df','#a9c9ff','#ff96a6']
    markers = ['o','s','^','D']
    names = ['尾状核','壳核','丘脑','海马']
    for col,(m,label) in enumerate([('fixed','固定 FOV'),('adaptive','自适应 FOV')]):
        sx = .06+col*.294
        width = .257
        text(fig,sx+width/2,.75,'3T    '+label,13.5,INK,True,'center')
        ax = fig.add_axes([sx,.215,width,width*14.1/7.35])
        ax.imshow(group[col],extent=[0,100,100,0],vmin=.02,vmax=.78,cmap='gray',interpolation='bilinear')
        rows = load_rows('unc_sections',cohort='UNC_3T',view='axial',pose='1',method=m)
        for j in range(8):
            pts = [(float(r['u_pct']),float(r['v_pct'])) for r in rows if int(r['target'])==j+1]
            assert len(pts)==10
            x,y = np.array(pts).T
            ax.scatter(x,y,s=23,marker=markers[j//2],c=colors[j//2],alpha=.88,
                       edgecolors='#0b2737',linewidths=.5,zorder=3)
        ax.set(xlim=(20,80),ylim=(80,20),xticks=[20,35,50,65,80],yticks=[20,35,50,65,80])
        ax.set_xlabel('横向位置（%）',labelpad=4,fontsize=10.2,color=GREY)
        ax.tick_params(labelsize=9.3,colors=GREY,pad=4)
        ax.spines.bottom.set_visible(False)
        for x,t in [(23,'左'),(77,'右')]:
            ax.text(x,24,t,color='white',ha='center',va='center',weight='bold',fontsize=10,
                    path_effects=[patheffects.withStroke(linewidth=2,foreground='#0b2737')])
    text(fig,.018,.46,'纵向位置（%）',10.2,GREY,False,'center',rotation=90)
    text(fig,.646,.75,'截面质心的跨人距离 D（百分点）',12.6,bold=True)
    text(fig,.801,.689,'3T   固定 → 自适应',10.4,GREY,False,'center')
    text(fig,.915,.689,'7T   固定 → 自适应',10.4,GREY,False,'center')
    table = load_rows('slab_regions',view='axial')
    for j in range(8):
        y = .632-j*.055-(j//2)*.015
        fig.add_artist(Line2D([.653],[y],transform=fig.transFigure,ls='none',marker=markers[j//2],
                       markerfacecolor=colors[j//2],markeredgecolor=INK,markeredgewidth=.6,markersize=7.4))
        text(fig,.669,y,('左' if j%2==0 else '右')+names[j//2],10.6)
        for x,cohort in [(.801,'UNC_3T'),(.915,'UNC_7T')]:
            row, = [r for r in table if r['cohort']==cohort and int(r['target'])==j+1]
            f,a,n = float(row['fixed_D_pp']),float(row['adaptive_D_pp']),int(row['intersect_n'])
            text(fig,x,y,f'{f:.2f} → {a:.2f}'+(' *' if n<10 else ''),10.5,NEW if a<f else RUST,False,'center')
        if j in (1,3,5):
            rule(fig,y-.034,.646,.967)
    text(fig,.646,.149,'绿色数值变小，棕色数值变大。* 仅 3 人有截面。',9.5,GREY)
    rule(fig,.112)
    text(fig,.041,.075,'图中每个点代表 1 人。底图为 10 人的模拟 T1 平均图，两幅图都放大到视野宽和高的 20%–80% 区间，坐标从左上角起算。',10.4,GREY)
    text(fig,.041,.037,'分割来自数据集发布的自动标签。截面结果只描述实际与该层相交者，不能据此判定全体被试都能扫到目标。',10.4,GREY)
    finish(fig,'structures')


if __name__=='__main__':
    setup()
    mpl.rcParams['svg.hashsalt']='scout-position-v1'
    main_plot()
    regions()
