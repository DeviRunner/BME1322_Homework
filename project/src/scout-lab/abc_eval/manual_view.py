"""Human-defined midsagittal sections for the audit, reconstructed only after scoring.
The source is the native T1, never used as an A/B input. The overlays follow raw AFIDs, not the planned slice center.
"""
from .manual_run import DST,ROSTER,LOCK,GUARD
from .manual_pack import check
from . import HERE,MAN,WORK,ROOT,load,save,sha,verify_files
from .render import csvrows,fields,gray,image_uri
from geometry import points,unit
import numpy as np,nibabel as nib
from scipy.ndimage import map_coordinates
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
CACHE=WORK/'display'/'manual'
W,H=360,270
PX=.34
LANDMARKS=[0,1,18,19]
MET='failed pass angle_deg normal_offset_mm movement_deg ref_flag ac_tre pc_tre acpc_mid_mm ac_deg tre32_mean anchor_plane_mae_mm genu_splenium_deg genu_splenium_mid_mm c_pass c_angle_deg c_normal_offset_mm'.split()

def version():return sha(__file__)+sha(MAN/'manual_results.json')+sha(HERE/'render.py')
def render(job):
    r,details,atlas,table,matrices,stamp=job
    s=r['id'];dest=CACHE/(s+'.json')
    if dest.exists() and load(dest)['stamp']==stamp:return
    p=ROOT/r['source']
    assert sha(p)==r['sha']
    ob=nib.load(p)
    v=np.asanyarray(ob.dataobj,dtype=np.float32)
    manual=np.array(details['afids_ras'])
    R=np.array(details['native_frame'])[:3,:3]
    # Anatomical sagittal view, anterior on image left, superior at the top.
    u=-unit(manual[0]-manual[1]);w=R[:,0];d=unit(np.cross(w,u))
    np.testing.assert_allclose(np.stack([u,d,w])@np.stack([u,d,w]).T,np.eye(3),atol=1e-6)
    origin=manual[:2].mean(0)-d*10.
    yy,xx=np.indices((H,W))
    loc=origin+(xx[:,:,None]-(W-1)*.5)*PX*u+(yy[:,:,None]-(H-1)*.5)*PX*d
    idx=points(np.linalg.inv(ob.affine),np.vstack([(loc+offset*w).reshape((-1,3)) for offset in (-.5,0.,.5)]))
    sl=map_coordinates(v,idx.T,order=1,mode='constant',prefilter=False).reshape((3,H,W)).mean(0)
    lo,hi=np.percentile(sl,[.7,99.8])
    assert hi>lo
    img=image_uri(gray(sl,(lo,hi)),quality=94)
    def project(q):
        dist=q[LANDMARKS]-origin
        x=dist@u/PX+W/2
        y=dist@d/PX+H/2
        return np.stack([x,y,dist@w],axis=-1).round(4)
    ref=project(manual)
    assert np.all(ref[:,:2]>0) and np.all(ref[:,:2]<[W,H])
    trials=[]
    for t in range(1,4):
        T=np.array(details['motion'][str(t)]['scanner_from_native'])
        obs=dict(methods={},**fields(table[t,'A'],'tx_mm ty_mm tz_mm move_deg'.split()))
        for m in 'ABC':
            rec=fields(table[t,m],MET)
            if not rec['failed']:
                matrix=matrices[t,m]
                p0=points(np.linalg.inv(T)@matrix,atlas)
                coords=project(p0)
                refdiff=(ref-coords)*np.array([PX,PX,1.])
                dist=np.linalg.norm(refdiff,axis=1)
                np.testing.assert_allclose(dist[:2],[rec['ac_tre'],rec['pc_tre']],atol=.00025)
                rec.update(pts=coords,dist=dist.round(4))
            obs['methods'][m]=rec
        trials.append(obs)
    save(dest,dict(stamp=stamp,row=dict(id=s,cohort=r['cohort'],img=img,pts=ref,trials=trials)))
def prepare():
    check()
    records=load(DST/'reference.json')
    atlas=np.array(records['atlas_afids'])
    table=defaultdict(dict);matrices=defaultdict(dict)
    for r in csvrows(DST/'trials.csv'):table[r['id']][int(r['trial']),r['method']]=r
    for r in csvrows(DST/'estimates.csv'):
        matrices[r['id']][int(r['trial']),r['method']]=np.array([[float(r[f'm{a}{b}']) for b in range(4)] for a in range(4)])
    stamp=version()
    jobs=[(r,records['cases'][r['id']],atlas,table[r['id']],matrices[r['id']],stamp) for r in load(ROSTER)]
    with ProcessPoolExecutor(2) as pool:
        for i,_ in enumerate(pool.map(render,jobs),1):
            if i%10==0:print('Retrospective images',i,flush=True)
def build():
    check()
    rows={}
    stamp=version()
    for r in load(ROSTER):
        raw=load(CACHE/(r['id']+'.json'))
        assert raw['stamp']==stamp
        rows[r['id']]=raw['row']
    return dict(cases=rows,groups=load(DST/'summary.json'),width=W,height=H,mm=PX,protocol=sha(LOCK),guard=sha(GUARD))
if __name__=='__main__':prepare()
