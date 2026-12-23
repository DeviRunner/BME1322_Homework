"""Reconstruct a group illustration from real T1 intensities, after locking predictions.

Use identical 5 mm integration and a 0..100 normalized screen grid for each participant.
The stack centre and direction match those used to measure the central mask cross-sections.
"""
import numpy as np
import nibabel as nib
from geometry import Stack, points
from simulate import Scanner,sample
from proposal_eval.acquire import grid
from . import ROOT,LOCAL,HERE,load,verify_files,sha


def display(scanner,d,res=300):
    P,wh = np.array(d['P']),np.array(d['wh'])
    stack = Stack(P[:3,3],*P[:3,:3].T,wh,1,5.,1,'UNC mean 5 mm')
    ys,xs = np.mgrid[0:res,0:res]
    sx,sy = (xs+.5)/res-.5,.5-(ys+.5)/res
    xyz = stack.center[:,None,None] + (stack.u*wh[0])[:,None,None]*sx + (stack.v*wh[1])[:,None,None]*sy
    values = np.mean([sample(scanner.image,scanner.voxel_to_scanner,xyz+stack.n[:,None,None]*z)
                      for z in ((np.arange(8)+.5)/8.-.5)*5.],axis=0)
    # Pixel positions are exactly the normalized screen coordinates used in the tables.
    projected = (points(np.linalg.inv(P),xyz.transpose(1,2,0))[:,:,:2]*[100,-100]/wh+50.)
    np.testing.assert_allclose(projected,np.stack([xs+.5,ys+.5],axis=2)*100/res,atol=1e-6)
    return values


def main():
    verify_files(load(HERE/'unc_seal.json')['inputs'])
    plans = load(HERE/'unc_plans.json')
    group = []
    for r in load(HERE/'unc_scans.json'):
        if r['field']!=3:
            continue
        assert sha(ROOT/r['source'])==r['sha']
        raw = nib.load(ROOT/r['source'])
        t = r['trials'][0]
        assert t['pose']==1
        scanner = Scanner(np.asanyarray(raw.dataobj,dtype=np.float32),np.asarray(t['M'])@grid(raw))
        p = plans[t['packet']]['plans']['axial']
        assert p['fixed']['P']==p['adaptive']['P']
        img = np.stack([display(scanner,p[m]) for m in ('fixed','adaptive')])
        group.append(np.clip(img/np.percentile(img,99.5),0.,1.))
    assert len(group)==10
    mean = np.mean(group,axis=0)
    assert np.isfinite(mean).all()
    LOCAL.mkdir(exist_ok=True)
    np.save(LOCAL/'mean_3t_axial.npy',mean,allow_pickle=False)
    print('Group-average 5 mm central sections',mean.shape)

if __name__=='__main__':
    main()
