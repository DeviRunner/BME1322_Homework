"""A blinded, offline reader study on the exact first-pose scouts used by the GUI.

The reader page contains ONLY rendered localizers, task instructions, opaque case
codes and a protocol identifier. No scanner affines, labels, or planning results.
"""
import hashlib,json
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.spatial.transform import Rotation
from scan_agent.scanner import gray,picture
from simulate import Scanner
from geometry import homogeneous
from . import ROOT,HERE,LOCAL,LOCK,GROUPS,N,sha,load,save
from .infer import trial

PAGE=ROOT.parent/'Atlas-MRI-manual-FOV.html'
CODE={'NFBS':'N','LHSCPD':'L','SNSX':'S'}
PROTOCOL='brain-fov-reader-1'
WIDTH=220.
DEPTH={'axial':165.,'sagittal':153.}


def roster():
    persons=load(LOCK)['participants']
    cases=[]
    for g in GROUPS:
        for i,r in enumerate([x for x in persons if x['cohort']==g],1):
            fname,_,_=trial(r,0)
            token=hashlib.sha256(('pairing|'+fname).encode()).hexdigest()[:16]
            cases.append(dict(key=token,group=CODE[g],person=g+f'-{i:03d}',row=r))
    assert len(cases)==len({p['key'] for p in cases})==sum(N.values())
    return sorted(cases,key=lambda p:p['key'])


def decision_matrix(view,parameters):
    values=np.array(parameters,dtype=float)
    assert values.shape==(6,) and np.isfinite(values).all()
    if np.max(abs(values[:3]))>150.001 or np.max(abs(values[3:]))>45.001:
        raise ValueError('Values outside reader range')
    basis=np.eye(3) if view=='axial' else np.array([[0.,0.,1.],[-1.,0.,0.],[0.,1.,0.]])
    return homogeneous(Rotation.from_euler('xyz',values[3:],degrees=True).as_matrix()@basis,values[:3])


def reader_key():
    files=[HERE/'manual.py',HERE/'reader.template.html',HERE/'primary_seal.json',LOCK]
    return hashlib.sha256('|'.join(sha(p) for p in files).encode()).hexdigest()


def render(case):
    r=case['row']
    k,T,seed=trial(r,0)
    path=LOCAL/(k+'.json')
    assert sha(path)==load(HERE/'primary_seal.json')['records'][k]
    rec=load(path)
    raw=ROOT/r['source']
    assert sha(raw)==r['sha']
    x=Scanner.from_file(str(raw),T).scout(noise_seed=seed)
    h=hashlib.sha256(x['images'].tobytes()+x['pixel_to_scanner'].tobytes()).hexdigest()
    assert h==rec['input_hash']
    ims=[picture(gray(v,1.1,.032)) for v in x['images']]
    assert len(ims)==3 and all(s.startswith('data:image/png;base64,') for s in ims)
    return dict(key=case['key'],group=case['group'],ims=ims)


def main():
    cases=roster()
    with ProcessPoolExecutor(3) as pool:
        scouts=list(pool.map(render,cases))
    src=(HERE/'reader.template.html').read_text(encoding='utf8')
    assert src.count('__CASES__')==1 and src.count('__PROTOCOL__')==1
    text=src.replace('__PROTOCOL__',reader_key()).replace('__CASES__',json.dumps(scouts,separators=(',',':')))
    assert not any(s in text for s in ['scanner_from_atlas','reference_path','image_hash','_afids','lost_centres','review_flags','acquired_D','sub-C0'])
    assert all(set(r)=={'key','group','ims'} for r in scouts)
    PAGE.write_text(text,encoding='utf8',newline='\n')
    save(HERE/'reader_manifest.json',dict(schema=PROTOCOL,version=reader_key(),sha256=sha(PAGE),
          primary=sha(HERE/'primary_seal.json'),sizes=N,geometry='RAS+ centre mm, xyz extrinsic Euler degrees. 220 mm square. 3 mm contiguous. 55 axial or 51 sagittal. All cases assigned. Reader may abstain. No automatic labels.'))
    print('Verified and bundled',len(scouts),'matched scout triplets',PAGE.name,PAGE.stat().st_size)

if __name__=='__main__':
    main()
