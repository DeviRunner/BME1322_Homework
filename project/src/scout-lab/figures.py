"""Render quantitative plots from NIfTI arrays, scout pixel geometry and measured errors."""
import os
import math
from functools import lru_cache
import csv
from pathlib import Path
import numpy as np
import nibabel as nib
from PIL import Image,ImageDraw,ImageFont
from geometry import ROOT, array, read_json

RESULT=ROOT/"results/held_out"
OUTPUT=ROOT/"results/figures"
COLORS={"A":"#62e5cb","B":"#ffbe79","C":"#aabaff"}
LIGHT="#ebf3fb"
MUTED="#a5b7ca"
BG="#0f161f"
PANEL="#17212c"
BORDER="#304152"


@lru_cache(None)
def font(size,bold=False):
    family=os.environ.get("MRI_FONT_BOLD" if bold else "MRI_FONT")
    if not family:
        family="C:/Windows/Fonts/msyh"+("bd" if bold else "")+".ttc"
    if not Path(family).exists():
        raise FileNotFoundError("Set MRI_FONT and MRI_FONT_BOLD to available CJK-capable font files")
    return ImageFont.truetype(family,size)


def label(draw,x,y,text,size=21,color=LIGHT,bold=False,anchor="lm"):
    draw.text((x,y),text,fill=color,anchor=anchor,font=font(size,bold))


def read_pairs():
    with (RESULT/"evaluation/paired.csv").open(encoding="utf-8-sig") as f:
        return {(r["subject"],r["comparison"]):r for r in csv.DictReader(f)}


def grayscale(values,size,window):
    pixels=np.rint(np.clip(values*(255./window),0.,255.)).astype(np.uint8)
    return Image.fromarray(pixels).resize((size,size),Image.Resampling.BICUBIC).convert("RGB")


def segment(d,pixmap,side):
    # Exact current finite slice intersection with the scout in physical RAS mm.
    n=array(d["sliceDirection"])
    ctr=array(d["slices"][d["preview"]-1]["centerRAS"])
    right,down=pixmap[:3,0]/1.5,pixmap[:3,1]/1.5
    w=np.array([n@right,n@down])
    if np.linalg.norm(w)<.0001:return None
    start=w*(n@ctr)/(w@w)
    v=np.array([-w[1],w[0]])/np.linalg.norm(w)
    cuts=[(np.array([1.,0]),0.,120.75),(np.array([0.,1]),0.,120.75)]
    for axis,dim in zip((d["screenRight"],d["screenUp"]),d["fov"]):
        a=array(axis)
        cuts.append((np.array([a@right,a@down]),float(a@ctr),float(dim)/2))
    lo,hi=-np.inf,np.inf
    for a,t,b in cuts:
        k=v@a
        c=t-start@a
        if abs(k)<1.e-9:
            if abs(c)>b:return None
            continue
        s1,s2=(c-b)/k,(c+b)/k
        lo=max(lo,min(s1,s2))
        hi=min(hi,max(s1,s2))
    if lo>=hi:return None
    return [side/2+(start+x*v)*side/241.5 for x in (lo,hi)]


def draw_line(draw,a,b,color,dashed=False,width=3):
    a,b=array(a),array(b)
    length=np.linalg.norm(b-a)
    if length==0:return
    for offset in (np.arange(0,length,17.) if dashed else [0.]):
        t=min(length,offset+11.) if dashed else length
        segment=[tuple(a+q*(b-a)/length) for q in (offset,t)]
        draw.line(segment,fill="#172027",width=width+2)
        draw.line(segment,fill=color,width=width)


