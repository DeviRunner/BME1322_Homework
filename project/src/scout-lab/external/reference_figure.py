"""Plot C032's AFID-based scoring construction using the physical scan geometry."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from geometry import ROOT, Stack, read_json, array, points, unit, compare
from references import manual
from simulate import native_file, sample
from figures import font, read_pairs
import numpy as np
import nibabel as nib
from PIL import Image, ImageDraw

s="sub-C032"
folder=ROOT/"results/held_out"/s/"pose-1"
motion=array(read_json(folder/"simulator/truth.json")["scanner_from_native"])
xyz,f=manual(s,motion)
atlas=Stack.from_plan(read_json(ROOT/"plans/whole-acpc.json"))
ref=atlas.transform(f)
pred=atlas.transform(array(read_json(folder/"C/registration.json")["scanner_from_atlas"]))
scores=compare(pred,ref)
row=read_pairs()[s,"C_vs_manual"]
for metric in ("angle_deg","normal_offset_mm"):
    assert abs(scores[metric]-float(row[metric]))<1.e-5

pair=np.array([6,8,12,15,17,21,23,25,27,29,31])-1
single=np.array([1,2,3,4,5,10,11,14,19,20])-1
midpoints=(xyz[pair]+xyz[pair+1])/2
mid=np.vstack([xyz[single],midpoints])
plane_point=mid.mean(0)
plane_norm=np.linalg.eigh(np.cov(mid.T))[1][:,0]
assert (len(mid),len(single),len(midpoints))==(21,10,11)
ac,pc=xyz[:2]
origin=(ac+pc)/2
offset=float((ref.center-origin)@ref.n)
img=nib.load(native_file(s))
vol=np.asarray(img.dataobj)
affine=motion@img.affine

W,H=580,466
gap,outer=26,42
canvas=Image.new("RGB",(W*3+gap*2+outer*2,858),"#101b28")
d=ImageDraw.Draw(canvas)
snow="#f1f9fc";pale="#b8cada";mint="#52edd4";gold="#ffbc62";blue="#92c8ff";ink="#101b28"
def label(x,y,t,sz=26,c=snow,b=False,anchor="lm",stroke=0):
    d.text((x,y),t,font=font(sz,b),fill=c,anchor=anchor,stroke_width=stroke,stroke_fill="#101922")

def segment(p,q,color,width=4,dashed=False):
    p=np.asarray(p);q=np.asarray(q)
    if dashed:
        length=np.linalg.norm(q-p)
        for i in np.arange(0,length,20):
            a=p+(q-p)*i/length
            b=p+(q-p)*min(i+12,length)/length
            d.line((tuple(a),tuple(b)),fill=color,width=width)
    else:
        d.line((tuple(p),tuple(q)),fill="#12202b",width=width+2)
        d.line((tuple(p),tuple(q)),fill=color,width=width)

class Slice:
    def __init__(self,j,center,horiz,up,mm):
        self.center=np.array(center)
        self.u=unit(horiz);self.v=unit(up)
        assert abs(self.u@self.v)<1.e-6
        self.dx=mm/W
        self.x=outer+(gap+W)*j;self.y=176
        self.base=np.array([self.x+(W-1)/2,self.y+(H-1)/2])
        row,col=np.mgrid[0:H,0:W]
        phys=center[:,None,None]+self.dx*(self.u[:,None,None]*(col-(W-1)/2)-self.v[:,None,None]*(row-(H-1)/2))
        numbers=sample(vol,affine,phys)
        intensity=np.clip((numbers-80)/3600,0,1)**.88
        canvas.paste(Image.fromarray(np.rint(255*intensity).astype(np.uint8)).convert("RGB"),(self.x,self.y))
        d.rectangle((self.x,self.y,self.x+W-1,self.y+H-1),outline="#415261",width=1)
    def pos(self,p):
        delta=p-self.center
        assert abs(delta@np.cross(self.u,self.v))<1.e-5
        return self.base+np.array([delta@self.u,-delta@self.v])/self.dx
    def line(self,pt,n,color,width=4,dashed=False):
        # Intersection of a 3D plane with the displayed reconstruction.
        a,b=self.u@n,-self.v@n
        z=(pt-self.center)@n/self.dx
        xmax=(W-1)/2-2;ymax=(H-1)/2-2
        if abs(b)>abs(a):
            ends=[np.array([x,(z-a*x)/b]) for x in (-xmax,xmax)]
        else:
            ends=[np.array([(z-b*y)/a,y]) for y in (-ymax,ymax)]
        for u,v in ends:
            assert abs(u)<=xmax+.1 and abs(v)<=ymax+.1
            assert abs((self.center+(self.u*u-self.v*v)*self.dx-pt)@n)<1.e-6
        segment(self.base+ends[0],self.base+ends[1],color,width,dashed)
    def point(self,p,color,r=9):
        x,y=self.pos(p)
        d.ellipse((x-r-2,y-r-2,x+r+2,y+r+2),fill=ink)
        d.ellipse((x-r,y-r,x+r,y+r),fill=color)
    def directions(self,left,right):
        for x,t in ((self.x+25,left),(self.x+W-25,right)):
            label(x,self.y+27,t,22,snow,True,"mm",2)
    def heading(self,i,t):
        label(self.x,133,i,26,mint,True)
        label(self.x+53,133,t,29,snow,True)
    def note(self,a,b):
        label(self.x,684,a,24,snow,True)
        label(self.x,728,b,23,pale)

label(outer,51,"人工标志如何变成横断位参考切面",38,snow,True)
label(canvas.width-outer,53,"SNSX    /    C032    ·    第 1 次扰动",24,pale,True,"rm")
d.line((outer,94,canvas.width-outer,94),fill="#34475b",width=2)
z=array([0,0,1])
h=unit(np.cross(ref.u,z))
up=unit(np.cross(h,ref.u))
assert h[1]<0 and up[2]>0
sag=Slice(0,origin+up*4,h,up,105)
sag.heading("01","标出前连合和后连合")
sag.directions("前","后")
sag.line(origin,ref.n,blue,3,True)
segment(sag.pos(ac),sag.pos(pc),blue,4)
for p,t,dx in ((ac,"AC",-36),(pc,"PC",36)):
    x,y=sag.pos(p)
    segment([x,y],[x+dx*.73,y-44],blue,3)
    sag.point(p,blue)
    label(x+dx,y-65,t,25,snow,True,"mm",3)
sag.note("每位标注者在完整 T1 上定位解剖点。","AC–PC 连线给出切面的前后方向。")

right,left=xyz[14],xyz[15]
midpoint=(right+left)/2
xaxis=unit(right-left)
zaxis=unit(z-xaxis*(z@xaxis))
cor=Slice(1,midpoint-zaxis*10,xaxis,zaxis,135)
cor.heading("02","由多组标志拟合正中面")
cor.directions("左","右")
cor.line(plane_point,plane_norm,mint,4,True)
segment(cor.pos(right),cor.pos(left),blue,3)
for pt in (right,left):cor.point(pt,blue)
cor.point(midpoint,mint,7)
px,py=cor.pos(midpoint)
segment([px+3,py+7],[px+58,py+77],mint,3)
label(px+61,py+96,"左右点的中点",22,snow,True,"mm",3)
cor.note("10 个中线点与 11 对左右标志的中点共同","拟合正中面。图中展示一对侧脑室标志。")

p=Slice(2,origin+up*5,h,up,133)
p.heading("03","比较参考层和 C 的预测层")
p.directions("前","后")
p.line(origin,ref.n,blue,3,True)
p.line(ref.center,ref.n,mint,5)
p.line(pred.center,pred.n,gold,5)
for pt in (ac,pc):p.point(pt,blue,6)
p.note(f"参考中心层与 AC–PC 线平行，相距 {offset:.2f} mm。",f"三维夹角 {scores['angle_deg']:.2f}°，法向偏移 {scores['normal_offset_mm']:.2f} mm。")
d.line((outer,774,canvas.width-outer,774),fill="#34475b",width=2)
for x,c,t in ((outer,blue,"人工标志 / AC–PC 线"),(533,mint,"拟合正中面 / 参考中心层"),(1095,gold,"C 预测中心层")):
    segment((x,813),(x+45,813),c,5)
    label(x+61,813,t,22,snow)
label(canvas.width-outer,813,"全脑 T1 重建图 · 仅用于评分说明",20,pale,False,"rm")
path=ROOT.parent/"Atlas-MRI-ACPC-reference.png"
canvas.save(path)
print(path,canvas.size,offset,scores["angle_deg"],scores["normal_offset_mm"])

