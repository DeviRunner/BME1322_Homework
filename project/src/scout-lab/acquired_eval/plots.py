"""Scientific report figures for the observed grid comparison."""
import csv
from pathlib import Path
import numpy as np
from proposal_eval.plots import setup,mpl,plt,INK,GREY,GRID,OLD,NEW,RUST
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from . import RES,LOCAL,GROUPS

def read(name,**filters):
    with (RES/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return [r for r in csv.DictReader(f) if all(r[k]==str(v) for k,v in filters.items())]

def text(fig,x,y,s,size=11,color=INK,bold=False,align='left'):
    return fig.text(x,y,s,fontsize=size,color=color,weight='bold' if bold else 'normal',va='center',ha=align)

def line(fig,y,x1=.043,x2=.957):
    fig.add_artist(Line2D([x1,x2],[y,y],transform=fig.transFigure,lw=.85,color=GRID))

def finish(fig,name):
    for ext in ['png','svg']:
        fig.savefig(RES/(name+'.'+ext),dpi=158,facecolor='white',metadata={'Date':None} if ext=='svg' else None)
    plt.close(fig)

def effects():
    rows=read('summary')
    assert tuple(r['cohort'] for r in rows)==GROUPS
    fig=plt.figure(figsize=(13.7,7.3))
    text(fig,.043,.929,'原始实采与 Agent 的跨人位置一致性',21,bold=True)
    text(fig,.043,.864,'同一批人的同一解剖位置，离各自画面中心的坐标相差多少？距离越小，构图越一致。',12,GREY)
    line(fig,.808)
    text(fig,.043,.755,'A   跨人均方根距离 D',13.2,bold=True)
    for x,c,s in [(.286,OLD,'实采'),(.352,NEW,'Agent')]:
        fig.add_artist(Rectangle((x,.747),.014,.016,transform=fig.transFigure,facecolor=c))
        text(fig,x+.019,.755,s,10.8)
    text(fig,.513,.755,'B   Agent 减实采',13.2,bold=True)
    text(fig,.794,.755,'差值及 95% 区间',11,GREY,False,'center')
    text(fig,.929,.755,'校正 p',11,GREY,False,'center')
    bottom=.29; height=.425
    bar=fig.add_axes([.196,bottom,.256,height])
    ax=fig.add_axes([.513,bottom,.18,height])
    for a in (bar,ax):
        a.set_ylim(-.5,2.5);a.set_yticks([])
        a.set_axisbelow(True)
        a.grid(axis='x',color=GRID,linewidth=.78)
        a.tick_params(labelsize=9.8,colors=GREY)
    bar.set_xlim(0,21.7);bar.set_xticks([0,5,10,15,20])
    ax.set_xlim(-13.5,18);ax.set_xticks([-10,-5,0,5,10,15])
    ax.axvline(0,color=GREY,linestyle='--',lw=1.2)
    groups=['NFBS   3T','LHSCPD   1.5T','SNSX   7T']
    labels=['125 人 · 矢状位 · 全脑质心','40 人 · 轴位 · 32 个标志','20 人 · 矢状位 · 32 个标志']
    for j,r in enumerate(rows):
        y=2-j;fy=bottom+height*(y+.5)/3
        text(fig,.043,fy+.016,groups[j],12,bold=True)
        text(fig,.043,fy-.022,labels[j],10.2,GREY)
        for f,c,z in [('acquired_D_mm',OLD,.143),('gui_D_mm',NEW,-.143)]:
            value=float(r[f]);bar.barh(y+z,value,color=c,height=.22)
            bar.text(value+.28,y+z,f'{value:.2f}',ha='left',va='center',color=c,fontsize=10.4,weight='bold',
                     bbox=dict(facecolor='white',edgecolor='none',pad=.1))
        delta,lo,hi,p=(float(r[f]) for f in ('change_mm','low_mm','high_mm','p_holm'))
        c=NEW if delta<0 else RUST
        ax.plot([lo,hi],[y,y],lw=2.1,c=c)
        ax.vlines([lo,hi],y-.056,y+.056,color=c,lw=1.3)
        ax.scatter(delta,y,s=59,c=c,marker='o' if delta<0 else 'D',zorder=3)
        text(fig,.794,fy+.016,f'{delta:+.2f} mm',11.9,c,True,'center')
        text(fig,.794,fy-.022,f'[{lo:+.2f}, {hi:+.2f}]',10.1,GREY,False,'center')
        text(fig,.929,fy,'< 0.0001' if p<.0001 else f'{p:.4f}',11,INK,True,'center')
    text(fig,.321,.213,'跨人距离（mm）',10.6,GREY,False,'center')
    text(fig,.603,.213,'差值（mm，负值有利于 Agent）',10.6,GREY,False,'center')
    line(fig,.17)
    text(fig,.043,.128,'实采框取自公开影像网格。协议规定了视野大小，逐例手动或自动摆位未获确认。图中比较位置与方向，统一按毫米计。',10.6,GREY)
    text(fig,.043,.087,'NFBS 使用人工修正的全脑掩膜质心。LHSCPD 与 SNSX 各使用 32 个人工共识标志点。队列和切面不同，三组分别比较。',10.6,GREY)
    text(fig,.043,.046,'三片模拟定位，未额外扰动。全部配准警告均保留。区间为按人配对的 20,000 次重抽样，D² 差值的双侧置换 p 经 Holm 校正。',10.6,GREY)
    finish(fig,'acquired_vs_agent')


def spatial():
    means=np.load(LOCAL/'mean_slabs.npy',allow_pickle=False)
    fig=plt.figure(figsize=(13.1,9.05))
    text(fig,.044,.947,'同名解剖点在原始视野和规划视野中的位置',19.5,bold=True)
    text(fig,.044,.893,'每个点代表一人。底图是各自视野中央 3 mm 的组平均 T1 图，十字表示图框中心。',11.6,GREY)
    title=['NFBS　全脑质心','LHSCPD　前连合','SNSX　前连合']
    desc=['125 人 · 矢状位','40 人 · 轴位','20 人 · 矢状位']
    line(fig,.85)
    for i,g in enumerate(GROUPS):
        x=.233+i*.302
        text(fig,x,.803,title[i],12.8,INK,True,'center')
        text(fig,x,.766,desc[i],10.2,GREY,False,'center')
        for j,method in enumerate(['acquired','gui']):
            y=.445 if j==0 else .133
            a=fig.add_axes([x-.099,y,.198,.198*13.1/9.05])
            rows=read('positions',pose=0,point=1,cohort=g,method=method)
            u,v=np.array([[float(z['u_pct']),float(z['v_pct'])] for z in rows]).T
            a.imshow(means[i,j],extent=(0,100,100,0),cmap='gray',vmin=0.,vmax=.89)
            a.plot([45,55],[50,50],color='white',lw=.75,alpha=.95)
            a.plot([50,50],[45,55],color='white',lw=.75,alpha=.95)
            a.scatter(u,v,marker='o' if not j else 'D',s=12 if not i else 20,
                      color='#8fcfff' if not j else '#70f1d4',
                      edgecolors='#152d3d',linewidths=.32,alpha=.72 if not i else .85)
            a.set(xlim=(0,100),ylim=(100,0),xticks=[],yticks=[])
            a.spines.bottom.set_visible(False)
            fov=int(round(float(read('by_method',cohort=g,method=method,pose=0)[0]['width_mean_mm'])))
            a.text(5,94,f'{fov} × {fov} mm',color='white',fontsize=9.1)
            if i==0:
                text(fig,.073,y+.154,'原始实采' if j==0 else 'Agent',12.2,OLD if not j else NEW,True,'center')
                text(fig,.073,y+.118,'公开网格' if j==0 else '三片定位',9.8,GREY,False,'center')
    line(fig,.104)
    text(fig,.044,.068,'点为三维坐标在该画面的正交投影，未必落在中央层内。各图显示完整视野，实际宽度不同。底图在组内平均后会变模糊。',10.4,GREY)
    text(fig,.044,.031,'LHSCPD 和 SNSX 仅用前连合作示意，主指标综合 32 个点。投影集中无法单独证明解剖准确、完整覆盖或优于人工操作。',10.4,GREY)
    finish(fig,'screen_locations')


def internal():
    rows=read('nfbs_internal',input='xyz')
    assert len(rows)==9
    fig=plt.figure(figsize=(12.8,7.35))
    text(fig,.046,.928,'NFBS 125 人　|　八个脑区的跨人位置一致性',19,bold=True)
    text(fig,.046,.863,'比较每人左右两侧结构的三维质心在矢状位画面中的投影。下列结果来自自动分割，单独作为补充分析。',11.4,GREY)
    line(fig,.815)
    a=fig.add_axes([.159,.212,.477,.56])
    a.set_ylim(-.6,8.6);a.set_xlim(0,1.12*max(float(r['acquired_mm']) for r in rows))
    a.grid(axis='x',color=GRID,lw=.7);a.set_axisbelow(True)
    a.set_yticks([]);a.tick_params(labelsize=10,colors=GREY)
    labels=['八区汇总','左尾状核','右尾状核','左壳核','右壳核','左丘脑','右丘脑','左海马','右海马']
    for x,s,c in [(.693,'实采',OLD),(.780,'Agent',NEW),(.896,'相对变化',GREY)]:
        text(fig,x,.785,s,11,c,True,'center')
    for j,r in enumerate(rows):
        y=8-j
        fy=.212+.56*(y+.6)/9.2
        x1,x2,ratio=[float(r[k]) for k in ('acquired_mm','gui_mm','relative_pct')]
        text(fig,.046,fy,labels[j],11.3,INK,not j)
        a.plot([x1,x2],[y,y],color='#a4b7c2',lw=2.2)
        for v,c,x,marker in [(x1,OLD,.693,'o'),(x2,NEW,.780,'D')]:
            a.scatter(v,y,color=c,s=70 if j==0 else 42,marker=marker,zorder=3)
            text(fig,x,fy,f'{v:.2f}',11,c,j==0,'center')
        text(fig,.896,fy,f'{ratio:+.1f}%',11.2,NEW if ratio<0 else RUST,j==0,'center')
    text(fig,.395,.14,'跨人均方根距离 D（mm）',10.6,GREY,False,'center')
    line(fig,.108)
    text(fig,.046,.07,'实采和 Agent 使用相同的个体分割。SynthSeg 2.0 权重仅用于规划完成后的评分。投影点不代表同一层内均可见。',10.4,GREY)
    text(fig,.046,.032,'同一人有 8 个结构，总样本仍为 125 人。差异主要反映画面构图，不衡量人工阅片质量。',10.4,GREY)
    finish(fig,'nfbs_structures')

def framing():
    """NFBS silhouettes from the same support vertices as the margin computation."""
    import base64
    from scipy.spatial import ConvexHull
    from .support import prepared
    from .manual import roster
    from .project import frame,planned
    from . import ROOT
    import nibabel as nib
    from itertools import product
    lookup=prepared()
    cases=sorted([c for c in roster() if c['group']=='N'],key=lambda c:c['person'])
    assert len(cases)==125
    margins=read('margins',cohort='NFBS')
    frames=[[],[]]
    for case in cases:
        o=lookup[case['key']]
        hull=np.frombuffer(base64.b64decode(o['vertices']),dtype='<u2').reshape(-1,3)
        r=case['row']
        im=nib.load(ROOT/r['source'])
        P=frame(im,'NFBS')[0]
        Q=planned(r,0)[0]
        for j,F in enumerate([P,Q]):
            V=np.linalg.solve(F,im.affine)
            uv=hull@V[:2,:3].T+V[:2,3]
            edge=np.array(list(product([-.5,.5],repeat=3)))@V[:2,:3].T
            xy=(uv[ConvexHull(uv).vertices,None,:]+edge[None,:,:]).reshape(-1,2)
            poly=xy[ConvexHull(xy).vertices]
            row,=[m for m in margins if m['person']==case['person']
                  and m['method']==('acquired' if j==0 else 'gui_native_volume')]
            target=np.array([float(row[k+'_mm']) for k in ['xneg','xpos','yneg','ypos']])
            np.testing.assert_allclose((128+np.stack([poly.min(0),-poly.max(0)],axis=1)).ravel(),target,atol=.0001)
            frames[j].append(np.vstack([poly,poly[0]]))
    fig=plt.figure(figsize=(13.5,6.95))
    text(fig,.044,.922,'同样的 256 mm 视野，脑在画面里的位置有多稳定？',19,bold=True)
    text(fig,.044,.857,'NFBS 125 人 · 全脑矢状位。每条细线表示一人的脑掩膜投影外包络，圆点表示全脑质心，十字表示画面中心。',11.2,GREY)
    line(fig,.806)
    for i,(name,m,c) in enumerate([('原始实采','acquired',OLD),('Agent 固定为相同宽高','matched_size',NEW)]):
        l=.045+i*.325
        text(fig,l+.139,.75,name,13,c,True,'center')
        ax=fig.add_axes([l,.169,.278,.278*13.5/6.95])
        ax.set_facecolor('#F6F9FB')
        ax.set(xlim=(-128,128),ylim=(-128,128),xticks=[],yticks=[],aspect='equal')
        for spine in ax.spines.values():
            spine.set_visible(True);spine.set_color('#a6bac8');spine.set_linewidth(.9)
        if i:
            ax.add_patch(Rectangle((-110,-110),220,220,fill=False,ls=(0,(4,3)),lw=.95,ec=NEW))
        for wave in frames[i]:
            ax.plot(*wave.T,lw=.49,color=c,alpha=.22)
        pts=read('positions',cohort='NFBS',pose=0,method=m)
        ax.scatter([float(r['x_mm']) for r in pts],[float(r['y_mm']) for r in pts],
                   color=c,edgecolors='white',linewidth=.24,alpha=.78,s=11,zorder=4)
        ax.plot([-8,8],[0,0],c=INK,lw=1,zorder=5)
        ax.plot([0,0],[-8,8],c=INK,lw=1,zorder=5)
        for x,y,s in [(0,122,'上'),(0,-122,'下'),(-122,0,'前'),(122,0,'后')]:
            ax.text(x,y,s,fontsize=8.5,color=GREY,ha='center',va='center')
        row,=read('by_method',cohort='NFBS',method=m,pose=0)
        ax.text(-103,-101,f"D = {float(row['D_mm']):.2f} mm",color=c,fontsize=11,weight='bold')
    med=[read('margins_summary',cohort='NFBS',method=m)[0] for m in ('acquired','gui_native_volume')]
    text(fig,.706,.75,'脑边界到画面边缘的距离',12.8,INK,True)
    text(fig,.706,.694,'中位数，单位为 mm',10.3,GREY)
    for x,s,c in [(.706,'方向',GREY),(.826,'实采',OLD),(.926,'Agent',NEW)]:
        text(fig,x,.609,s,10.7,c,True,'left' if x<.8 else 'center')
    line(fig,.569,.706,.956)
    for j,(k,name) in enumerate([('xneg','前方'),('xpos','后方'),('ypos','上方'),('yneg','下方')]):
        fy=.527-j*.08
        text(fig,.706,fy,name,11.1)
        for r,x,col in zip(med,[.826,.926],[OLD,NEW]):
            text(fig,x,fy,f"{float(r[k+'_mm_median']):.1f}",11.4,col,False,'center')
    line(fig,.25,.706,.956)
    text(fig,.706,.208,'两种框均覆盖 125 人的脑掩膜。',10.5,GREY)
    line(fig,.127)
    text(fig,.044,.088,'实线外框采用原始采集宽高。虚线是 Agent 实际输出的 220 × 220 mm。等宽对照只改变显示范围，中心和方向沿用三片规划。',10.4,GREY)
    text(fig,.044,.044,'外包络由全部层的掩膜投影取凸包得到。原始视野在脑下方留白较多，可能反映不同覆盖目标。公开资料未记录逐例人工调框。',10.4,GREY)
    finish(fig,'nfbs_framing')

if __name__=='__main__':
    setup()
    mpl.rcParams['svg.hashsalt']='acquired-frames-v1'
    effects()
    spatial()
    if (RES/'nfbs_internal.csv').exists():
        internal()
    if (LOCAL/'scoring_support.json').exists():
        framing()
