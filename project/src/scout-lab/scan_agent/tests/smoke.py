"""Developer-only contract checks for the local simulator, no evaluation runs or labels in the UI."""
from pathlib import Path
import sys, gzip, time, json
import nibabel as nib
import numpy as np
from scipy.spatial.transform import Rotation
from scan_agent.scanner import pool, Visit, new_pose, ROOT, checked_plan
from abc_eval.plan_agent import register,prescribe
from abc_eval import MAN,load
def verify():
    inputs=pool()
    assert inputs
    rng=np.random.default_rng(3108392)
    for i in range(500):
        f=new_pose(rng)
        assert np.max(abs(f[:3,3]))<10 and np.rad2deg(Rotation.from_matrix(f[:3,:3]).magnitude())<10
    plans=load(MAN/'commands.json')
    chosen=[0,12,24,36,len(inputs)-1] if len(inputs)>=37 else [0]
    if '--all' in sys.argv:chosen=range(len(inputs))
    for i in chosen:
        start=time.time()
        visit=Visit(inputs[i],rng)
        item=plans[['thalamus','hippocampus','caudate','cerebellum','putamen','sfg','cg'][i%7]]['plan']
        try:visit.prescribe(item);raise AssertionError()
        except ValueError:pass
        view=visit.localize()
        assert view is visit.localize()
        assert len(view['images'])==3 and view['size']==161
        assert np.allclose((view['frames']@np.array([80,80,0,1]))[:,:3],0)
        saved=visit.scanner
        visit.scanner=None
        result=visit.prescribe(item)
        assert set(result)=={'ticket','stack'}
        st=result['stack']
        assert st['registration']=='B' and st['strategy']=='C'
        assert st['review'] == bool(st['reviewFlags'])
        if i in (0,12,36):
            info=register(visit.scouts,load(MAN/'reg_frozen.json')['selection']['B'])
            comparison=prescribe(info,item,visit.scouts)['plans']['C']
            for key in ('centerRAS','sliceDirection','screenRight','screenUp','count','preview','fov','thickness'):
                assert np.allclose(st[key],comparison[key],atol=1.e-6),key
        visit.scanner=saved
        raw=visit.scan(result['ticket'])
        dim=st['matrixColumnsRowsSlices']
        assert len(raw)==np.prod(dim) and np.std(visit.signal)>0 and visit.scan(result['ticket'])==raw
        if i in (0,36):
            image=nib.Nifti1Image.from_bytes(gzip.decompress(visit.nifti(result['ticket'])))
            assert np.allclose(image.affine,visit.affine,atol=2.e-5)
            assert np.array_equal(image.dataobj,visit.signal)
            assert image.shape==dim
            other=visit.prescribe(plans['hippocampus']['plan'])
            assert view is visit.localize()
            if other['ticket']!=result['ticket']:
                try:visit.scan(result['ticket']);raise AssertionError()
                except ValueError:pass
        print('complete',i+1,'/',len(inputs),f'{time.time()-start:.2f}s',flush=True)
if __name__=='__main__':verify()
