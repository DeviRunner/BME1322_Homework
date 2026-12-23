"""Build a separate offline score viewer. This file must not be used during reading."""
import base64,json
import numpy as np
import nibabel as nib
from geometry import points
from . import ROOT,RES,HERE,LOCK,VIEWS,GROUPS,load,sha
from .manual import roster,reader_key,decision_matrix,CODE,PROTOCOL,DEPTH,PAGE
from .project import frame,read,write
from .support import prepared, projected
from .nfbs_regions import ROIS
from .analyze import subset,View,dispersion,pvalue
from position_eval.stats import comparison,bootstrap_samples,holm


def input_data():
    manifest=load(HERE/'reader_manifest.json')
    assert reader_key()==manifest['version'] and sha(PAGE)==manifest['sha256']
    cases=roster()
    lookup={c['person']:c for c in cases}
    pts=read('positions')
    records=read('placements')
    internal=read('nfbs_internal_points')
    support=prepared()
    keys={}
    for g in GROUPS:
        base=[subset(x,cohort=g) for x in (pts,records)]
        native=View(*base,'acquired')
        gui=View(*base,'gui')
        for i,p in enumerate(native.people):
            case=lookup[p]
            im=nib.load(ROOT/case['row']['source'])
            P,_,_,_=frame(im,g)
            xyz=points(P,np.column_stack([native.mm[i],native.z[i]]))
            d=keys[case['key']]=dict(group=CODE[g],view=VIEWS[g],
                xyz=xyz.round(7).tolist(),gui=gui.mm[i].round(7).tolist(),
                gui_inside=int(gui.inside[i].sum()),support=support[case['key']],
                complete=1-int(gui.cases[i]['clipped_xyz']),warning=int(gui.flags[i]))
            if g=='NFBS':
                region=subset(internal,person=p)
                assert [v['region'] for v in region]==list(ROIS)
                a,b=[np.array([[float(v[f'{m}_{ax}_mm']) for ax in 'xyz'] for v in region])
                      for m in ['acquired','gui']]
                d['roi']=points(P,a).round(7).tolist()
                d['gui_roi']=b[:,:2].round(7).tolist()
    return keys


def main():
    source=(HERE/'score.template.html').read_text(encoding='utf8')
    bundle=dict(schema=PROTOCOL,version=reader_key(),cases=input_data())
    assert source.count('__BUNDLE__')==1
    (RES/'manual_score.html').write_text(source.replace('__BUNDLE__',
         json.dumps(bundle,ensure_ascii=False,separators=(',',':'))),encoding='utf8',newline='\n')
    print('Prepared separate offline reader scoring for',len(bundle['cases']),'cases')


def complete(rec,M):
    s=rec['support']
    V=np.eye(4)
    V[:3,:]=s['affine']
    hull=np.frombuffer(base64.b64decode(s['vertices']),dtype='<u2').reshape(-1,3)
    bounds=projected(hull,np.linalg.solve(M,V),np.eye(3))
    return int(np.all(abs(bounds)<=[110.0001,110.0001,DEPTH[rec['view']]/2+.0001]))

def evaluate(path):
    """Optional statistical output, restricted to a genuine exported file per reader."""
    import re
    response=load(path)
    assert response['schema']==PROTOCOL and reader_key()==response['version']
    assert re.fullmatch('[a-zA-Z0-9_-]{1,16}',response['reader'])
    data=input_data()
    answers=response['answers']
    assert isinstance(answers,dict) and set(answers)<=set(data)
    result=[]
    for j,g in enumerate(GROUPS):
        human,gui=[],[]
        roi,rg=[],[]
        mask_h,mask_g,warn=0,0,0
        nskip,ntotal,miss_manual,miss_gui=0,0,0,0
        for k,rec in data.items():
            if rec['group']!=CODE[g]:
                continue
            ntotal+=1
            if k not in answers:
                continue
            a=answers[k]
            if a['state']=='skip':
                assert a['reason'] in ('insufficient','unreliable','uncertain','other')
                nskip+=1
                continue
            assert a['state']=='confirmed'
            assert isinstance(a['pose'],list) and len(a['pose'])==6
            assert all(type(v) in (int,float) and abs(v)<=(150 if t<3 else 45) for t,v in enumerate(a['pose']))
            M=decision_matrix(rec['view'],a['pose'])
            xyz=points(np.linalg.inv(M),np.asarray(rec['xyz']))
            in_frame=np.all(abs(xyz)<=[110.,110.,DEPTH[rec['view']]/2],axis=1)
            miss_manual+=int(not np.all(in_frame))
            miss_gui+=int(rec['gui_inside']!=len(in_frame))
            mask_h+=complete(rec,M)
            mask_g+=rec['complete']
            warn+=rec['warning']
            if g=='NFBS':
                roi.append(points(np.linalg.inv(M),np.asarray(rec['roi']))[:,:2])
                rg.append(rec['gui_roi'])
            human.append(xyz[:,:2])
            gui.append(rec['gui'])
        n=len(human)
        x=dict(reader=response['reader'],cohort=g,assigned=ntotal,confirmed=n,skipped=nskip,
               pending=ntotal-n-nskip,manual_incomplete_people=miss_manual,gui_incomplete_people=miss_gui,
               reader_mask_complete=mask_h,gui_mask_complete=mask_g,gui_warnings=warn,
               reader_D_mm='',gui_D_mm='',change_mm='',low_mm='',high_mm='',p_raw='',p_holm='',
               reader_8roi_mm='',gui_8roi_mm='',change_8roi_mm='')
        if n>=2:
            a,b=np.asarray(gui),np.asarray(human)
            x.update(reader_D_mm=dispersion(b),gui_D_mm=dispersion(a),change_mm=dispersion(a)-dispersion(b))
            if g=='NFBS':
                u,v=dispersion(np.array(roi)),dispersion(np.array(rg))
                x.update(reader_8roi_mm=u,gui_8roi_mm=v,change_8roi_mm=v-u)
            if n>=10 and n+nskip==ntotal:
                comp=comparison(a,b,bootstrap_samples(n,18200+j),False)
                x.update(low_mm=comp['low_pp'],high_mm=comp['high_pp'],p_raw=pvalue(a,b,19200+j)[0])
        result.append(x)
    adjusted=holm([r['p_raw'] if r['p_raw']!='' else 1. for r in result])
    for r,p in zip(result,adjusted):
        if r['p_raw']!='':
            r['p_holm']=p
    return result


if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--responses',help='Reader JSON. With no file, generate the offline scoring page.')
    args=ap.parse_args()
    if args.responses:
        results=evaluate(args.responses)
        print(json.dumps(results,ensure_ascii=False,indent=2))
        write('reader_'+results[0]['reader']+'_'+sha(args.responses)[:10],results)
    else:
        main()
