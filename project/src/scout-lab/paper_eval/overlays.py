"""Place the two scanner-space planes on the same measured scout.
Lines are the infinite planes, clipped only to the scout canvas."""
import numpy as np
from . import *
def segment(A,n,c):
    val=np.asarray(n)@A[:3]
    u,v=val[:2]
    h=(val[3]-n@c)-.5*(u+v) # Pixel centers plotted at (i+0.5,j+0.5).
    if np.hypot(u,v)<1e-6:return None
    pts=[]
    for s in (0.,161.):
        if abs(u)>1.e-6:pts.append([(-h-v*s)/u,s])
        if abs(v)>1.e-6:pts.append([s,(-h-u*s)/v])
    ends=[np.array(x) for x in pts if min(x)>=-1.e-6 and max(x)<=161.000001]
    if len(ends)<2:return None
    a,b=max(((i,j)for i in ends for j in ends),key=lambda pair:np.linalg.norm(pair[0]-pair[1]))
    if np.linalg.norm(a-b)<1.e-3:return None
    for pt in [a,b]:
        pos=(A@np.r_[pt-.5,0,1])[:3]
        assert abs((pos-c)@n)<.00005 and abs(np.linalg.solve(A,np.r_[pos,1])[2])<1.e-6
    return np.round(np.r_[a,b],6).tolist()
def calculate():
    frames={};nline=0
    windows={z['key']:z for z in read(OUT/'panels.json')}
    for r in read(OUT/'scores.json'):
        if r['state']!='acquired':continue
        sash=WORK/'scouts'/(r['volume']+'-p'+str(r['trial']))
        H=np.array(read(sash/'simulator.json')['motion'])
        p=read(scanpath(r['run'])/'plan.json');c=np.array(p['slices'][p['preview']-1]['centerRAS'])
        n=np.array(p['sliceDirection'])
        r0=windows[r['window']];v=H[:3,:3]@r0['normal_native']
        center=H[:3,:3]@r0['center_native']+H[:3,3]
        with np.load(sash/'input.npz')as d:
            cross=[[segment(A,v,center),segment(A,n,c)]for A in d['pixel_to_scanner']]
        nline+=sum(b is not None for a in cross for b in a)
        frames[r['run']+'/'+r['window']]=cross
    print('intersection pairs',len(frames),'visible lines checked',nline)
    write(OUT/'intersections.json',frames)
    return frames
def draw(segment,k):
    if segment is None:return ''
    x,y,x1,y1=segment
    stroke='#ffc560'if k==0 else '#38f3d4'
    dash='stroke-dasharray="5 2.8"'if k==0 else ''
    coords=f'x1="{x}" y1="{y}" x2="{x1}" y2="{y1}"'
    return f'<line {coords} stroke="#07131d" stroke-opacity="0.73" stroke-width="2.4" {dash}/><line {coords} stroke="{stroke}" stroke-width="1.36" {dash}/>'
def local(src,pair):
    return f'<svg viewBox="0 0 161 161" class="local" role="img" aria-label="定位像上的两张面"><image href="{src}" width="161" height="161"/>{draw(pair[1],1)}{draw(pair[0],0)}</svg>'
if __name__=='__main__':calculate()
