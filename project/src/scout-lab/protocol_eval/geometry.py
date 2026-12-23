"""Score the sealed 18-person replay with held-back T2 affines and manual labels."""
from collections import defaultdict
from pathlib import Path
import numpy as np
import nibabel as nib
from .physical import SUBJECTS,TARGET
from .score import emit,ARMS
from .capture import read,OUT,sha,fixed

def direction(x,y):
    x,y=np.asarray(x),np.asarray(y)
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(x,y)),abs(x@y))))

def reference(i):
    dir=TARGET/'data/chu'
    code=f'sub-{i:02d}'
    labels=read(TARGET/'extension_score_sources.json')
    alignment=read(TARGET/f'work/validation_v1/chu-{i:02d}/alignment.json')
    H=np.asarray(alignment['T1_from_T2'])
    t2=dir/(code+'_acq-t2wspace04x04x10_T2w.nii.gz')
    assert sha(t2)==alignment['T2']==labels[t2.name]
    t=nib.load(t2)
    resolution=nib.affines.voxel_sizes(t.affine)
    np.testing.assert_allclose(sorted(resolution),[.4,.4,1],atol=.012)
    axes=(H@t.affine)[:3,:3][:,resolution<.55]
    N=np.cross(axes[:,0],axes[:,1])
    xyz=[];long=[]
    for side in ('L','R'):
        f=dir/f'{code}-{side}.nii.gz'
        assert sha(f)==labels[f.name]
        mask=nib.load(f)
        arr=np.asanyarray(mask.dataobj)
        index=np.argwhere((arr>0)&(arr!=5))
        coords=nib.affines.apply_affine(H@mask.affine,index)
        assert len(coords)>100
        xyz.append(coords)
        long.append(np.linalg.eigh(np.cov(coords.T))[1][:,-1])
    return N,np.array(long),np.stack([s.mean(axis=0) for s in xyz]),np.vstack(xyz)

def main():
    assert all(sha(OUT/f)==h for f,h in read(OUT/'visits.lock.json').items())
    allrows=read(OUT/'visits.json')
    assert len(allrows)==len({(r['arm'],r['person'],r['trial']) for r in allrows})==162
    records=[]
    for i in SUBJECTS:
        N,long,sides,xyz=reference(i)
        for trial in (1,2,3):
            paired=[r for r in allrows if r['person']==i and r['trial']==trial]
            assert [r['arm'] for r in paired]==list(ARMS)
            for r in paired:
                stack=r['plan']
                assert r['motion']==paired[0]['motion'] and stack['atlasToScannerRAS']==paired[0]['plan']['atlasToScannerRAS']
                M=np.asarray(r['motion'])
                R=M[:3,:3]
                points=nib.affines.apply_affine(M,xyz)
                frames=np.array([stack[k]for k in ('screenRight','screenUp','sliceDirection')])
                np.testing.assert_allclose(frames@frames.T,np.eye(3),atol=1e-5)
                norm=frames[-1]
                box=np.array([*stack['fov'],stack['thickness']*stack['count']])/2
                inside=(np.abs((points-stack['centerRAS'])@frames.T)<=box).all(axis=1)
                off=np.mean(np.abs((nib.affines.apply_affine(M,sides)-r['center'])@norm))
                records.append(dict(arm=r['arm'],person=i,trial=trial,basis=r['basis'],review=int(stack['review']),
                    angle_deg=direction(norm,R@N),pca_deg=float(np.mean([direction(norm,R@a)for a in long])),
                    offset_mm=float(off),coverage_pct=float(100*inside.mean()),scan_hash=r['scan_hash']))
    emit('physical_poses.csv',records)
    metrics=['angle_deg','pca_deg','offset_mm','coverage_pct']
    people=[]
    for arm in ARMS:
        for i in SUBJECTS:
            g=[r for r in records if r['arm']==arm and r['person']==i]
            people.append(dict(arm=arm,person=i,**{k:float(np.mean([s[k] for s in g])) for k in metrics}))
    emit('physical_subjects.csv',people)
    rows=[]
    idx=np.random.default_rng(21007).integers(0,len(SUBJECTS),(20000,len(SUBJECTS)))
    for k in metrics:
        arr=np.array([[v[k] for v in people if v['arm']==a] for a in ARMS])
        for j,a in enumerate(ARMS):
            d=arr[j]-arr[0];ci=np.percentile(d[idx].mean(axis=1),[2.5,97.5])
            better=d if k=='coverage_pct' else -d
            rows.append(dict(arm=a,metric=k,n=18,mean=float(arr[j].mean()),delta_v1=float(d.mean()),
                    lo=float(ci[0]),hi=float(ci[1]),better=int((better>1.e-8).sum()),worse=int((better< -1.e-8).sum())))
        print(k,arr.mean(axis=1))
    emit('physical_summary.csv',rows)
    same=sum(a['scan_hash']==b['scan_hash'] for a,b in zip(records[1::3],records[2::3]))
    checks=[sum(r['review']for r in records if r['arm']==a) for a in ARMS]
    print('V2/V3 identical scanner display buffers',same,'/54. Reviews:',checks)
    fixed(OUT/'physical.json',dict(summary=rows,identical_v2_v3=same,reviews=checks))
if __name__=='__main__':main()
