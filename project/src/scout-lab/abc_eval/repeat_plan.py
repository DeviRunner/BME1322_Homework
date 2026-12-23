"""Repeatability of the planning strategies given three different head placements, using only archives.
Run in abc_eval: python repeat_plan.py release/02-planning-test.zip --out new_directory
Place rescore.py beside this file. Requires NumPy. No additional images, training, or model parameters.
"""
import csv,io,json,itertools,argparse,zipfile,hashlib
from pathlib import Path
if __package__:from .rescore import jread,arr,parse,pts,vec,normal,averages
else:from rescore import jread,arr,parse,pts,vec,normal,averages
import numpy as np

NAMES=['corner_rms_mm','center_mm','angle_deg','selected_mm','symmetric_offset_mm','same_index_pct']
def sample(plan,inverse):
    a,b,n,c,v,h=parse(plan,inverse)
    box=np.stack([c+i*h[0]*a+j*h[1]*b+k*h[2]*n for i,j,k in itertools.product([-1,1],repeat=3)])
    ix=plan['preview']
    p=plan['slices'][ix-1]
    assert p['number']==ix
    np.testing.assert_allclose(v,pts(inverse,arr(p['centerRAS'])),atol=1.e-4)
    # Confirm FOV corners independently from the center-of-first-voxel affine and integer matrix.
    shape=arr(plan['matrixColumnsRowsSlices'])
    grid=arr(plan['voxelColumnRowLayerToScannerRAS'])
    vox=arr(list(itertools.product(*[[-.5,f-.5] for f in shape])))
    alt=pts(inverse@grid,vox)
    distance=np.linalg.norm(alt[None,:,:]-box[:,None,:],axis=2)
    assert distance.min(axis=1).max()<1.e-4
    return box,c,n,v,ix
def error(a,b):
    x,c,n,v,ix=a;y,d,k,w,jx=b
    return dict(corner_rms_mm=float(np.sqrt(np.square(x-y).sum(axis=1).mean())),center_mm=float(vec(c-d)),angle_deg=normal(n,k),
        selected_mm=float(vec(v-w)),symmetric_offset_mm=float(.5*(abs((v-w)@n)+abs((v-w)@k))),
        index1=ix,index2=jx,same_index_pct=100.*int(ix==jx))
def measure(z):
    meta=jread(z,'reference/roster.json')['rows'];motion=jread(z,'reference/motion.json')
    results=[]
    for r in meta:
        scan=r['scan']
        inverse={t:np.linalg.inv(arr(motion[scan][str(t)]['scanner_from_native'])) for t in (1,2,3)}
        data={t:jread(z,'results/plans/'+scan+'/'+str(t)+'.json')['plans'] for t in (1,2,3)}
        for task in r['tasks']:
            st={(t,m):sample(data[t][task]['plans'][m],inverse[t]) for t,m in itertools.product((1,2,3),'ABC')}
            for i,j in [(1,2),(2,3),(1,3)]:
                accept=sum(int(data[t][task]['search']['applied']) for t in (i,j))
                mode=['neither','one','both'][accept]
                for m in 'ABC':
                    val=error(st[i,m],st[j,m])
                    results.append(dict(id=r['id'],study=r['study'],scan=scan,field_T=r['field_T'],task=task,pose_pair=str(i)+'-'+str(j),
                        search_pair=mode,method=m,**val))
                assert abs(results[-3]['corner_rms_mm']-results[-2]['corner_rms_mm'])<1.e-5
                if mode=='neither':
                    for f in NAMES:assert abs(results[-1][f]-results[-3][f])<1e-5
    return results
def stats(records):
    groups={study:[r for r in records if r['study']==study] for study in ['UNC','THA','ED','HE']}
    for mode in ['neither','one','both']:
        groups['UNC/'+mode]=[r for r in groups['UNC'] if r['search_pair']==mode]
    for task in sorted({r['task'] for r in records}):
        groups['target/'+task]=[r for r in records if r['task']==task]
    return {k:dict(people=len({r['id'] for r in rr}),pairs=len(rr)//3,methods=averages(rr,NAMES)) for k,rr in groups.items() if rr}
def main():
    a=argparse.ArgumentParser()
    a.add_argument('archive',type=Path);a.add_argument('--out',type=Path,required=True)
    args=a.parse_args()
    if args.out.exists() and any(args.out.iterdir()):raise FileExistsError('Choose an empty output directory')
    with zipfile.ZipFile(args.archive) as z:rows=measure(z)
    result=stats(rows)
    assert len(rows)==1476 and result['UNC']['pairs']==300
    args.out.mkdir(parents=True,exist_ok=True)
    for k in ['UNC','UNC/neither','UNC/one','UNC/both','THA','ED','HE']:
        if k not in result:continue
        t=result[k]
        print(k,t['people'],t['pairs'],'corner/plane',*[(round(t['methods'][m]['corner_rms_mm']['mean'],2),round(t['methods'][m]['symmetric_offset_mm']['mean'],2)) for m in 'ABC'])
    out=args.out/'pairs.csv'
    with out.open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.DictWriter(f,list(rows[0]));wr.writeheader();wr.writerows(rows)
    def digest(p):
        with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    summary=args.out/'summary.json'
    summary.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    info=dict(archive_sha256=digest(args.archive),source=digest(__file__),geometry=digest(Path(__file__).with_name('rescore.py')),
       pairs=digest(out),summary=digest(summary),
       description='After undoing all known movements, compare each pair among 3 nonidentity poses within the same scan and prompt. All methods share registration B. Independent verification of corners by voxel geometry. Average within participant, then across participants. No claim of anatomical accuracy. Exploratory after seeing primary results.')
    (args.out/'audit.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
