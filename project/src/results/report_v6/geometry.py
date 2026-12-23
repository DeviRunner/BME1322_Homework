"""Extract just the published TU case and NFBS contours used in the revised figures."""
import json,re,hashlib,shutil
from pathlib import Path
import numpy as np
D=Path(__file__).resolve().parent
P=D.parents[1]; L=P/'scout-lab'; W=L/'paper_eval/work'; A=P/'results/paper_agent'
F=D/'evidence';F.mkdir(exist_ok=True)
def get(f):return json.loads(f.read_text(encoding='utf-8-sig'))
def write(name,d):(F/name).write_text(json.dumps(d,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
def main():
    # The retained 125 paired outlines are unchanged. They no longer depend
    # on a historic mixed-cohort browser bundle.
    assert hashlib.sha256((F/'contours.json').read_bytes()).hexdigest()=='bad9845ce4e98bef70d41afd7c3a78ad32ee34400282bc50811208762f226c91'
    assert len(get(F/'contours.json'))==125
    run='TU-EN-TU3-p1';q='TU_axial'
    scan=W/'scans'/run;scout=W/'scouts/TU3-p1'
    h=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    lock=get(A/'scans_sealed.json')
    assert h(scan/'done.json')==lock['results'][run] and h(scout/'simulator.json')==lock['simulators']['TU3-p1']
    assert h(scan/'recommended.png')==get(scan/'done.json')['files']['recommended.png']
    ref=L/'targeting/data/figures/tullo3.jpg'
    assert h(ref)==get(A/'protocol.json')['fixed'][ref.relative_to(P).as_posix()]
    for path,new in [(ref,'tullo3.jpg'),(scan/'recommended.png','preview.png'),(scout/'scout2.png','coronal.png')]:
        shutil.copyfile(path,F/new)
    w=next(w for w in get(A/'panels.json') if w['key']==q)
    M=np.array(get(scout/'simulator.json')['motion'])
    plan=get(scan/'plan.json')
    frame=np.array([plan['screenRight'],plan['screenUp'],plan['sliceDirection']])
    center=np.array(plan['slices'][plan['preview']-1]['centerRAS'])
    nx,ny=plan['fov'];assert (nx,ny,plan['preview'])==(96.,88.,17)
    coords=[]
    for x,y in [(-1,1),(1,1),(1,-1),(-1,-1)]:
        corner=center+x*nx/2*frame[0]+y*ny/2*frame[1]
        original=np.linalg.solve(M,np.r_[corner,1.])[:3]
        delta=original-w['origin_native']
        px=np.linalg.lstsq(np.array([w['u_pixel'],w['v_pixel']]).T,delta,rcond=None)[0]
        coords.append((px+.5).tolist())
    true_c=(M@np.r_[w['center_native'],1])[:3]
    delta=frame@(true_c-center)
    angle=np.degrees(np.arccos(abs(frame[2]@(M[:3,:3]@w['normal_native']))))
    score=next(z for z in get(A/'scores.json')if z['run']==run and z['window']==q)
    assert score['strict'] and score['review']
    np.testing.assert_allclose([angle,abs(delta[2])],[score['angle_deg'],score['offset_mm']],atol=1e-7)
    lines=get(A/'intersections.json')[run+'/'+q][1]
    with np.load(scout/'input.npz',allow_pickle=False)as data:
        affine=data['pixel_to_scanner'][1]
        for (x,y,x2,y2),c,n in zip(lines,[true_c,center],[M[:3,:3]@w['normal_native'],frame[2]]):
            for a,b in [(x,y),(x2,y2)]:
                assert abs(((affine@np.array([a-.5,b-.5,0,1]))[:3]-c)@n)<1.e-4
    write('tullo.json',dict(run=run,bbox=w['bbox'],du=float(np.linalg.norm(w['u_pixel'])),dv=float(np.linalg.norm(w['v_pixel'])),corners=coords,lines=lines,
                     offset_mm=abs(float(delta[2])),angle_deg=float(angle),size=plan['fov'],preview=plan['preview'],
                     source='Tullo et al., Scientific Data 5 (2018) 180107, Fig. 3. https://doi.org/10.1038/sdata.2018.107',
                     license='https://creativecommons.org/licenses/by/4.0/',adaptation='Top axial panel shown with projected field of view and scale annotation.'))
    print('First pose, coronal scout',angle,abs(delta[2]),'125 outlines per condition')
if __name__=='__main__':main()
