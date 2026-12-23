"""Validate saved NFBS labels and make an inspection sheet locally, without subject IDs."""
import numpy as np
import nibabel as nib
from . import ROOT, LOCAL, HERE, LOCK, load, sha
from .nfbs_regions import DIR, ROIS
from .project import read


def main():
    from proposal_eval.plots import setup, plt, INK, GREY
    setup()
    rows=[r for r in load(LOCK)['participants'] if r['cohort']=='NFBS']
    points=read('nfbs_internal_points')
    assert len(rows)==125 and len(points)==1000
    checks=load(HERE/'regions_seal.json')['records']
    imgs=[]
    for i,r in enumerate(rows):
        token=r['sha'][:20]
        f=DIR/(token+'.json')
        assert sha(f)==checks[token]
        d=load(f)
        raw=nib.as_closest_canonical(nib.load(ROOT/r['source']))
        np.testing.assert_allclose(d['affine'],raw.affine)
        seg=np.load(DIR/(token+'.npz'))['segmentation']
        assert set(np.unique(seg))=={0,*ROIS.values()}
        for p,q in zip(d['points'],points[8*i:8*i+8],strict=True):
            assert p['name']==q['region'] and q['person']==f'NFBS-{i+1:03d}'
            ijk=np.argwhere(seg==p['label'])
            assert len(ijk)==int(q['size'])
            x=nib.affines.apply_affine(raw.affine,ijk.mean(axis=0)+d['start'])
            np.testing.assert_allclose(x,p['xyz'],atol=1.e-7)
        imgs.append([max(t['flip_delta_mm'] for t in d['points']),
                     min(t['inside_brain'] for t in d['points']),
                     min(t['edge'] for t in d['points'])])
    v=np.asarray(imgs)
    targets=[np.argsort(v[:,0])[len(v)//2],v[:,0].argmax(),v[:,1].argmin(),v[:,2].argmin()]
    labels=['左右翻转差异居中','左右翻转差异最大','与脑掩膜重合最低','距裁剪边界最近']
    colors=['#FBBC05','#41D6B1','#EE78C3','#68B5FF']
    fig,axes=plt.subplots(2,4,figsize=(11,6.3))
    fig.subplots_adjust(.05,.11,.99,.866,.025,.028)
    fig.text(.05,.951,'NFBS  ·  分割轮廓抽查',fontsize=16,color=INK,weight='bold')
    for j,i in enumerate(targets):
        r=rows[i]
        token=r['sha'][:20]
        d=load(DIR/(token+'.json'))
        seg=np.load(DIR/(token+'.npz'))['segmentation']
        img=nib.as_closest_canonical(nib.load(ROOT/r['source']))
        cut=tuple(slice(t,t+d['size']) for t in d['start'])
        crop=img.get_fdata(dtype=np.float32)[cut]
        hi=np.percentile(crop,99.8)
        print('Inspection',labels[j],i+1,v[i])
        for k,labs in enumerate([(11,50),(17,53)]):
            ax=axes[k,j]
            z=round(float(np.argwhere(np.isin(seg,labs))[:,2].mean()))
            ax.imshow(crop[:,:,z].T,cmap='gray',origin='lower',vmin=0,vmax=hi)
            for t,code in enumerate(ROIS.values()):
                a=seg[:,:,z].T==code
                if a.any():
                    ax.contour(a,[.5],colors=[colors[t//2]],linewidths=.73)
            ax.set_axis_off()
            if not k:
                ax.set_title(labels[j],color=GREY,fontsize=11.5,pad=6)
    for j,name in enumerate(['尾状核','壳核','丘脑','海马']):
        fig.text(.052+j*.121,.045,'■',fontsize=15,color=colors[j])
        fig.text(.077+j*.121,.046,name,fontsize=11,color=INK)
    fig.text(.59,.046,'各行分别通过尾状核和海马的双侧平均高度。',color=GREY,fontsize=10.5)
    fig.savefig(LOCAL/'qc.png',dpi=146)
    plt.close(fig)
    print('Verified 125 segmentations and 1000 centroids')

if __name__=='__main__':
    main()
