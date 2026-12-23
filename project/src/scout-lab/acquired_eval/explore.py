"""Offline paired explorer built from the score tables and anonymous projected hulls."""
import base64,json
from itertools import product
import numpy as np
import nibabel as nib
from scipy.spatial import ConvexHull
from . import ROOT,HERE,RES,GROUPS,N,VIEWS
from .manual import roster
from .support import prepared
from .project import frame,planned,read
from .analyze import subset

REGIONS=['左尾状核','右尾状核','左壳核','右壳核','左丘脑','右丘脑','左海马','右海马']
AFIDS={1:'前连合 AC',2:'后连合 PC',4:'脑桥延髓交界 PMJ',10:'小脑蚓丘',11:'乳头体间沟',
       12:'右乳头体',13:'左乳头体',14:'松果体',15:'右侧脑室 · AC 层',16:'左侧脑室 · AC 层',
       17:'右侧脑室 · PC 层',18:'左侧脑室 · PC 层',19:'胼胝体膝部',20:'胼胝体压部',
       29:'右枕角腹侧',30:'左枕角腹侧'}

def contour(U,hull,limits):
    a=hull@U[:2,:3].T+U[:2,3]
    edge=np.array(list(product([-.5,.5],repeat=3)))@U[:2,:3].T
    corners=(a[ConvexHull(a).vertices,None,:]+edge[None,:,:]).reshape(-1,2)
    poly=corners[ConvexHull(corners).vertices]
    np.testing.assert_allclose(np.r_[poly.min(0),poly.max(0)],limits,atol=.0001)
    return np.round(poly,3).tolist()

def main():
    lookup=prepared()
    cases=roster()
    placements=read('placements')
    pos={(r['person'],r['method'],int(r['point'])):r for r in read('positions') if r['pose']=='0'}
    borders={(r['person'],r['method']):r for r in read('margins')}
    rois=read('nfbs_internal_points')
    out={}
    for g in GROUPS:
        keys=sorted([c for c in cases if c['row']['cohort']==g],key=lambda c:c['person'])
        names=['全脑质心',*REGIONS] if g=='NFBS' else [AFIDS.get(i,r['name']) for i,r in enumerate(subset(read('by_point'),cohort=g),1)]
        assert len(names)==(9 if g=='NFBS' else 32)
        group=out[g]=dict(names=names,view=VIEWS[g],people=[])
        for c in keys:
            entry=lookup[c['key']]
            hull=np.frombuffer(base64.b64decode(entry['vertices']),dtype='<u2').reshape(-1,3)
            pid=c['person']
            r=c['row']
            raw=nib.load(ROOT/r['source'])
            P,w,_,_=frame(raw,g)
            Q,h,rec=planned(r,0)
            info,=subset(placements,person=pid,method='gui',pose=0)
            person=dict(id=pid[-3:],flag=bool(rec['review']),cut=int(info['clipped_xyz']),
                        loss=round(float(info['lost_centres_xyz_pct']),3),sides=[])
            for m,F,d in [('acquired',P,w),('gui',Q,h)]:
                b=borders[(pid,m)]
                lim=[float(b[k+'_mm']) for k in ('xneg','yneg','xpos','ypos')]
                limits=np.array([lim[0]-d[0]/2,lim[1]-d[1]/2,d[0]/2-lim[2],d[1]/2-lim[3]])
                poly=contour(np.linalg.solve(F,raw.affine),hull,limits)
                pts=[[float(pos[pid,m,i][k+'_mm']) for k in 'xyz'] for i in range(1,2 if g=='NFBS' else 33)]
                if g=='NFBS':
                    pts.extend([[float(a[m+'_'+k+'_mm']) for k in 'xyz']for a in subset(rois,person=pid)])
                assert len(pts)==len(names)
                person['sides'].append(dict(whd=d.round(6).tolist(),poly=poly,pts=np.round(pts,6).tolist()))
            group['people'].append(person)
        assert len(group['people'])==N[g]
    template=(HERE/'explore.template.html').read_text(encoding='utf8')
    assert template.count('__POINTS__')==1
    doc=template.replace('__POINTS__',json.dumps(out,separators=(',',':'),ensure_ascii=False,allow_nan=False))
    (RES/'explore.html').write_text(doc,encoding='utf8',newline='\n')
    print('Built offline viewer with 185 subjects, 73 target choices and 370 projected mask hulls.')

if __name__=='__main__':
    main()
