"""Static course-project figure. Uses the same fonts and palette as proposal_eval."""
from pathlib import Path
import json
import numpy as np
from proposal_eval.plots import setup, mpl, plt, INK, GREY, NEW, OLD, RUST, GRID, CLASSES
from matplotlib.colors import LinearSegmentedColormap

OUT = Path(__file__).resolve().parents[2]/'results/semantic_sol'
METHODS=['agent','sol','local','gui','lr','hybrid','keyword']
LABELS=['新版 Agent','GPT-6.2 Sol 单独','新版仅本地','旧版 GUI','逻辑回归','混合规则','关键词']


def figure():
    setup()
    mpl.rcParams['svg.fonttype']='path'
    methods=json.loads((OUT/'language.json').read_text(encoding='utf8'))['methods']
    fig=plt.figure(figsize=(12.8,6.1),facecolor='white')
    fig.text(.038,.928,'语义动作识别',color=INK,weight='bold',size=19)
    fig.text(.039,.87,'同一批 40 条合成中文留出题，每类 10 条。沿用原四分类标准，未单独评价冠状位。',color=GREY,size=11.5)
    fig.add_artist(plt.Line2D([.04,.96],[.84,.84],lw=.9,color=GRID,transform=fig.transFigure))
    fig.text(.039,.765,'A   四类动作的宏平均 F1',size=13.5,weight='bold')
    fig.text(.597,.765,'B   新版 Agent 的预测动作',size=13.5,weight='bold')
    ax=fig.add_axes([.173,.226,.31,.475])
    ax.set_xlim(0,1);ax.set_ylim(6.55,-.55)
    ax.set_axisbelow(True)
    ax.set_xticks([0,.2,.4,.6,.8,1],['0','0.2','0.4','0.6','0.8','1.0'],color=GREY,fontsize=10)
    ax.grid(axis='x',color=GRID,linewidth=.65)
    ax.set_yticks(np.arange(len(METHODS)),LABELS,fontsize=11.0)
    for side in ax.spines.values():
        side.set_visible(False)
    for i,k in enumerate(METHODS):
        s=methods[k]
        mean=s['macro_f1']
        lo,hi=s['bootstrap']
        color=NEW if k=='agent' else OLD if k=='sol' else '#BDCED9'
        ax.barh(i,mean,height=.57,align='center',color=color,zorder=2)
        ax.hlines(i,lo,hi,color=INK,linewidth=1.25,zorder=3)
        ax.vlines([lo,hi],i-.11,i+.11,color=INK,linewidth=1.15,zorder=3)
        ax.text(1.06,i,f'{mean:.4f}',va='center',ha='left',weight='bold' if i<2 else 'normal',
                fontsize=11.7,color=color if i<2 else INK)
        if i<2:
            ax.get_yticklabels()[i].set_color(color)
            ax.get_yticklabels()[i].set_weight('bold')
    fig.text(.039,.115,'线段为 95% 分层自助法区间，按动作类别重新抽样 10,000 次。',fontsize=10,color=GREY)
    mat=fig.add_axes([.662,.224,.282,.441])
    a=methods['agent']
    matrix=np.asarray(a['confusion'])[:,:4]
    assert matrix.sum()==40 and np.trace(matrix)==a['correct']
    mat.set_xlim(-.5,3.5);mat.set_ylim(3.5,-.5)
    mat.set_xticks(np.arange(4),CLASSES,fontsize=11)
    mat.set_yticks(np.arange(4),CLASSES,fontsize=11)
    mat.xaxis.tick_top()
    mat.tick_params(axis='x',pad=8)
    mat.set_ylabel('参考动作',size=11,color=GREY,labelpad=9)
    mat.set_xlabel('预测动作',size=11,color=GREY,labelpad=10)
    for side in mat.spines.values():
        side.set_visible(False)
    ramp=LinearSegmentedColormap.from_list('counts',['#EFF5F6',NEW])
    for i in range(4):
        for j in range(4):
            n=matrix[i,j]
            face=ramp(n/10) if i==j else '#FBE6D9' if n else '#F0F4F6'
            mat.add_patch(plt.Rectangle((j-.485,i-.483),.97,.966,facecolor=face,edgecolor='none'))
            mat.text(j,i,str(n),ha='center',va='center',fontsize=15,weight='bold' if n else 'normal',
                     color='white' if i==j and n>=7 else RUST if n else '#6D8291')
    fig.text(.596,.115,'对角线为预测正确的题数，橙色为错分。',color=GREY,fontsize=10)
    fig.text(.039,.043,'新版 Agent 包含本地检查与模型决策。Sol 单独对 40 题作答。转人工是对不支持提示的评测归类。',color=GREY,fontsize=10)
    for ext in ['png','svg']:
        fig.savefig(OUT/('semantic_f1.'+ext),dpi=180,facecolor='white')
    preview = Path(__file__).parent / 'local'
    if preview.is_dir():
        fig.savefig(preview/'preview.png',dpi=110,facecolor='white')
    plt.close(fig)


if __name__=='__main__':
    figure()
