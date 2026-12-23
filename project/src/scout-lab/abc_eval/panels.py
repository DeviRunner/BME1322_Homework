"""Recover physical plane estimates from open paper panels. This is evaluation-only code."""
import numpy as np,nibabel as nib
from scipy import ndimage as ndi
from PIL import Image,ImageDraw
from . import WORK,HERE,MAN,OUT,ROOT,load,save,sha,sign
from .panel_defs import LOC,dataset,fig,valid
from .transforms import world_from_aligned
from .stats import csvfile
from geometry import points,unit
from .papers import DOIS
ARCHIVE=WORK/'retrieval'
INDEX=MAN/'paper_planes.json'
OUTP=OUT/'paper_planes'
# After matching the images but before running a planning strategy, define a confidence screen.
MIN_CC,MIN_GAP=.90,.08
def represent(group,i,k,source):
    fit=source['panels'][k][0]
    return dict(subject=('THA' if group=='wm' else 'UNC')+f'{i:02d}',scan=group,source_index=i,
                scale=source['scale'],fit=fit,score=fit['integer_ncc'])
def rawcrop(k):
    with Image.open(fig(k)) as im:return im.crop(LOC[k][1]).convert('RGB')
def mapping(key,meta,plane_index=None):
    ax,crop,_=LOC[key];g=meta['scan'];n=meta['source_index']
    a=nib.load(dataset(g,n))
    T=world_from_aligned(n,'1') if g=='3' else np.eye(4)
    F=T@a.affine
    ctr=(np.array(a.shape,dtype=float)-1)/2
    index=meta['fit']['nearest'] if plane_index is None else plane_index
    ctr[ax]=index
    norm=unit(np.linalg.inv(F[:3,:3]).T[:,ax])
    return dict(grid_to_native=F,axis=ax,index_0=index,position_native=points(F,ctr),normal_native=norm,
          pitch_mm=float(abs(F[:3,ax]@norm)),shape=a.shape)
def matched(k,meta):
    ax=LOC[k][0];x0,y0,x1,y1=LOC[k][1]
    fit=meta['fit'];im=nib.load(dataset(meta['scan'],meta['source_index']))
    idx=[slice(None)]*3;idx[ax]=fit['nearest']
    plane=np.asarray(im.dataobj[tuple(idx)],dtype=np.float32).T[::-1,::(-1 if ax==0 else 1)]
    plane=plane/meta['scale']
    y,x=np.mgrid[:y1-y0,:x1-x0]
    offsets=np.stack([x-x.mean(),y-y.mean()]).reshape(2,-1)
    pos=np.array(fit['affine2'])@offsets+np.array(fit['xy'])[:,None]
    raw=ndi.gaussian_filter(plane,max(.40,np.mean(fit['step'])*.39))
    intensity=ndi.map_coordinates(raw,pos[::-1],order=1,prefilter=False).reshape(x.shape)
    lo,hi=fit['window']
    return Image.fromarray(np.rint(np.clip((intensity-lo)/(hi-lo),0,1)*255).astype('uint8'))
def census():
    entries={k:[] for k in LOC}
    paths=[]
    for g in ('7','3','raw3','wm'):
        for i in range(1,10 if g=='wm' else 11):
            p=ARCHIVE/g/f'{i:02d}.json'
            s=load(p)
            assert s['version']==sha(HERE/'match.py')+'-'+sha(HERE/'panel_defs.py')
            assert s['source']==sha(dataset(g,i))
            for k in valid(g):entries[k].append(represent(g,i,k,s))
            paths.append(p)
    return entries,paths
def reference_tasks(k):
    if k[0]=='b':return []
    if k.endswith('sa'):return ['cerebellum']
    if k=='wm_co':return ['thal_cor']
    if k=='wm_ax':return ['thal_ax']
    if k.endswith('ax'):return ['caudate','putamen','thalamus']
    return ['hippocampus']
def build():
    entries,paths=census()
    OUTP.mkdir(exist_ok=True,parents=True)
    ranking=[];results={};tab=[]
    for k,e in entries.items():
        e.sort(key=lambda a:-a['score']);top=e[0]
        second=next(r for r in e if r['subject']!=top['subject'])
        difference=top['score']-second['score']
        for i,t in enumerate(e):
            ranking.append(dict(key=k,rank=i+1,id=t['subject'],source=t['scan'],integer_ncc=t['score'],
                 fit_ncc=t['fit']['cc'],layer_float=t['fit']['layer'],nearest=t['fit']['nearest'],flip=t['fit']['flip']))
        accepted=bool(top['score']>=MIN_CC and difference>=MIN_GAP)
        plan=reference_tasks(k)
        primary=bool(accepted and plan)
        scan=(top['subject']+'_'+('3T' if top['scan'].endswith('3') else '7T')) if accepted else None
        base=dict(key=k,doi=DOIS['thala' if k.startswith('wm') else 'pair'],figure=('Fig. 1'+('a' if k.endswith('co') else 'b')) if k.startswith('wm') else 'Fig. 1'+k[0],
             accepted=accepted,used=primary,independent_case=top['subject'] if accepted else None,volume=scan,tasks=plan if primary else [],
             best=top,runner=second['subject'],second_ncc=second['score'],gap=difference,
             plane=mapping(k,top) if accepted else None,role="illustration" if primary else ("contrast check" if accepted else "insufficient match"))
        results[k]=base
        row=dict(key=k,doi=base['doi'],panel=base['figure'],accepted=accepted,score_plans=primary,tasks='|'.join(base['tasks']),
                 id=base['independent_case'],scan=scan,source_grid=top['scan'] if accepted else None,correlation=top['score'],
                 next_other_person=second['score'],delta_ncc=difference,role=base['role'])
        if accepted:
            p=base['plane']
            row.update(zero_based_index=p['index_0'],axis=p['axis'],spacing_mm=p['pitch_mm'],
                   **{'center_'+x:p['position_native'][i] for i,x in enumerate('RAS')},
                   **{'normal_'+x:p['normal_native'][i] for i,x in enumerate('RAS')})
        tab.append(row)
        rawcrop(k).save(OUTP/(k+'_paper.png'))
        matched(k,top).save(OUTP/(k+'_match.png'))
        print(k,base['volume'],top['fit']['nearest'],round(top['score'],3),'gap',round(difference,3),base['role'])
    assert len(entries)==10
    assert all(results[k]['accepted'] for k in entries if k.startswith('a'))
    assert len({results[k]['volume'].split('_')[0] for k in entries if k.startswith('a')})==1
    csvfile(OUTP/'ranking.csv',ranking);csvfile(OUTP/'planes.csv',tab)
    save(INDEX,dict(source=sign(paths+[HERE/f for f in ('panels.py','match.py','panel_defs.py','transforms.py')]+[fig('a7_ax'),fig('wm_ax')]),
         ncc_min=MIN_CC,other_subject_gap_min=MIN_GAP,panels=results,
         note="Retrospectively matched author figures. Confidence filter chosen after image retrieval, before strategy inference. Layer indices are our estimates, not supplied scanner prescriptions. The axial panel is reused for three ROI tasks."),True)
if __name__=="__main__":build()
