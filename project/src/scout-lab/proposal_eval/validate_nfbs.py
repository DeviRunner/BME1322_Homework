"""Post-hoc independent check against every foreground voxel and scout-mask QA."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys,time
import numpy as np
import nibabel as nib
from .acquire import load,sha,save,DATA,LOC,OUT,roster,packet
from .box_geometry import support_file
from .fov_stats import EDGES,read,write
from simulate import Scanner

def audit(r,pred,measured,inputs):
    f=support_file(r)
    m=nib.load(f);v=np.asanyarray(m.dataobj)>0
    xyz=np.array(np.nonzero(v),dtype=np.float64)
    xyz-=(np.array(v.shape)[:,None]-1)/2
    vox=m.affine[:3,:3]
    xyz=vox@xyz
    native=np.eye(4);native[:3,:3]=vox;native[:3,3]=-vox@((np.array(v.shape)-1)/2)
    count=0;worst=0.;stats=[]
    for t in r['trials']:
        k=t['packet'];T=np.array(t['M']);view=pred[k]['plans']
        # The signed support of all foreground pixels on the three estimated
        # anatomical axes. No convex hull or reference orientation is used here.
        V=np.array(view['axial']['adaptive']['P'])[:3,:3]
        A=V.T@T[:3,:3]
        Y=A@xyz
        ext=np.sum(abs(A@vox),axis=1)*.5
        low=Y.min(1)-ext;high=Y.max(1)+ext
        bounds={'axial':(low[:2],high[:2]),'sagittal':(np.array([-high[1],low[2]]),np.array([-low[1],high[2]]))}
        for direction,(a,b) in bounds.items():
            for key in ['adaptive','fixed','standard','checked','fixed_after']:
                d=view[direction][key]
                mat=np.array(d['P']);hw,hh=np.array(d['wh'])/2
                x,y=mat[:3,:2].T@(mat[:3,3]-T[:3,3])
                left=hw+a[0]-x;right=hw-b[0]+x;top=hh-b[1]+y;bottom=hh+a[1]-y
                expected=[float(measured[(k,direction,key)][e]) for e in EDGES]
                worst=max(worst,np.max(abs(np.array([left,right,top,bottom])-expected)))
                count+=4
        del Y
        assert worst<1.e-5
        packet_info=inputs[k]
        mfile=LOC/'pred_masks'/(k+'.npy')
        assert sha(mfile)==packet_info['prediction'] and sha(packet(k))==packet_info['image']
        pred2=np.load(mfile,allow_pickle=False)>=128
        truth=Scanner(v.astype('f4'),T@native).scout(1,noise=0.)['images']>.5**.82
        dice=2*np.sum(pred2&truth,(1,2))/(np.sum(pred2,(1,2))+np.sum(truth,(1,2)))
        # Scanner-vertical excess extent (signed) in the two upright scouts.
        def height(a):return np.nonzero(a)[0].min()
        above=[1.5*(height(truth[j])-height(pred2[j])) for j in (1,2)]
        stats.append(dict(id=r['id'],pose=t['pose'],packet=k,dice=dice.mean(),axial=dice[0],coronal=dice[1],sagittal=dice[2],
                     extra_up_cor=above[0],extra_up_sag=above[1],foreground=int(xyz.shape[1])))
    return stats,count,worst
def job(args):return audit(*args)
def main(workers):
    seal=load(OUT/'score_seal.json');assert sha(OUT/'fov.csv')==seal['file']
    assert sha(OUT/'plans.json')==load(OUT/'plans_seal.json')['plans']
    p=load(OUT/'plans.json')
    m={(d['packet'],d['view'],d['method']):d for d in read(OUT/'fov.csv') if d['role']=='nfbs'}
    headers={r['packet']:r for r in load(OUT/'support_seal.json')['records']}
    jobs=[]
    for r in sorted((s for s in roster() if s['role']=='nfbs'),key=lambda s:s['id']):
        keys={t['packet'] for t in r['trials']}
        jobs.append((r,{k:p[k] for k in keys},{k:v for k,v in m.items() if k[0] in keys},{k:headers[k] for k in keys}))
    tic=time.time();rows=[];total=0;err=0.
    with ProcessPoolExecutor(workers) as pool:
        for i,(b,n,e) in enumerate(pool.map(job,jobs),1):
            rows+=b;total+=n;err=max(err,e)
            if i%25==0:print(i,total,round(time.time()-tic,1),flush=True)
    assert len(rows)==375 and total==15000
    write(OUT/'nfbs_verification.csv',rows)
    chk=dict(metric='Independent full foreground-voxel check of both views for all five AC-centred policies, all three poses.',
          n=125,edges=total,maximum_difference_mm=err,score=sha(OUT/'score_seal.json'),code=sha(__file__),
          reference='Noise-free NFBS mask through the same 5 mm profile. QA only. Each participant contributes the first pose to the summary.',
          mean_dice=float(np.mean([r['dice'] for r in rows[::3]])),
          median_up_mm=[float(np.median([r[k] for r in rows[::3]])) for k in ['extra_up_cor','extra_up_sag']])
    save(OUT/'nfbs_verification.json',chk,True);print(chk)
if __name__=='__main__':main(int(sys.argv[1]) if len(sys.argv)>1 else 3)
