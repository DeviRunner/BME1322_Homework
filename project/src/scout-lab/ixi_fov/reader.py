"""Build matched anonymised scout triplets for the blinded planning exercise.
No real or synthetic reader answers are included in the deliverable.
"""
import base64,hashlib,json,sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import numpy as np
import nibabel as nib
from proposal_eval.box_geometry import vertices
from scan_agent.scanner import gray,picture
from simulate import Scanner
from geometry import points
from . import HERE,LOCAL,ROOT,LOCK,sha,load,save
from .select import source

def render(entry):
    key,path,expected,seed,digest,group=entry
    assert sha(path)==expected
    x=Scanner.from_file(str(path),np.eye(4)).scout(noise_seed=seed)
    assert hashlib.sha256(x['images'].tobytes()+x['pixel_to_scanner'].tobytes()).hexdigest()==digest
    return dict(key=key,group=group,ims=[picture(gray(v,1.1,.032))for v in x['images']])

def prepare():
    ref=load(HERE/'retained/reader_refs.json')
    assert len(ref)==145
    sources=load(HERE/'retained/scout_sources.json')
    rows=[(e['key'],ROOT/e['path'],e['image'],e['seed'],e['packet'],e['group'])for e in sources]
    assert {r[0]for r in rows}==set(ref)
    for row in load(LOCK)['subjects']:
        k=row['id']
        rec=load(LOCAL/'predictions'/(k+'.json'))
        token=hashlib.sha256(('reader-v4|'+rec['input_hash']).encode()).hexdigest()[:16]
        rows.append((token,source(row),rec['image'],rec['noise_seed'],rec['input_hash'],'I'))
        m=nib.load(LOCAL/'masks'/(k+'.nii.gz'))
        hull=vertices(np.asarray(m.dataobj)>0)
        support=dict(affine=m.affine[:3].tolist(),vertices=base64.b64encode(hull.astype('<u2').tobytes()).decode('ascii'))
        loc=np.array([o['xyz'] for o in load(LOCAL/'regions'/(k+'.json'))['points']])
        pts=points(np.linalg.inv(np.array(rec['scanner_from_plan'])),loc)
        assert pts.shape==(8,3) and np.all(abs(pts)<=[110,110,76.5])
        ref[token]=dict(group='I',view='sagittal',xyz=loc.round(7).tolist(),gui=pts[:,:2].round(7).tolist(),
                        gui_inside=len(pts),support=support,complete=1,warning=int(rec['review']))
    with ProcessPoolExecutor(3)as pool:scouts=list(pool.map(render,sorted(rows)))
    assert len(ref)==len(scouts)==185 and {r['key']for r in scouts}==set(ref)
    assert all(len(r['ims'])==3 and set(r)=={'ims','key','group'} and ref[r['key']]['group']==r['group'] for r in scouts)
    assert all(v['view']=='sagittal'for v in ref.values())
    assert Counter(r['group']for r in scouts)=={'N':125,'I':40,'S':20}
    return scouts,ref

def run(p):
    scouts,ref=prepare()
    inputs=[HERE/'reader.py',HERE/'reader.template.html',HERE/'score.template.html',HERE/'predictions.json',
            HERE/'scores.json',HERE/'retained/scout_sources.json',HERE/'retained/reader_refs.json']
    version=hashlib.sha256('|'.join(sha(f) for f in inputs).encode()).hexdigest()
    encode=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    reader=(HERE/'reader.template.html').read_text(encoding='utf8').replace('__CASES__',encode(scouts)).replace('__PROTOCOL__',version)
    scoring=(HERE/'score.template.html').read_text(encoding='utf8').replace('__BUNDLE__',encode(dict(schema='brain-fov-reader-1',version=version,cases=ref)))
    assert not any(x in reader for x in ('ref.cases','gui_inside','scanner_from_atlas','sub-C0','IXI065','__CASES__','__PROTOCOL__'))
    reader_file=p/'Atlas-MRI-manual-FOV.html'
    scoring_file=p/'results/acquired_fov/manual_score.html'
    scoring_file.parent.mkdir(exist_ok=True,parents=True)
    reader_file.write_text(reader,encoding='utf8',newline='\n')
    scoring_file.write_text(scoring,encoding='utf8',newline='\n')
    save(HERE/'reader_manifest.json',dict(version=version,reader=sha(reader_file),scorer=sha(scoring_file),counts=dict(NFBS=125,IXI=40,SNSX=20)))
    print('185 blinded packets, 555 scout images, distinct reader and scoring pages.')

if __name__=='__main__':run(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent)
