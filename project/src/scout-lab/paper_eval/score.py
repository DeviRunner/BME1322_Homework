"""Score frozen scanner outputs against full publication windows. No visual search, no model calls."""
from . import *
from .windows import PLOTS
import numpy as np, nibabel as nib
from PIL import Image
from scipy.ndimage import map_coordinates, binary_erosion,binary_dilation
from functools import lru_cache
from collections import Counter

def transform(H,r):return r@H[:3,:3].T+H[:3,3]
def deg(a,b):return float(np.degrees(np.arccos(np.clip(abs(a@b)/np.linalg.norm(a)/np.linalg.norm(b),0.,1.))))
def center_n(c,m):return transform(m,np.array(c['center_native']))
def grid(c):
    l,t,r,b=c['bbox']
    y,x=np.mgrid[:b-t,:r-l]
    return np.asarray(c['origin_native'])+x[:,:,None]*np.asarray(c['u_pixel'])+y[:,:,None]*np.asarray(c['v_pixel'])
def clip(c):
    with Image.open(PLOTS[c['study']]) as f:
        a=np.asarray(f.convert("RGB"),dtype=float)
    l,t,r,b=c['bbox']
    return a[t:b,l:r]
def intensity_mask(c):
    q=clip(c);gray=q.mean(axis=2)
    mask=np.ones_like(gray,dtype=bool)
    if c['study']=='NF':mask=binary_erosion(q[:,:,0]-q[:,:,1]>43,iterations=3)
    if c['study']=='UN':
        mask=~binary_dilation(np.ptp(q,axis=-1)>26)
        mask&=gray<248
    if c['study']=='TH':mask=~binary_dilation(np.ptp(q,axis=-1)>26,iterations=2)
    edge=9 if c['study']=='TU'else 2
    mask[:edge]=False;mask[-edge:]=False;mask[:,:edge]=False;mask[:,-edge:]=False
    return gray,mask
def metric(refer,motion,stack,data):
    pts=transform(motion,grid(refer))
    ctr=center_n(refer,motion)
    np.testing.assert_allclose(pts.mean(axis=(0,1)),ctr,atol=.00001)
    F=np.array(stack['voxelColumnRowLayerToScannerRAS'])
    v=transform(np.linalg.inv(F),pts)
    mid=transform(np.linalg.inv(F),ctr)
    N=np.asarray(stack['sliceDirection'])
    n=motion[:3,:3]@np.array(refer['normal_native'])
    angle=deg(n,N)
    layer=stack['preview']-1
    pix=np.array(stack['matrixColumnsRowsSlices'])
    assert tuple(pix)==data.shape
    width=stack['thickness']
    assert stack['gap']==0
    same=stack['plane']==refer['plane']
    # Fraction of the full published field. No trimming to the anatomy or the overlap.
    valid=(v>=-.5)&(v<=pix-.5)
    xy=valid[:,:,:2].all(axis=2)
    c_ok=(mid>=-.5)&(mid<=pix-.5)
    d=abs((mid[2]-layer)*width)
    off=(v[:,:,2]-layer)*width
    signed=float((ctr-np.asarray(stack['slices'][layer]['centerRAS']))@N)
    np.testing.assert_allclose(abs(signed),d,atol=.0001)
    dist_mm=float(np.sqrt(np.mean(off**2)))
    near=int(np.argmin(abs(mid[2]-np.arange(stack['count']))))
    out=dict(window=refer['key'],reference=refer['plane'],same_plane=bool(same),angle_deg=angle,offset_mm=float(d),
       recommended_RMS_mm=dist_mm,center_in_fov=bool(c_ok[:2].all()),center_in_stack=bool(c_ok.all()),
       footprint_pct=100.*float(xy.mean()),window_in_stack_pct=100.*float(valid.all(axis=2).mean()),
       window_in_recommended_pct=100.*float((xy&(np.abs(off)<=width/2)).mean()),
       nearest_layer=near+1,nearest_offset_mm=float(abs(mid[2]-near)*width),
       projected_center_x=float(mid[0]),projected_center_y=float(mid[1]),projected_layer_1based=float(mid[2]+1),
       strict=bool(same and angle<=5 and d<=3 and c_ok[:2].all()),NCC=None)
    out['strict_window']=bool(out['strict']and out['footprint_pct']>=90 and dist_mm<=3)
    out['ncc_state']='different_orientation' if not same else 'different_contrast'
    if same and refer['study'] in ('TU','UN','TH','NF'):
        y,mask=intensity_mask(refer)
        valid=mask&(v[:,:,:2]>=0).all(axis=2)&(v[:,:,:2]<=pix[:2]-1).all(axis=2)
        out['ncc_state']='insufficient_overlap'
        out['ncc_frac_valid']=float(valid.sum()/max(1,mask.sum()))
        if out['ncc_frac_valid']>=.6 and valid.sum()>=250:
            x=map_coordinates(data[:,:,layer],v[:,:,:2][valid].T,order=1,prefilter=False)
            if np.std(x)>1.e-6:
                out['NCC']=float(np.corrcoef(x,y[valid])[0,1])
                out['ncc_state']='within_window'
    return out
