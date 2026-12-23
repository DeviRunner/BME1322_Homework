"""Prepare offline reader workstations from the local LHSCPD T1s and published AFIDs only.
No automatic outer contours, proposed FOVs, reference answers or quality flags are loaded.
The generated volume files stay in the ignored local/ tree and outside the results bundle.
"""
import gzip,base64,json,hashlib,sys,random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import nibabel as nib
from scipy.ndimage import affine_transform
from .acquire import LOC,OUT,DATA,ROOT,MAN,roster,load,save,sha,hashkey,grid
from .box_geometry import afid_frame,landmarks,points
from .fov_stats import read,write

HERE=Path(__file__).resolve().parent
DIR=LOC/'readers'
SIZE=[241,281,233];ORIGIN=[120,155,118]
KEYS=['left','right','posterior','anterior','inferior','superior']
def single(item):
    r,info,blind=item
    raw=ROOT/r['source'];ref=ROOT/info['reference']
    assert sha(raw)==r['sha'] and sha(ref)==info['label_sha']
    im=nib.load(raw);A=grid(im)
    landmarks_mm=points(A@np.linalg.inv(im.affine),landmarks(ref))
    frame=afid_frame(landmarks_mm)
    vox=np.eye(4);vox[:3,3]=-np.array(ORIGIN)
    H=np.linalg.solve(A,frame@vox)
    v=np.asanyarray(im.dataobj,dtype='f4')
    x=affine_transform(v,H[:3,:3],H[:3,3],output_shape=tuple(SIZE),order=1,prefilter=False,mode='constant',cval=0)
    cap=np.percentile(v,99.975)
    scaled=np.uint8(np.clip(np.rint(237*x/cap),0,255))
    rawbytes=scaled.tobytes(order='F')
    data=base64.b64encode(gzip.compress(rawbytes,compresslevel=2,mtime=0)).decode()
    path=DIR/'volumes'/(blind+'.js')
    path.write_text('showVolume("'+blind+'","'+data+'");\n',encoding='ascii')
    return dict(id=r['id'],blind=blind,sha=sha(path),intensity_scale=float(cap),frame=frame,raw_sha=r['sha'],afid_sha=info['label_sha'])
def main(n=2,views=True):
    (DIR/'volumes').mkdir(exist_ok=True,parents=True)
    blind=OUT/'blind';blind.mkdir(exist_ok=True)
    info={d['id']:d for d in load(MAN/'manual_subjects.json')}
    tasks=[(r,info[r['id']],'M'+hashkey('blinded|'+r['id'])[:6].upper()) for r in roster() if r['role']=='lhstest']
    assert len(set(t[2] for t in tasks))==len(tasks)==20
    write(OUT/'reader_key.csv',[dict(blind=b,id=r['id']) for r,_,b in tasks])
    if not views:
        with ProcessPoolExecutor(n) as pool:
            images=[]
            for v in pool.map(single,tasks):
                images.append(v)
                if len(images)%5==0:print('local images',len(images),flush=True)
        save(LOC/'reader_manifest.json',dict(size=SIZE,ac_index=ORIGIN,rows=images))
    src=(HERE/'reader.html').read_text(encoding='utf8') if (HERE/'reader.html').exists() else None
    for letter,seed in [('A',1389),('B',5146)]:
        order=sorted(t[2] for t in tasks);random.Random(seed).shuffle(order)
        sheet=blind/('fov_'+letter+'.csv')
        if not sheet.exists():write(sheet,[dict(blind=k,**dict.fromkeys(KEYS,''),comment='') for k in order])
        semantic=read(blind/('semantic_'+letter+'.csv'))
        if src:
            cfg=dict(letter=letter,order=order,origin=ORIGIN,size=SIZE,bounds=KEYS,
                sem=[dict(id=r['id'],request=r['request']) for r in semantic])
            page=src.replace('__CONFIG__',json.dumps(cfg,ensure_ascii=False).replace('<',r'\u003c'))
            (DIR/('reader_'+letter+'.html')).write_text(page,encoding='utf8')
            (blind/('language_'+letter+'.html')).write_text(page.replace('const languageOnly=false','const languageOnly=true'),encoding='utf8')
    print('blind input forms',DIR)
if __name__=='__main__':main(2,'--pages' in sys.argv)
