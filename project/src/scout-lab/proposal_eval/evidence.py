"""Exact projected supports for the case viewer. Source data are read after scoring."""
from pathlib import Path
from itertools import product
import json,hashlib
import numpy as np
from scipy.spatial import ConvexHull
import nibabel as nib
from . import plots as g
from .acquire import OUT,DATA,ROOT,load,save,roster,sha
from .fov_stats import read,write,EDGES
from geometry import points
from simulate import sample

def poly(h,Q):
    pts=points(Q,h)[:,:2]
    xy=pts[ConvexHull(pts).vertices]
    shifts=np.array(list(product([-.5,.5],repeat=3)))@Q[:2,:3].T
    f=(xy[:,None,:]+shifts[None,:,:]).reshape(-1,2)
    return f[ConvexHull(f).vertices]
def back(r,t,R,d):
    im=nib.load(ROOT/r['source']);v=np.asanyarray(im.dataobj,dtype=np.float32)
    mat=np.linalg.solve(np.asarray(d['P']),np.asarray(t['M'])@np.asarray(R['V']))
    X,Y=np.meshgrid(np.linspace(-115.75,115.75,464),np.linspace(115.75,-115.75,464))
    s=sum(sample(v,mat,np.stack((X,Y,X*0+i))) for i in [-1.,0.,1.])/3
    return s
def examples(samples):
    g.setup()
    fig,axes=g.plt.subplots(1,2,figsize=(10.4,5.77))
    fig.subplots_adjust(left=.011,right=.989,bottom=.18,top=.857,wspace=.04)
    colors=['#FFB457','#39E1CD','#E8EDF1']
    names=['固定尺寸','自适应尺寸','整脑掩膜投影的凸包']
    for i,(a,(id_,v,im,polygon,pair)) in enumerate(zip(axes,samples)):
        a.imshow(im,extent=[-116,116,-116,116],cmap='gray',vmin=0,vmax=np.percentile(im,99.85)*1.11,interpolation='bilinear')
        a.plot(*np.vstack([polygon,polygon[0]]).T,color=colors[2],lw=1.03,alpha=.94)
        for j,row in enumerate(pair):
            w,h=[float(row[k]) for k in ['width','height']]
            a.add_patch(g.Rectangle((-w/2,-h/2),w,h,lw=1.8,ls=(0,(4.,2.)) if not j else '-',ec=colors[j],fc='none'))
        a.set_xlim(-116,116);a.set_ylim(-112,112)
        a.set_title(f'{id_}   ·   '+('轴位' if i==0 else '正中矢状位'),loc='left',pad=7,fontsize=12.3)
        a.axis('off')
        a.plot([-110,-90],[-104,-104],color='white',linewidth=2.2)
        a.text(-100,-93,'20 mm',ha='center',va='center',color='white',fontsize=7.35)
        which='后侧' if i==0 else '下侧'
        a.text(.5,-.048,f'{which}留边    固定 {float(pair[0]["bottom"]):.2f} mm    自适应 {float(pair[1]["bottom"]):.2f} mm',
            transform=a.transAxes,ha='center',va='top',color=g.INK,fontsize=11.3)
    fig.legend([g.Line2D([],[],lw=2.6,ls='--' if j==0 else '-',color=c) for j,c in enumerate(['#CB7521',g.NEW,'#8696A3'])],
               names,ncols=3,loc='upper center',bbox_to_anchor=(.5,1.015),fontsize=11.7)
    fig.text(.5,.012,'背景为预测中心面的 T1 模拟重切。白线表示整脑投影外缘，可能超出当前层可见的脑组织。',ha='center',fontsize=10.45,color=g.GREY)
    g.finish(fig,'06_case_comparison')
def main():
    seal=load(OUT/'score_seal.json')
    assert seal['file']==sha(OUT/'fov.csv') and seal['references']==sha(OUT/'reference.json')
    assert sha(OUT/'plans.json')==load(OUT/'plans_seal.json')['plans']
    ref=load(OUT/'reference.json');plans=load(OUT/'plans.json')
    lookup={(x['packet'],x['view'],x['method']):x for x in read(OUT/'fov.csv')}
    subset=[v for (k,d,m),v in lookup.items() if v['role']=='nfbs' and v['pose']=='1']
    worst=min([x for x in subset if x['method']=='fixed' and x['view']=='axial'],key=lambda z:min(float(z[e]) for e in EDGES))
    failure,=[x for x in subset if x['method']=='adaptive' and x['view']=='sagittal' and x['cut']=='1']
    cases=[(worst['id'],'axial'),(failure['id'],'sagittal')]
    snapshots={};records=[];af=[]
    for r in sorted(roster(),key=lambda r:r['id']):
        if r['role'] not in ('nfbs','lhstest'):continue
        id_=r['id'];rr=ref[id_]
        for t in r['trials']:
            k=t['packet'];pl=plans[k]['plans'];T=np.array(t['M'])
            for v in ['axial','sagittal']:
                if r['role']=='lhstest':
                    if t['pose']==1:
                        for m,a in pl[v].items():
                            L=np.linalg.solve(np.asarray(a['P']),T@np.asarray(rr['frame']))
                            af.append(dict(id=id_,packet=k,view=v,method=m,**{f'L{i}{j}':L[i,j] for i in range(3) for j in range(4)}))
                    continue
                d=pl[v]['adaptive'];pair=[lookup[k,v,m] for m in ['fixed','adaptive']]
                Q=np.linalg.solve(np.asarray(d['P']),T@np.asarray(rr['V']))
                p=poly(rr['hull'],Q)
                l,b=p.min(0);h,u=p.max(0);w,z=np.array(d['wh'])/2
                assert np.allclose([w+l,w-h,z-u,z+b],[float(pair[1][e]) for e in EDGES])
                if (id_,v) in cases and t['pose']==1:
                    snapshots[id_,v]=(id_,v,back(r,t,rr,d),p,pair)
                def extract(a):
                    return [round(float(a[key]),5) for key in ['width','height',*EDGES,'mae','cut','wide','all4']]
                records.append(dict(id=id_,view=v,pose=t['pose'],polygon=np.round(p,3).tolist(),
                    fixed=extract(pair[0]),adaptive=extract(pair[1]),checked=extract(lookup[k,v,'checked']),
                    flags=pl[v]['checked']['flags'],retry=pl[v]['checked']['used_retry']))
    assert len(records)==750 and len(af)==240
    write(OUT/'afid_to_plan.csv',af)
    examples([snapshots[k] for k in cases])
    root=ROOT.parent
    base=Path(__file__).parent
    info=dict(cases=records,highlight=cases,sem=read(OUT/'language_cases.csv'),lang=load(OUT/'language.json'))
    markup=(base/'review.html').read_text(encoding='utf8') if (base/'review.html').exists() else None
    if markup:
        data=json.dumps(info,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
        assert markup.count('__RESULTS__')==1
        (root/'Atlas-MRI-proposal-evaluation.html').write_text(markup.replace('__RESULTS__',data),encoding='utf8')
    print('2 illustrations',cases,'interactive cases',len(records),'AFID transforms',len(af))
if __name__=='__main__':main()