def med(x):return float(np.median(x))if len(x)else None
def get_rows():
    f=checkseal()
    seal=read(OUT/'scans_sealed.json')
    assert seal['decisions']==sha(OUT/'decisions_sealed.json')
    assert read(OUT/'decisions_sealed.json')['semantic']==sha(OUT/'semantics.json')
    sources=read(WORK/'sources.json')
    refs=read(OUT/'panels.json')
    semantics=read(OUT/'semantics.json')
    trials=[];allm=[];summary=[]
    for e in semantics:
        sid,arm=e['id'].split('-')
        cases=[s for s in sources if s['study']==sid]
        panels=[r for r in refs if r['study']==sid]
        views=list(dict.fromkeys(c['plane']for c in panels))
        evals=[];acqs=[]
        for c in cases:
            for tr in (1,2,3):
                k=run_key(e['id'],c['code'],tr)
                row=dict(id=e['id'],study=sid,arm=arm,volume=c['code'],trial=tr,run=k,state=e['stage'],plane=e['plane'],target=e['target'])
                if e['stage']=='planned':
                    job=scanpath(k)
                    assert sha(job/'done.json')==seal['results'][k]
                    status=read(job/'done.json')
                    assert all(sha(job/g)==h for g,h in status['files'].items())
                    row.update(state=status['state'])
                    if row['state']=='acquired':
                        base=c['code']+'-p'+str(tr);sim=WORK/'scouts'/base
                        assert sha(sim/'simulator.json')==seal['simulators'][base]
                        info=read(sim/'simulator.json')
                        assert info['input_sha']==status['packet']==sha(sim/'input.npz')
                        motion=np.array(info['motion'])
                        plan=read(job/'plan.json')
                        assert plan['registration']=='B'and plan['strategy']=='C'
                        assert plan['plane']==e['plane']
                        image=nib.load(job/'stack.nii.gz')
                        data=np.asanyarray(image.dataobj)
                        np.testing.assert_allclose(image.affine,plan['voxelColumnRowLayerToScannerRAS'],atol=2.e-5)
                        row.update(preview=plan['preview'],layers=plan['count'],mm=plan['thickness'],fov_x=plan['fov'][0],fov_y=plan['fov'][1],
                            review=plan['review'],flags='|'.join(plan['reviewFlags']),search=plan['search'])
                        acqs.append(row)
                trials.append(row)
                for r in panels:
                    if r['source']!=c['code']:continue
                    item=dict(**row,window=r['key'],reference=r['plane'])
                    if row['state']=='acquired':
                        item.update(metric(r,motion,plan,data))
                        evals.append(item)
                    allm.append(item)
        success=len(acqs)==len(cases)*3
        same=[z for z in evals if z['same_plane']]
        sig=success and all(any(r['source']==a['code'] and r['plane']==e['plane'] for r in panels)for a in cases)
        def med_by_source(k):
            arr=[]
            for s in cases:
                x=[r[k]for r in same if r['volume']==s['code'] and r.get(k)!=None]
                if x:arr.append(med(x))
            return med(arr)
        row=dict(id=e['id'],study=sid,arm=arm,ref_views=views,n_panels=len(panels),output=bool(success),
         completed_stacks=len(acqs),orientation_match=bool(sig),axial_baseline=('axial' in views),
         comparable=len(same),compared=len(evals),angle=med_by_source('angle_deg'),offset=med_by_source('offset_mm'),
         stack_ratio=med_by_source('window_in_stack_pct'),near=med_by_source('nearest_offset_mm'),
         rms=med_by_source('recommended_RMS_mm'),ncc=med_by_source('NCC'),
         review=sum(bool(z['review'])for z in acqs),strict=sum(z['strict']for z in evals),strict_window=sum(z['strict_window']for z in evals),
         poses_any=sum(any(z['strict']for z in evals if z['trial']==t and z['volume']==c['code'])for c in cases for t in [1,2,3]))
        summary.append(row)
        print(row['id'],'out',success,'view',sig,'paired',len(same),'angle/mm/stack/near', [round(row[x],3)if row[x]!=None else '-' for x in ('angle','offset','stack_ratio','near')],'strict',row['strict'],row['strict_window'],'review',row['review'],'any',row['poses_any'])
    assert len(allm)==126 and len(trials)==42
    return trials,allm,summary
def aggregate(group,trials,windows):
    single=[s for s in group if len(s['ref_views'])==1]
    hit=[r for r in group if r['orientation_match']]
    actual=[r for r in windows if r['state']=='acquired']
    return dict(questions=len(group),completed=sum(s['output']for s in group),matched=len(hit),single_match=sum(s['orientation_match']for s in single),
        single_total=len(single),axial=sum(s['axial_baseline']for s in group),axial_single=sum(s['axial_baseline'] for s in single),stacks=sum(s['completed_stacks']for s in group),
        review=sum(s['review']for s in group),strict=sum(s['strict']for s in group),strict_window=sum(s['strict_window']for s in group),
        any_strict=sum(s['strict']>0 for s in group),all_rows=len(windows),scored=len(actual),same=sum(s['comparable']for s in group),
        median_geom={k:med([s[k]for s in hit])for k in ('offset','angle','near')},applied=dict(Counter(z.get('search')for z in trials if z.get('search'))))
def main():
    trials,allm,summ=get_rows()
    results={}
    for arm in ('EN','ZH'):
        results[arm]=aggregate(*[[r for r in arr if r['arm']==arm]for arr in (summ,trials,allm)])
    print(results)
    for name,rows in [('trials',trials),('scores',allm),('summary',summ)]:
        table(OUT/(name+'.csv'),[{k:('|'.join(v) if isinstance(v,list)else v) for k,v in r.items()}for r in rows])
        write(OUT/(name+'.json'),rows)
    write(OUT/'totals.json',results)
if __name__=='__main__':main()
