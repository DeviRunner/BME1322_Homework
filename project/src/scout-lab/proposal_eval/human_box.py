"""Score the frozen LHSCPD plans against two independent readers' signed AFID boxes.

python human_box.py --a fov_A.csv --b fov_B.csv --out readers1
Resolve differing coordinates only in readers1/disagreements.csv. Rerun with
    --consensus readers1/disagreements.csv
No automatic labels are substituted for reader disagreements.
"""
from pathlib import Path
from itertools import product
import json,hashlib,argparse,csv
import numpy as np
from fov_stats import SRC,EDGES,read,write,brief,sha,METHODS,VIEWS
KEYS=['left','right','posterior','anterior','inferior','superior']
def projection(row,mat,box):
    L=np.array([[float(mat[f'L{i}{j}']) for j in range(4)] for i in range(3)])
    assert np.allclose(L[:,:3]@L[:,:3].T,np.eye(3),atol=2.e-5)
    assert set(box)>=set(KEYS)
    v=np.asarray([float(box[k]) for k in KEYS]).reshape(3,2)
    if not np.all(v[:,0]<v[:,1]) or not np.all(np.isfinite(v)):raise ValueError('Invalid signed limits')
    q=np.array(list(product(*v)))@L[:,:3].T+L[:,3]
    w=float(row['width'])*.5;h=float(row['height'])*.5
    a,b=q[:,:2].min(0);x,y=q[:,:2].max(0)
    margins=np.array([w+a,w-x,h-y,h+b])
    degree=np.rad2deg(np.arccos(np.clip(abs(L[2,2 if row['view']=='axial' else 0]),0.,1.)))
    d=abs(L[2,3]);assert abs(float(row['angle'])-degree)<1e-4 and abs(float(row['plane'])-d)<1e-4
    cut=min(margins)<0;wide=max(margins)>10;all4=not (cut or wide)
    ok=int(degree<=5 and d<=3 and int(row['view_correct']))
    joint=ok*int(all4);release=int(row['release'])
    return dict(zip(EDGES,margins))|dict(mae=np.mean(abs(margins-5)),cut=int(cut),wide=int(wide),
            all4=int(all4),geom=ok,joint=joint,success=joint*release,incorrect=(1-joint)*release)
def input_boxes(p,ids):
    rows=read(p)
    if len(rows)!=20 or {x['blind'] for x in rows}!=ids:raise ValueError('Expected 20 unique blind codes per reader.')
    boxes={r['blind']:{k:float(r[k]) for k in KEYS} for r in rows}
    for key,v in boxes.items():validate(key,v)
    return boxes
def validate(code,v):
    a=np.array([v[k] for k in KEYS]).reshape(3,2)
    if not np.all(np.isfinite(a)) or np.any(a[:,0]>=a[:,1]) or np.any(a[:,0]<[-120.5,-155.5,-118.5]) or np.any(a[:,1]>[120.5,125.5,114.5]):
        raise ValueError('Check bounds for '+code)
def compare(opts,ids):
    if opts.a.resolve()==opts.b.resolve():raise ValueError('Provide two separate reader files.')
    a=input_boxes(opts.a,ids);b=input_boxes(opts.b,ids)
    dif=[];issues=[];vstats=[]
    for code in sorted(ids):
        for k in KEYS:
            d=a[code][k]-b[code][k]
            obj=dict(blind=code,boundary=k,reader_A=a[code][k],reader_B=b[code][k],delta=d)
            dif.append(obj)
            if abs(d)>1.e-7:issues.append(dict(**obj,consensus='',reason=''))
    write(opts.out/'reader_differences.csv',dif)
    for k in KEYS:
        v=np.array([x['delta'] for x in dif if x['boundary']==k])
        vstats.append(dict(boundary=k,n=len(v),mean_diff=v.mean(),mean_absolute=abs(v).mean(),
                         median_absolute=np.median(abs(v)),maximum_absolute=max(abs(v))))
    write(opts.out/'agreement.csv',vstats)
    if issues:
        blank=opts.out/'disagreements.csv'
        if not opts.consensus:
            if not blank.exists():write(blank,issues)
            raise ValueError(f'Adjudicate {len(issues)} boundary differences in {blank}. Preserve both original sheets, then add --consensus.')
        items=read(opts.consensus)
        if len(items)!=len(issues) or {(r['blind'],r['boundary']) for r in items}!={(r['blind'],r['boundary']) for r in issues}:
            raise ValueError('Adjudicate all differing coordinates exactly once.')
        for item in items:
            sid=item['blind'];k=item['boundary']
            if float(item['reader_A'])!=a[sid][k] or float(item['reader_B'])!=b[sid][k] or not item['reason'].strip():
                raise ValueError('Do not change the original readers. Add a reason for each consensus.')
            a[sid][k]=float(item['consensus'])
    for code in ids:validate(code,a[code])
    write(opts.out/'final_boxes.csv',[dict(blind=k,**a[k]) for k in sorted(a)])
    return a
def join():
    assert sha(SRC/'fov.csv')==json.loads((SRC/'score_seal.json').read_text(encoding='utf8'))['file']
    mapping={x['id']:x['blind'] for x in read(SRC/'reader_key.csv')}
    matrices={(x['packet'],x['view'],x['method']):x for x in read(SRC/'afid_to_plan.csv')}
    rows=[x for x in read(SRC/'fov.csv') if x['role']=='lhstest' and x['pose']=='1']
    assert len(mapping)==len(set(mapping.values()))==20 and len(matrices)==len(rows)==240
    return mapping,matrices,rows
def main(opts):
    if opts.out.resolve()==SRC.resolve():raise ValueError('Use a new result folder.')
    opts.out.mkdir(exist_ok=True,parents=True)
    mapping,matrices,rows=join()
    boxes=compare(opts,set(mapping.values()))
    output=[]
    for r in rows:
        m=matrices[(r['packet'],r['view'],r['method'])]
        code=mapping[r['id']]
        a={k:v for k,v in r.items() if not k.startswith('box_')}
        a.update(projection(r,m,boxes[code]),reference='two_reader_AFID_box',blind=code)
        output.append(a)
    write(opts.out/'human_fov.csv',output)
    summaries=[]
    for v in VIEWS:
        for k in METHODS:
            g=[r for r in output if r['view']==v and r['method']==k]
            assert len(g)==20
            stats=brief(g,'')
            course=int(stats['success']>=16 and stats['incorrect']<=1) if k=='checked' else ''
            summaries.append(dict(view=v,method=k,course_goal=course,**stats))
            if k=='checked':print(v,stats['success'],'of 20 successes;',stats['incorrect'],'incorrect releases; course goal',course)
    write(opts.out/'human_summary.csv',summaries)
    rec={k:sha(v) for k,v in vars(opts).items() if k!='out' and v}
    rec.update(plans=sha(SRC/'afid_to_plan.csv'),results=sha(SRC/'fov.csv'),key=sha(SRC/'reader_key.csv'))
    (opts.out/'input_hashes.json').write_text(json.dumps(rec,indent=2),encoding='utf8')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ['a','b','out','consensus']:p.add_argument('--'+k,type=Path,required=k!='consensus')
    main(p.parse_args())
