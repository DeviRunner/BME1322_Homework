"""Verify extracted model operation, checksums, packet shapes and independent view references."""
import subprocess,sys,zipfile,hashlib,tempfile,io,json
from pathlib import Path
import numpy as np
from . import WORK,MAN,ROOT,HERE,OUT,save,load,sha
from .release import REG,MODEL,PLAN
from .plan_runner import casepath
from .render import csvrows
def model():
    with tempfile.TemporaryDirectory(dir=WORK) as dir:
        dest=Path(dir).resolve()
        with zipfile.ZipFile(MODEL) as src:
            for name in src.namelist():
                if not (dest/name).resolve().is_relative_to(dest):raise ValueError(name)
            src.extractall(dest)
        query=dest/'scout-lab'
        result=query/'result.json'
        cp=subprocess.run([sys.executable,'-X','utf8','-m','abc_eval.standalone','--scout','example.npz',
            '--task','hippocampus','--output',str(result)],cwd=query,capture_output=True,timeout=185)
        if cp.returncode:raise RuntimeError(cp.stderr.decode('utf8','replace')[-980:])
        a=load(result);b=load(casepath("UNC10_7T",2))
        diff=np.max(abs(np.array(a['registration']['B']['scanner_from_atlas'])-b['registration']['scanner_from_atlas']))
        assert diff<1.e-5
        for k in 'ABC':
            ra=a['planning']['plans'][k]
            rb=b['plans']['hippocampus']['plans'][k]
            assert ra['preview']==rb['preview']
            np.testing.assert_allclose(ra['centerRAS'],rb['centerRAS'],atol=1.e-4)
        assert a['planning']['views']==3
        print('Isolated inference matches sealed predictions',diff)
        return dict(max_transform_delta=float(diff),three_previews_reproduced=True)
def check(p):
    dig=load(p.with_suffix('.json'));assert sha(p)==dig['sha256']
    with zipfile.ZipFile(p) as z:
        names=z.namelist()
        n=0
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            h,k=line.split("  ",1)
            raw=z.read(k)
            assert hashlib.sha256(raw).hexdigest()==h
            if k.startswith("inputs/"):
                with np.load(io.BytesIO(raw),allow_pickle=False) as a:
                    assert set(a.files)=={'images','pixel_to_scanner'} and a['images'].shape==(3,161,161)
                n+=1
        if p==PLAN:
            assert n==4*load(MAN/'plan_subjects.json')['audit']['scans']
            for k,u in json.loads(z.read('reference/display_audit.json'))['panels'].items():
                if u['used']:
                    assert u['redisplayed']>.89
                    for b in ['match','paper']:
                        name=k+'_'+b+'.png'
                        assert z.read('reference/figures/'+name)==(OUT/'paper_planes'/name).read_bytes()
            for name in names:
                if name.startswith('reference/figures/') and name.endswith('.npz'):
                    with np.load(io.BytesIO(z.read(name))) as rec:
                        assert rec['image'].ndim==2 and rec['pixel_to_native'].shape==(4,4)
            assert sum(k.endswith('_T2w.nii.gz') for k in names)==40
            assert len([k for k in names if k.startswith("reference/figures/") and k.endswith(".npz")])==8
        if p==REG:assert n==608
        if p.name=='05-cross-field-test.zip':assert n==792
        if p.name=='06-retrospective-afids.zip':assert n==240
        print(p.name,len(names),'verified entries',n,'packets',flush=True)
    return dict(**dig,n_packets=n)
if __name__=='__main__':
    first={'inference':model(),'model':check(MODEL),'registration':check(REG)}
    if PLAN.exists():first['planning']=check(PLAN)
    for k,extra in [('training','04-training-set.zip'),('crossfield','05-cross-field-test.zip'),('retrospective','06-retrospective-afids.zip')]:
        if (HERE/'release'/extra).exists():first[k]=check(HERE/'release'/extra)
    save(OUT/'archive-checks.json',first)
