"""Original quantitative plot of measured image planes and projected coordinates."""
from read_planes import *
from summarize_review import VIS,tilt,bounds,scores
from PIL import Image, ImageDraw
import math
import itertools

S="sub-C032"
obj=Case(S)
trans=np.linalg.inv(obj.ref)@obj.matrices["C"]
metrics=scores(obj,obj.matrices["C"])
ref_points=points(np.linalg.inv(obj.ref),obj.xyz[:2])
ccpoints=VIS[S]

navy="#0d1a27"; white="#eff6fb"; muted="#aec0d2"; mint="#5af4d5"; amber="#ffc25a"; violet="#d5a3ff"; stroke="#0a1420"
W=1720;H=1256
im=Image.new("RGB",(W,H),navy)
d=ImageDraw.Draw(im)

def text(x,y,msg,size=23,color=white,strong=False,anchor="lm",outline=0):
    d.text((x,y),msg,font=font(size,strong),fill=color,anchor=anchor,stroke_width=outline,stroke_fill=stroke)

def path(p,q,c,w=4,dash=False):
    p=array(p);q=array(q);l=np.linalg.norm(q-p)
    for x in (np.arange(0,l,23) if dash else [0]):
        a=tuple(p+(q-p)*x/l);b=tuple(p+(q-p)*min(l,x+(14 if dash else l))/l)
        d.line((a,b),fill=stroke,width=w+2)
        d.line((a,b),fill=c,width=w)

def point(p,c,shape,r=8):
    x,y=p
    if shape=="dot":
        d.ellipse((x-r,y-r,x+r,y+r),fill=c,outline=stroke,width=2)
    elif shape=="diamond":
        a=[(x-r,y),(x,y+r),(x+r,y),(x,y-r)]
        d.polygon(a,fill=c,outline=stroke,width=2)
    else:
        for b,col,sz in ((r+1,stroke,6),(r,c,4)):
            d.ellipse((x-b,y-b,x+b,y+b),outline=col,width=sz)

def view(col,row):
    x=42+col*833;y=215+row*490
    source="MNI" if col==0 else S
    if row==0:
        y0=12;y1=-35;z0=6;z1=-16
    else:
        y0=44;y1=-55;z0=34;z1=-12
    factor=802/(y0-y1)
    section=sagittal(source,y0,y1,z0,z1,factor)
    im.paste(section,(x,y))
    d.rectangle((x,y,x+section.width-1,y+section.height-1),outline="#425569",width=2)
    def xy(p):
        return np.array([x+(y0-p[1])*(section.width-1)/(y0-y1),y+(z0-p[2])*(section.height-1)/(z0-z1)])
    anchor=P if row==0 else CC
    model=points(trans,anchor) if col else anchor
    ref=(ref_points if row==0 else ccpoints) if col else (SRC[:2] if row==0 else VIS["MNI"])
    apr,bpr=map(xy,ref);a,b=map(xy,model)
    if col or row==1:path(apr,bpr,mint,4)
    path(a,b,amber,4,True)
    for pt in (a,b):point(pt,amber,"circle",12)
    for pt in (apr,bpr):point(pt,mint,"dot",7)
    if row==0:
        for pp,lab,sign in ((apr,"AC",-1),(bpr,"PC",1)):
            text(pp[0]+sign*47,pp[1]-50,lab,26,white,True,"mm",3)
    else:
        if not col:
            pt=xy(SRC[19])
            point(pt,violet,"diamond",10)
            path(pt+[7,7],pt+[36,44],violet,2)
            text(pt[0]+43,pt[1]+62,"20 号点",21,violet,True,"mm",3)
            text(a[0]-3,a[1]-50,"前缘",22,white,True,"mm",3)
            text(b[0]-10,b[1]-50,"后缘",22,white,True,"mm",3)
    text(x+22,y+26,"前",19,white,True,"mm",3)
    text(x+section.width-25,y+26,"后",19,white,True,"mm",3)
    scale=5 if row==0 else 10
    xpos=x+21;ypos=y+section.height-22
    path([xpos,ypos],[xpos+scale*factor,ypos],white,4)
    text(xpos+scale*factor+9,ypos,str(scale)+" mm",18,white,False,"lm",2)

text(42,47,"偏差从哪里开始？",40,white,True)
text(W-42,49,"MNI152NLin6Asym   /   SNSX C032   /   三片配准 C",24,muted,True,"rm")
point([53,112],mint,"dot",9)
text(77,112,"公开 AC、PC 标志或目测的胼胝体前后缘",23)
point([625,112],amber,"circle",11)
text(651,112,"图谱规划点及其配准后的位置",23)
point([1120,112],violet,"diamond",11)
text(1145,112,"AFID 20，压部最下缘",23)
d.line((42,151,W-42,151),fill="#405469",width=1)
text(42,183,"图谱    /    AC–PC",26,white,True)
text(875,183,"C032    /    AC–PC",26,white,True)
text(42,673,"图谱    /    胼胝体前后缘",26,white,True)
text(875,673,"C032    /    胼胝体前后缘",26,white,True)
for i,j in itertools.product([0,1],repeat=2):view(i,j)
text(42,620,"规划点与公开 AC、PC 在矢状面上的投影重合。",23,mint,True)
text(875,620,f"沿参考法向，AC 高 {metrics['AC_normal_mm']:.2f} mm，PC 低 {-metrics['PC_normal_mm']:.2f} mm。",23,amber,True)
text(42,1108,"橙圈落在前后轮廓附近。紫点对应另一种解剖取点。",23,mint,True)
text(875,1108,f"图谱端点间距 {np.linalg.norm(CC[0]-CC[1]):.1f} mm，个体目测约 {np.linalg.norm(ccpoints[0]-ccpoints[1]):.1f} mm。",23,amber,True)
d.line((42,1150,W-42,1150),fill="#405469",width=1)
text(42,1181,"图中显示解剖基线，层组中心可另外偏移。右侧由个体人工标志确定显示平面，两组点投影到同一正中矢状面。",21,muted)
text(42,1220,"胼胝体边缘由本次读图估计，未经技师复核。图像来自 MNI152 和 OpenNeuro ds004470，供课程研究。",21,muted)
dest=ROOT.parent/"Atlas-MRI-landmark-comparison.png"
im.save(dest)
print(dest,im.size)

