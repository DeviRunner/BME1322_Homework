"""Verify that a clean extraction, without any public test data, can reproduce the exported CNN."""
import os,sys,hashlib,tempfile,zipfile,subprocess,shutil
from pathlib import Path
import numpy as np
from . import HERE,WORK,MODELS,OUT,load,sha,save
def run():
    file=HERE/'release/04-training-set.zip'
    expected=load(file.with_suffix('.json'))['sha256']
    if sha(file)!=expected:raise ValueError('Training set checksum')
    with tempfile.TemporaryDirectory(dir=WORK) as out:
        base=Path(out)
        with zipfile.ZipFile(file) as z:
            for name in z.namelist():
                if not (base/name).resolve().is_relative_to(base):raise ValueError('Unexpected archive path')
            z.extractall(base)
            for row in (base/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
                h,name=row.split('  ',1)
                assert sha(base/name)==h
        print('Archive verified in clean directory',flush=True)
        a=load(base/'original/cnn.json')
        env=os.environ.copy()
        env.pop('PYTHONPATH',None)
        args=[sys.executable,'-X','utf8','-u','-m','abc_eval.train']
        for k,v in a['config'].items():args.extend(['--'+k,str(v)])
        subprocess.run(args,cwd=base,env=env,check=True)
        out=base/'abc_eval/models/cnn'
        b=load(out/'cnn.json')
        assert a['trainer']==b['trainer'] and a['source']==b['source']
        exact={}
        with np.load(MODELS/'cnn/portable.npz',allow_pickle=False) as u,np.load(out/'portable.npz',allow_pickle=False) as v:
            assert set(u.files)==set(v.files)
            for k in u.files:
                exact[k]=float(np.max(np.abs(u[k]-v[k])))
        record=dict(archive=expected,initial=a['valid'],replicate=b['valid'],same_epoch=b['valid']['epoch']==a['valid']['epoch'],
                 initial_weights=a['weights'],replicate_weights=b['weights'],max_diffs=exact,
                 max_abs=max(exact.values()),initial_npz=a['portable'],replicate_npz=b['portable'],
                 same_export=a['portable']==b['portable'],torch=b['torch'])
        save(OUT/'development'/'reproduction.json',record)
        print('Same selected epoch',record['same_epoch'],'maximum tensor error',record['max_abs'],'same export checksum',record['same_export'])
if __name__=='__main__':run()
