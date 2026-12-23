"""Render scientific QC directly from measured voxels. Images stay in study space."""
import numpy as np,nibabel as nib
from PIL import Image,ImageDraw,ImageFont
from geometry import read_json,ATLAS
from references import landmarks
from . import WORK,HERE,OUT,ART,ROOT
from .cohort import GROUPS
from functools import lru_cache

LABEL={"SNSX":"SNSX 7T","Guys":"Guy’s 1.5T","HH":"HH 3T","IOP":"IOP 1.5T","UCLA":"UCLA 3T",
       "balanced":"Equal-source mean","old":"C  /  original","new":"C2  /  pooled"}
@lru_cache(24)
def font(n,b=False):
    for s in (["msyhbd.ttc","arialbd.ttf","DejaVuSans-Bold.ttf"] if b else ["msyh.ttc","arial.ttf","DejaVuSans.ttf"]):
        try:return ImageFont.truetype(s,n)
        except OSError:pass
    return ImageFont.load_default(size=n)
def tone(v):
    v=np.array(v,float)
    lo,hi=np.percentile(v,[.8,99.75])
    return np.uint8(np.clip((v-lo)/(hi-lo+1e-10),0,1)*255+.5)
def mid_sagittal(vol):
    # Atlas anterior on the left, superior upwards; crop before displaying.
    return vol[90:93,26:186,18:162].astype(float).mean(axis=0).T[::-1,::-1]
def qc(s="HH"):
    a=sorted([q for q in (read_json(f) for f in (WORK/"alignment/train").glob("*.json")) if q["site"]==s],key=lambda r:r["id"])
    if not a:return
    w,h=216,228
    cols=6
    image=Image.new("RGB",(w*cols,h*((len(a)+cols-1)//cols)),(12,32,40))
    g=ImageDraw.Draw(image)
    marks=landmarks(ATLAS/"afids.fcsv")[:2]
    for j,r in enumerate(a):
        v=np.load(WORK/"aligned"/(r["id"]+".npy"),mmap_mode="r")
        x=(j%cols)*w;y=(j//cols)*h
        tile=Image.fromarray(tone(mid_sagittal(v))).resize((210,189),Image.Resampling.LANCZOS)
        image.paste(tile,(x,y))
        for a0 in marks:
            xp=x+(59.-a0[1]+.5)*210/160
            yp=y+(89.-a0[2]+.5)*189/144
            g.line((xp,yp-6,xp,yp-2),fill="#4ee8ca",width=1)
            g.line((xp,yp+2,xp,yp+6),fill="#4ee8ca",width=1)
        text=r["id"]+"  "+("skip" if r["flags"] else "use")+"  "+str(round(r['local_ncc_control'],2))
        g.text((x+6,y+195),text,fill="#ffad7f" if r['flags'] else "#66ead2",font=font(15))
    image.save(WORK/(s+"-qc.png"))
def templates():
    info=read_json(ART/"training.json")
    names=[x["site"] for x in info["sites"]]+["balanced"]
    im=Image.new("RGB",(3*376,2*228),"#102932")
    d=ImageDraw.Draw(im)
    combined=[]
    for j,k in enumerate(names):
        x=j%3*376;y=j//3*228
        vol=np.asarray(nib.load(ART/(k+".nii.gz")).dataobj)
        combined.append(vol)
        sag=tone(mid_sagittal(vol))
        axial=tone(vol[11:171,26:186,78].T[::-1])
        im.paste(Image.fromarray(sag),(x+10,y+49))
        im.paste(Image.fromarray(axial),(x+192,y+43))
        d.text((x+12,y+7),LABEL[k],font=font(17,True),fill="#91e5d8")
        if j<5:
            site=info["sites"][j]
            d.text((x+210,y+9),"n = "+str(site["n"])+"   /   20%",font=font(15),fill="#eaf5f7")
    np.testing.assert_allclose(np.mean(combined[:-1],axis=0),combined[-1],atol=2.e-6)
    OUT.mkdir(exist_ok=True,parents=True)
    im.save(OUT/"templates.png")
if __name__=="__main__":
    for k in GROUPS:qc(k)
    if (ART/"training.json").exists():templates()
