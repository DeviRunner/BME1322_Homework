"""Exercise the real local app in an isolated test browser. No microphone or network access needed."""
from ..app import App,HERE
from pathlib import Path
import json,os,subprocess,threading,sys
from contextlib import contextmanager,nullcontext
import nibabel as nib
import numpy as np
from PIL import Image

@contextmanager
def running(portable, live=False):
    if portable:
        root=HERE/'work'/'extracted-openai'/'Atlas-MRI-Agent'
        cmd=[str(root/'runtime'/'python.exe'),'-B','-s','-E','-X','utf8','-m','scan_agent.app','--no-open']
        if live:cmd.append('--openai')
        with subprocess.Popen(cmd,cwd=root/'scout-lab',stdout=subprocess.PIPE,text=True,encoding='utf8') as child:
            try:
                start=child.stdout.readline().strip()
                if 'http://127.0.0.1:' not in start:raise RuntimeError('Isolated launch failed')
                yield start.split()[-1]
            finally:
                if child.poll() is None:child.terminate()
                child.wait(timeout=10)
    else:
        with App(0,start_model='gpt-6.2-sol' if live else None) as srv:
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            try:yield 'http://'+srv.host+'/'
            finally:srv.shutdown()

def run():
    args=sys.argv[1:]
    env=dict(os.environ)
    extra=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'
    if extra.exists():env.setdefault('NODE_PATH',str(extra))
    work=HERE/'work'/'qa'
    work.mkdir(parents=True,exist_ok=True)
    test_api='ai' in args
    live='--live-sol' in args or '--live-mini' in args
    if live and (test_api or set(args)-{'portable','--live-sol','--live-mini'}):
        raise ValueError('Run the live API smoke check separately.')
    if test_api:
        if 'portable' in args:raise ValueError('Use the in-process test transport for the API suite')
        from .test_openai import fake_openai
    with (fake_openai() if test_api else nullcontext()),running('portable' in args, live) as url:
        cmd=['node',str(HERE/'tests'/'browser.cjs'),url,str(work),*args]
        subprocess.run(cmd,env=env,check=True,timeout=260)
    if set(args).intersection(('short','layout','voice','speech-matrix','fluid','ai','--live-mini')):return
    plan=json.loads((work/'current.json').read_text(encoding='utf8'))
    assert plan['simulationOnly'] and (plan['registration'],plan['strategy'])==('B','C')
    nii=nib.load(work/'current.nii.gz')
    png=np.asarray(Image.open(work/'current.png').convert('L'))
    assert list(nii.shape)==plan['matrixColumnsRowsSlices']
    assert np.allclose(nii.affine,plan['voxelColumnRowLayerToScannerRAS'],atol=.0001)
    frame=nii.dataobj[:,:,plan['preview']-1].T
    assert frame.shape==png.shape and np.corrcoef(frame.ravel(),png.ravel())[0,1]>.92
    print('Verified PNG, three-dimensional NIfTI affine, B + C prescription',nii.shape)
if __name__=='__main__':run()
