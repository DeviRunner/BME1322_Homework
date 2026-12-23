"""Build pixel-to-native mappings for every accepted publication panel, independent of inference."""
from . import D,WORK,LAB,PROJECT,read,sha
import numpy as np, nibabel as nib
from PIL import Image
from abc_eval.panel_defs import LOC
from abc_eval.ed_panel import project
from targeting.panels import RECT
from targeting.tullo import PANELS

A=LAB/'abc_eval'
T=LAB/'targeting'
F=T/'data/figures'
AF=A/'data/papers'
PLOTS=dict(CH=F/'chu2.png',TH=AF/'thala/Fig1.jpg',ED=AF/'sulci/Fig5.jpg',TU=F/'tullo3.jpg',UN=AF/'pair/Fig1.jpg',NF=WORK/'NFBS1.jpg')
REF=A/'results/planning/references.json'
ED=A/'manifests/ed_paper_plane.json'
EDTR=WORK/'ed_geometry.json'
CHTR=T/'results/chu-12_T2_to_T1.json'
CHMAP=T/'results/panel_correspondences.json'
TUMAP=T/'results/tullo_correspondences.json'
NFMAP=WORK/'nfbs_plates.json'
PLAN=A/'manifests/plan_subjects.json'
TRAIN=A/'manifests/images.json'
T2=T/'data/chu/t2_s12_0.7.nii'
EXTERNAL=[REF,ED,EDTR,CHTR,CHMAP,TUMAP,NFMAP,PLAN,TRAIN,T2,A/'panel_defs.py',A/'ed_panel.py',T/'panels.py',T/'tullo.py',LAB/'proposal_eval/data/nfbs.json',*PLOTS.values()]
PN=('sagittal','coronal','axial')
def sources():
    a={r['scan']:r for r in read(PLAN)['rows']}
    def entry(key,code,sid,info,src,h=None):
        p=LAB/src;d=sha(p)
        if h:assert h==d
        return dict(study=key,code=code,sid=sid,series=info,path=p.relative_to(LAB).as_posix(),sha=d)
    def candidate(key,code,r,seq):
        return entry(key,code,a[r]['id'],seq,a[r]['image']['path'],a[r]['image']['sha'])
    f='abc_eval/data/ED/sub-005/anat/sub-005_T1w.nii.gz'
    nf=read(NFMAP); sid=nf['axial']['top']['source']
    assert all(i['top']['source']==sid for i in nf.values())
    arr=[entry('CH','CH7','chu-12','7 T T1','targeting/data/chu/sub-12_acq-t1wmprage070iso_T1w.nii.gz'),
        candidate('TH','TH7','THA08_7T','7 T WMn MP-RAGE'),
        entry('ED','ED1','ED05','1.5 T T1',f,read(LAB/(f+'.verified.json'))['sha']),
        entry('TU','TU3','cobra-1','3 T T1 模板','targeting/data/cobra/brain1_t1.mnc'),
        candidate('UN','UN3','UNC10_3T','3 T T1'),
        candidate('UN','UN7','UNC10_7T','7 T T1'),
        entry('NF','NF3',sid,'3 T T1','proposal_eval/local/nfbs/t1/'+sid+'.nii.gz',read(LAB/'proposal_eval/data/nfbs.json')['subjects'][sid]['t1']['sha256'])]
    known=[r for r in read(TRAIN) if r['split'] in ('train','validation','val','valid','dev')]
    assert len(known)>=266 and not set(r['sha']for r in arr)&set(r['sha'] for r in known)
    assert len(set(r['sha']for r in arr))==7
    return arr
def affine_point(H,p):return H[:3,:3]@p+H[:3,3]
def definition(src,key,caption,plane,box,projector,corr,modality,source_index,fit):
    le,top,ri,bo=box
    w,h=ri-le,bo-top
    with Image.open(PLOTS[src[:2]]) as im:assert ri<=im.width and bo<=im.height
    def pos(x,y):return np.asarray(projector(x,y),float)
    o=pos(0,0);u=pos(1,0)-o;v=pos(0,1)-o
    n=np.cross(u,v);n/=np.linalg.norm(n)
    ctr=pos((w-1)/2,(h-1)/2)
    assert np.allclose(ctr,o+u*((w-1)/2)+v*((h-1)/2),atol=1.e-5)
    assert PN[np.argmax(abs(n))]==plane and float(corr)>.90
    return dict(source=src,study=src[:2],key=key,caption=caption,plane=plane,bbox=list(box),
        origin_native=o.tolist(),u_pixel=u.tolist(),v_pixel=v.tolist(),center_native=ctr.tolist(),normal_native=n.tolist(),
        recovered_index=source_index,retrieval_ncc=float(corr),type=modality,fit=fit)