def example(subject="sub-C013"):
    base=RESULT/subject/"pose-1"
    records=read_pairs()
    info=records[subject,"A_vs_B"]
    plans={k:read_json(base/k/"plan.json") for k in "ABC"}
    with np.load(base/"scouts/scout.npz") as inp:
        scouts,mats=inp["images"],inp["pixel_to_scanner"]
    scans=[np.asarray(nib.load(base/k/"stack.nii.gz").dataobj)[:,:,plans[k]["preview"]-1].T for k in "ABC"]
    window=float(np.percentile(np.stack(scans),99.25))
    image=Image.new("RGB",(1500,1196),BG)
    g=ImageDraw.Draw(image)
    label(g,52,57,"三片定位与虚拟复扫",42,LIGHT,True)
    label(g,1448,56,subject+"   /   扰动 1     ·     平移 %.2f mm     ·     旋转 %.2f°"%(float(info["shift_mm"]),float(info["motion_deg"])),23,MUTED,False,"rm")
    g.line((52,105,1448,105),fill=BORDER,width=2)
    label(g,52,147,"01    零点定位像",26,LIGHT,True)
    label(g,300,147,"原点 (0, 0, 0) mm   ·   1.5 × 1.5 × 5 mm",21,MUTED)
    draw_line(g,(938,147),(1002,147),COLORS["A"])
    label(g,1018,147,"A  三片 MNI",21,COLORS["A"])
    draw_line(g,(1210,147),(1274,147),COLORS["B"],True)
    label(g,1290,147,"B  全脑 3D",21,COLORS["B"])
    cols=[52,526,1000];size=382
    for j,x in enumerate(cols):
        g.rounded_rectangle((x,190,x+448,610),radius=14,fill="#030507",outline=BORDER,width=2)
        off=np.array([x+(448-size)//2,208])
        image.paste(grayscale(scouts[j],size,1.11),tuple(off))
        for k in "AB":
            line=segment(plans[k],mats[j],size)
            if line is not None:draw_line(g,off+line[0],off+line[1],COLORS[k],k=="B")
        label(g,x+18,216,["横断","冠状","矢状"][j],20,LIGHT,True)
        for a,pos in zip([("L","R"),("L","R"),("A","P")][j],[(x+17,403),(x+431,403)]):
            label(g,*pos,a,17,MUTED,True,"mm")
    label(g,52,657,"02    同层号复扫",26,LIGHT,True)
    label(g,300,657,"AC–PC   ·   第 17 / 33 层   ·   220 × 220 mm   ·   层厚 5 mm",21,MUTED)
    label(g,1448,657,"下方误差相对人工标志推导的参考系",20,MUTED,False,"rm")
    for j,(x,k) in enumerate(zip(cols,"ABC")):
        g.rounded_rectangle((x,698,x+448,1138),radius=14,fill=PANEL,outline=BORDER,width=2)
        label(g,x+20,730,["A    三片直接配准 MNI","B    全脑三维配准","C    三片校准模板"][j],22,COLORS[k],True)
        size2=315
        g.rectangle((x+2,762,x+446,1076),fill="#000000")
        image.paste(grayscale(scans[j],size2,window),(x+(448-size2)//2,762))
        rec=records[subject,k+"_vs_manual"]
        label(g,x+224,1106,"夹角 %.2f°      法向偏移 %.2f mm"%(float(rec["angle_deg"]),float(rec["normal_offset_mm"])),20,LIGHT,False,"mm")
    label(g,52,1168,"数据来自 OpenNeuro ds004470。定位像和复扫均由个体 MP2RAGE T1w 体数据模拟。",18,MUTED)
    label(g,1448,1168,"Atlas MRI    /    BME1332",18,MUTED,False,"rm")
    OUTPUT.mkdir(parents=True,exist_ok=True)
    image.save(OUTPUT/(subject+".png"),optimize=True)


def comparison():
    scores=read_json(RESULT/"evaluation/summary.json")
    ids=scores["tested"];records=read_pairs()
    image=Image.new("RGB",(1584,940),"#ffffff")
    g=ImageDraw.Draw(image)
    ink="#11263b";muted="#52687a";grid="#d6e0e8"
    colors={"A":"#007c71","B":"#c1680d","C":"#495cca"}
    label(g,54,56,"逐人比较三种规划与人工参照的差异",36,ink,True)
    label(g,54,109,"独立测试 20 人   /   全脑 AC–PC 横断位   /   扰动 1   /   每点代表同一受试者的一套规划",22,muted)
    for k,x,desc in zip("ABC",[930,1140,1325],["A  三片 MNI","B  全脑 3D","C  三片校准"]):
        g.ellipse((x-7,52-7,x+7,52+7),fill=colors[k]);label(g,x+18,52,desc,21,colors[k],True)
    x0=117;step=71
    for q,(metric,desc,limit,yticks) in enumerate([
        ("angle_deg","法向夹角 (°)",5,[0,5,10,15,20]),
        ("normal_offset_mm","法向偏移 (mm)",3,[0,3,6,9,12])]):
        start=218+q*365;base=start+260
        label(g,54,start-41,desc,23,ink,True)
        y=lambda a:round(base-a*260/yticks[-1])
        g.rectangle((x0,y(limit),x0+20*step,base),fill="#edf8f4")
        for t in yticks:
            if t==limit:
                for a in range(x0,x0+20*step,18):g.line((a,y(t),a+10,y(t)),fill="#608c83",width=2)
                label(g,x0+20*step,start-41,"浅绿色范围为该项达到课程参考阈值",19,"#457265",False,"rm")
            else:g.line((x0,y(t),x0+20*step,y(t)),fill=grid,width=1)
            label(g,96,y(t),str(t),18,muted,False,"rm")
        for i,s in enumerate(ids):
            x=x0+step*(i+.5)
            if i:
                g.line((x-step*.5,start,x-step*.5,base),fill="#e7edf1",width=1)
            if q==1:label(g,x,base+29,s[4:],17,muted,False,"mm")
            for j,k in enumerate("ABC"):
                v=float(records[s,k+"_vs_manual"][metric])
                ox=x+(j-1)*14;oy=y(v)
                g.ellipse((ox-7,oy-7,ox+7,oy+7),fill=colors[k],outline="#ffffff",width=1)
                if (q==0 and v>7) or (q==1 and v>6):
                    label(g,ox,oy-22,"%.1f"%v,17,colors[k],True,"mm")
    label(g,54,908,"各受试者按编号排列。参照系由 AC、PC 和中线标志推导，未包含独立的全脑视野框。",19,muted)
    image.save(OUTPUT/"agreement.png",optimize=True)


if __name__=="__main__":
    example()
    example("sub-C018")  # explicitly selected largest baseline miss
    comparison()
    print(OUTPUT)

