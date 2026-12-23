"""Post-lock supplemental checks. No prompt, plan, slice or movement is reselected.
Physical mask coverage is distinct from meeting the publication plane.
"""
from . import *
from .windows import CHTR,EDTR,PLAN,T2
from .score import transform,grid,clip
from targeting.reference_roi import zip_labels
from scipy.ndimage import map_coordinates
import nibabel as nib,numpy as np
from PIL import Image
from functools import lru_cache
def labels(key,side="both"):
    studies={r['scan']:r for r in read(PLAN)['rows']}
    if key=='CH':
        h=np.array(read(CHTR)['T1_from_T2'])
        assert sha(T2)==read(CHTR)['t2_sha']
        arr=[]
        for letter in 'LR':
            file=LAB/f'targeting/data/chu/sub-12-{letter}.nii.gz'
            v=nib.load(file);zz=np.asanyarray(v.dataobj)
            np.testing.assert_allclose(v.affine,nib.load(T2).affine,atol=.001)
            m=transform(h@v.affine,np.argwhere((zz!=0)&(zz!=5)))
            arr.append(m)
        assert arr[0][:,0].mean()<arr[1][:,0].mean()
        yield 'hippocampi','双侧海马（排除内嗅皮层）',np.vstack(arr)
        yield 'left','图示侧海马',arr[0]
    if key=='TH':
        s=studies['THA08_7T'];f=LAB/s['mask']['path'];assert sha(f)==s['mask']['sha']
        yield 'leftTH','左丘脑整体',transform(np.array(s['mask_to_native']),np.argwhere(np.asanyarray(nib.load(f).dataobj)>.5))
    if key=='ED':
        s=studies['ED05_T2'];f=LAB/s['mask']['path'];assert sha(f)==s['mask']['sha']
        a=np.asanyarray(nib.load(f).dataobj)
        H=np.array(read(EDTR)['T1_from_T2'])@np.asarray(s['mask_to_native'])
        for code,key,name in [(1,'cg','左扣带回边界'),(2,'sfg','左额上回边界'),(4,'smg','左缘上回边界')]:
            yield key,name,transform(H,np.argwhere((a&code)>0))
    if key=='TU':
        i,tag,H=zip_labels('5-atlas-subcortical/labels_manual','1')
        for code,k,name in [([3,6],'thalamus','双侧丘脑'),([1,4],'striatum','双侧纹状体'),([2,5],'pallidum','双侧苍白球'),([1,2,3,4,5,6],'wholeROI','图示三个核团合并')]:
            yield k,name,transform(H,i[np.isin(tag,code)])
    if key=='NF':
        sid=next(s['sid'] for s in read(WORK/'sources.json')if s['code']=='NF3')
        f=LAB/'proposal_eval/local/nfbs/mask'/(sid+'.nii.gz')
        assert sha(f)==read(LAB/'proposal_eval/data/nfbs.json')['subjects'][sid]['mask']['sha256']
        v=nib.load(f)
        yield 'brain','全脑组织',transform(v.affine,np.argwhere(np.asanyarray(v.dataobj)>.5))
def coverage():
    scans=[r for r in read(OUT/'trials.json') if r['state']=='acquired']
    rows=[]
    for key in ['CH','TH','ED','TU','NF']:
        for label,name,xyz in labels(key):
            assert len(xyz)>0
            for s in scans:
                if key!=s['study']:continue
                plan=read(scanpath(s['run'])/'plan.json')
                sim=read(WORK/'scouts'/f"{s['volume']}-p{s['trial']}"/'simulator.json')
                M=np.array(sim['motion']);W=np.asarray(plan['voxelColumnRowLayerToScannerRAS'])
                vox=transform(np.linalg.solve(W,M),xyz)
                valid=((vox>=-.5)&(vox<=np.asarray(plan['matrixColumnsRowsSlices'])-.5)).all(axis=1)
                d=np.abs(vox[:,2]-plan['preview']+1)*plan['thickness']
                x=np.sort(vox[:,2])*plan['thickness']
                best=int(np.max(np.searchsorted(x,x+5.,side='right')-np.arange(len(x))))
                rows.append(dict(run=s['run'],id=s['id'],trial=s['trial'],label=label,reference=name,points=len(xyz),
                  stack_pct=100*float(valid.mean()),preview_points=int(np.sum((d<=plan['thickness']/2)&valid)),
                  occupied_pct=100*float((valid&(d<=plan['thickness']/2)).mean()),
                  band5_pct=100*float((valid&(d<=2.5)).sum())/best))
    write(OUT/'anatomy.json',rows);table(OUT/'anatomy.csv',rows)
    summary=[]
    for k,l in dict.fromkeys((r['id'],r['label'])for r in rows):
        a=[r for r in rows if r['id']==k and r['label']==l]
        assert len(a)==3
        p=[r['stack_pct']for r in a]
        z=dict(id=k,label=l,reference=a[0]['reference'],median=float(np.median(p)),minimum=min(p),maximum=max(p),
         preview_intersection=sum(r['preview_points']>0 for r in a),band5=float(np.median([r['band5_pct'] for r in a])))
        summary.append(z)
        if k.endswith('EN')or k=='NF-ZH':print(k,l,round(z['median'],1),round(z['minimum'],1),round(z['maximum'],1),z['preview_intersection'],round(z['band5'],1))
    write(OUT/'anatomy_summary.json',summary);table(OUT/'anatomy_summary.csv',summary)
def project_layer(c,arr,M,aff,p):
    vox=transform(np.linalg.solve(aff,M),grid(c))
    ok=((vox[:,:,:2]>=0)&(vox[:,:,:2]<=np.asarray(arr.shape[:2])-1)).all(axis=-1)
    values=map_coordinates(arr[:,:,p-1],np.moveaxis(vox[:,:,:2],-1,0),order=1,prefilter=False)
    values[~ok]=0
    return values,ok
def inner_ncc():
    # A region fixed in the earlier project's targeting/compare_paper.py. It was not
    # defined in the present protocol. Never replace the whole-window endpoint by this one.
    c=next(r for r in read(OUT/'panels.json')if r['key']=='TU_axial')
    raw=clip(c).mean(axis=2)
    crop=np.s_[189:291,127:275]
    rows=[]
    for r in read(OUT/'scores.json'):
        if r['window']!='TU_axial'or r['state']!='acquired':continue
        job=scanpath(r['run'])
        M=np.asarray(read(WORK/'scouts'/f"{r['volume']}-p{r['trial']}"/'simulator.json')['motion'])
        p=read(job/'plan.json');z=nib.load(job/'stack.nii.gz')
        v,ok=project_layer(c,np.asanyarray(z.dataobj),M,np.array(p['voxelColumnRowLayerToScannerRAS']),p['preview'])
        a=raw[crop];b=v[crop];t=ok[crop]
        ncc=float(np.corrcoef(a[t],b[t])[0,1])if t.mean()>=.6 else None
        rows.append(dict(id=r['id'],run=r['run'],pool='posthoc older Tullo thalamic window',valid_frac=float(t.mean()),ncc=ncc))
    print('historical ROI',[(r['run'],round(r['valid_frac'],2),np.round(r['ncc'],3)if r['ncc']is not None else '-')for r in rows])
    write(OUT/'local_ncc.json',rows);table(OUT/'local_ncc.csv',rows)
if __name__=='__main__':
    assert (OUT/'scans_sealed.json').exists()
    coverage();inner_ncc()