def all_panels():
    out=[];m=read(CHMAP)['chu-12'];H=np.array(read(CHTR)['T1_from_T2'])@nib.load(T2).affine
    for k,(left,top,w,h) in RECT['chu-12'].items():
        item=m[k];q=item['pixel_ratio'];r=np.array(item['source_voxel'])
        assert item['figure_sha']==sha(PLOTS['CH']) and item['ncc']-item['other_person_ncc']>.10
        def point(x,y):
            z=r+np.array([(-1 if item['flipped']else 1)*(x-(w-1)/2)/q,-(y-(h-1)/2)/q,0])
            return affine_point(H,z)
        out.append(definition('CH7','CH'+k,'图 '+k,'coronal',(left,top,left+w,top+h),point,item['ncc'],'T2',round(r[2]),'已知作者编号，T2 窗口经独立的 T2→T1 变换'))
    base=read(REF)
    for k in ['wm_co','a3_ax','a3_sa','a3_co','a7_ax','a7_sa','a7_co']:
        r=base[k];p=r['plane'];fit=r['best']['fit'];a,box,_=LOC[k]
        assert r['used']and r['gap']>.08
        F0=np.array(p['grid_to_native']);W=box[2]-box[0];H0=box[3]-box[1]
        i,j=[x for x in (0,1,2)if x!=a]
        def point(x,y):
            u,v=np.array(fit['affine2'])@np.array([x-(W-1)/2,y-(H0-1)/2])+np.array(fit['xy'])
            z=np.zeros(3);z[a]=p['index_0'];z[i]=u if a else p['shape'][i]-1-u
            z[j]=p['shape'][j]-1-v
            return affine_point(F0,z)
        src='TH7'if k.startswith('wm')else 'UN'+k[1]
        cap='图 1a'if src=='TH7'else '图 1a · '+k[1]+' T'
        des=definition(src,k,cap,PN[a],box,point,r['best']['score'],'WMn' if src=='TH7' else 'T1',p['index_0'],'原图反查，和次名的相关系数之差 %.3f'%r['gap'])
        assert abs(np.dot(np.subtract(des['center_native'],p['position_native']),p['normal_native']))<.001
        out.append(des)
    t=read(ED)['best'];tx=read(EDTR)
    assert tx['r']>.85 and tx['p95_mm']<3
    H=np.array(tx['T1_from_T2'])@np.array(base['ed_sa']['plane']['grid_to_native'])
    def point(x,y):
        a,b=project(np.array([[x-201.5],[y-153.5]]),np.array(t['fit']),t['start'])[:,0]
        return affine_point(H,np.array([128.,a,79.-b]))
    out.append(definition('ED1','ed_sa','图 5a','sagittal',(2,2,406,310),point,t['ncc'],'T1−T2',128,'作者指明个体，差分图按 T2 索引映回 T1'))
    cases=read(TUMAP);top=cases['cobra-1']
    assert min(i['ncc']for i in top.values())>.95 and max(max(i['ncc']for i in b.values())for s,b in cases.items() if s!='cobra-1')<.85
    for k in ['coronal','sagittal','axial']:
        x0,w,a,b,c=PANELS[k];r=top[k]
        def point(x,y):
            p=np.array(r['center_refined']);p[a]+=r['sign']*(x-w/2)/r['pixels_per_mm'][0];p[b]-=(y-377/2)/r['pixels_per_mm'][1]
            return p
        out.append(definition('TU3','TU_'+k,'图 3',''+k,(x0,2,x0+w,379),point,r['ncc'],'T1 模板',None,'下排标签轮廓匹配，上排 T1 纹理独立核对'))
    for k,n in read(NFMAP).items():
        r=n['top'];box=r['bbox']
        assert r['ncc']-n['second']['ncc']>.10 and r['dice']>.97
        W=nib.load(LAB/'proposal_eval/local/nfbs/t1'/(r['source']+'.nii.gz')).affine
        def point(x,y):
            i,j=r['origin'];u=r['xy'][0]+(x-i)*r['sign']*r['step'][0];v=r['xy'][1]+(y-j)*r['step'][1]
            return affine_point(W,np.array([v,r['idx'],u]if k=='axial'else [r['idx'],v,u]))
        out.append(definition('NF3','NF_'+k,'图 1 · 编辑后',k,box,point,r['ncc'],'T1 + 脑掩膜',r['idx'],'125 人轮廓初筛，前八名纹理精查，同一受试者的两个方向分别核实'))
    order=['CH7','TH7','ED1','TU3','UN3','UN7','NF3']
    out.sort(key=lambda x:order.index(x['source']))
    assert len(out)==len(set(p['key']for p in out))==21
    return out
if __name__=='__main__':
    print('sources',[(s['code'],s['series'])for s in sources()])
    for r in all_panels():print(r['key'],np.round(r['center_native'],1),np.round(r['normal_native'],2))
