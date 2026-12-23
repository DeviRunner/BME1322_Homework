"""Produce all FOV candidates before any external test support is measured."""
from pathlib import Path
import numpy as np
from abc_eval import sign,verify_files
from geometry import Stack,homogeneous,require_rigid
from .acquire import DATA,OUT,load,save,roster,path,sha
from .box_geometry import ATLAS,AT_FRAME,view_matrix
from .calibrate import read_features,estimate

VIEWS=('axial','sagittal')
ROLES=('nfbs','lhstest','snsx')
METHODS=('gui','standard','fixed','adaptive','fixed_after','checked')
def lock():
    src=Path(__file__).parent
    files=[src/f for f in ['prescribe.py','box_geometry.py','calibrate.py','fit_scout.py',
          'language.cjs','acquire.py','segment.py','shape_template.py','learn_input.py']]
    files += [DATA/p for p in ['calibration.json','atlas.json','shape.json','scout_support.json','split.json','acquisition.json']]
    files += [OUT/p for p in ['fit_seal.json','B_seal.json','support_seal.json']]
    save(DATA/'fov_lock.json',dict(
        simulation_only=True,methods=METHODS,views=VIEWS,cohorts=ROLES,
        primary='NFBS, all 125, first of three independent simulated poses. Both views separately. Project empirical mask support incl. half voxels, without using C.',
        benchmark='Matched-centre fixed vs adaptive; same first B pose & plane. Checked vs fixed includes one possible size/centre retry. Fixed_after matches the checked centre.',
        criteria='Subject-wise mean of |left / right / top / bottom margin minus 5 mm|. Both median and IQR lower and no additional cases with a negative side.',
        tests='Two-sided paired t on individual MAE, Holm across 2 views x {adaptive,checked} vs fixed. 10000 participant paired bootstrap replicates for median and IQR differences. Exact discordant-pair McNemar for clipping and four-edge pass, separate Holm families.',
        reporting='Report all candidates incl. referrals. Any side <0 clipped, any side >10 too wide. All 4 in [0,10] pass. All poses retained, reduce pose 1 vs 2 and 1 vs 3 within person first for repeats.',
        secondary='LHSCPD 20/20 and SNSX 20 retrospective. Project 8 corners of AFID-oriented automatic support box. NFBS C-oriented box exploratory only. Two standard GUI commands. <=5 degrees, <=3 mm, all 4 margins in [0,10], correct view and released. 16/20 and <=1 incorrect release are course goals for LHSCPD, conditional on required human labels.',
        actions='fixed/adaptive/standard single unguarded proposals, fixed_after same QC as checked. GUI B flags recorded as caution. checked preserves B flags, retries shape once when flagged, never re-acquires.',
        files=sign(files)),True)

def make(b,x,cal,domain):
    """Inference uses only precomputed scout estimates, the template and frozen calibration."""
    M=require_rigid(b['M']);F=M@AT_FRAME
    typical=np.asarray(domain['fixed'])
    c0=np.asarray(domain['centre'])
    def calibrated(fit):
        z=estimate(fit,cal['model'])
        return z[:3]+(c0-cal['centre']),z[3:]*(typical/cal['fixed'])
    c1,sz1=calibrated(x['first'])
    use_retry=bool(x.get('chosen',0))
    c2,sz2=calibrated(x['retry'] if use_retry else x['first'])
    out={}
    for view in VIEWS:
        assert ATLAS[view]['decision']==view and ATLAS[view]['plan']['scope']=='whole'
        g=Stack.from_plan(ATLAS[view]['plan']).transform(M)
        R=view_matrix(view)
        U=F[:3,:3]@R
        def row(P,wh,flags=(),retry=False,chosen=False,fail=False):
            assert np.allclose(P[:3,:3].T@P[:3,:3],np.eye(3),atol=2e-5)
            assert np.all(wh>0) and np.all(wh<400)
            return dict(P=P,wh=wh,flags=flags,review=bool(flags) or fail,
                        retry=retry,used_retry=chosen,failure=fail)
        def plan(c,size,qc=False,fitted=True):
            ctr=F[:3,3]+U[:,:2]@(R[:,:2].T@c)
            wh=abs(R[:,:2]).T@size+10.
            assert abs((ctr-F[:3,3])@U[:,2])<1e-5
            return row(homogeneous(U,ctr),wh,x['review'] if qc else (),
                qc and x['retry'] is not None,qc and use_retry,fitted and x['first'] is None)
        out[view]=dict(gui=row(homogeneous(np.column_stack((g.u,g.v,g.n)),g.center),g.fov,b['flags']),
            standard=plan(c0,typical,False,False),fixed=plan(c1,typical),adaptive=plan(c1,sz1),
            fixed_after=plan(c2,typical,True),checked=plan(c2,sz2,True))
    return out

def main():
    lock()
    verify_files(load(DATA/'acquisition.json')['files'])
    cal=load(DATA/'calibration.json');bs=load(OUT/'B_seal.json')['records']
    assert sha(Path(__file__).with_name('calibrate.py'))==cal['source']
    assert sha(OUT/'fit_seal.json')==cal['fit']
    entries={}
    for r in roster():
        if r['role'] not in ROLES:continue
        assert r['id'] not in cal['secondary']['ids']
        domain=cal['secondary'] if r['role']=='lhstest' else cal
        for t in r['trials']:
            k=t['packet'];assert sha(path(k))==bs[k]
            x,b=read_features(k)
            predictions=make(b,x,cal,domain)
            entries[k]=dict(plans=predictions,route=b['route'],bflags=b['flags'],contours=x['count'],border=x['trim'])
    assert len(entries)==495
    save(OUT/'plans.json',entries,True)
    save(OUT/'plans_seal.json',dict(protocol=sha(DATA/'fov_lock.json'),plans=sha(OUT/'plans.json'),
        n_packets=len(entries),n_candidates=len(entries)*len(VIEWS)*len(METHODS)),True)
    print('Sealed',load(OUT/'plans_seal.json'))
if __name__=='__main__':main()
