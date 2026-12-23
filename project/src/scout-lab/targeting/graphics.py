"""Quantitative rendering from measured voxels, frozen geometries and article data."""
import base64,io,math
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from geometry import read_json,ROOT
from .experiment import OUT
from . import HERE

PROJECT=ROOT.parent
@lru_cache(maxsize=24)
def font(size,bold=False):
    for path in (["msyhbd.ttc","simhei.ttf","NotoSansCJK-Bold.ttc"] if bold else ["msyh.ttc","simsun.ttc","NotoSansCJK-Regular.ttc"]):
        try:return ImageFont.truetype(path,size)
        except OSError:continue
    raise OSError("Please install a Chinese font such as Microsoft YaHei or Noto Sans CJK")
def gray(x,percentiles=(1.,99.7),gamma=1.):
    a=np.asarray(x)
    lo,hi=np.percentile(a,percentiles)
    return np.uint8(np.clip((a-lo)/max(hi-lo,1e-6),0,1)**gamma*255.+.5)
def uri(img,fmt="WEBP",quality=90):
    out=io.BytesIO()
    if isinstance(img,np.ndarray):img=Image.fromarray(img)
    kwargs={"quality":quality,"method":3} if fmt=="WEBP" else {}
    img.save(out,format=fmt,**kwargs)
    return "data:image/"+fmt.lower()+";base64,"+base64.b64encode(out.getvalue()).decode("ascii")
def windows(sub,key):
    with np.load(OUT/"windows"/(sub+"_"+key+".npz")) as d:
        # Common display window for both programmed versions and both selected
        # slices. Article pixels keep a single independent linear display window.
        data={k:d[k] for k in d.files}
    lo,hi=np.percentile(np.stack([v[::2,::2] for k,v in data.items() if k!="paper"]),[.3,99.8])
    return {k:gray(v,(.3,99.8)) if k=="paper" else np.uint8(255.*np.clip((v-lo)/(hi-lo),0,1))
            for k,v in data.items()}
def compose():
    width,height=1640,1392
    pic=Image.new("RGB",(width,height),"#F2F5F4")
    d=ImageDraw.Draw(pic)
    navy="#122831";ink="#17343F";sub="#516A72";teal="#087F73";coral="#B85234"
    def label(x,y,s,pt=22,colour=ink,b=False):
        d.text((x,y),s,font=font(pt,b),fill=colour)
    d.rectangle((0,0,width,153),fill=navy)
    label(54,22,"ATLAS MRI     /     BME1332                                         STUDY REPLAY     ·     01",21,"#76DED2",True)
    label(50,59,"从论文标题到虚拟扫描",47,"white",True)
    label(861,81,"3 张中心定位像   →   个体配准   →   9 张局部定位像   →   切片规划",20,"#E0EEEF")
    for x,title,detail in [(360,"论文原图","按图注与体数据核对位置"),(788,"Agent 自动推荐","选层时没有读取论文图片"),(1216,"同组中最近的层","事后按物理坐标选层")]:
        label(x,171,title,27,teal if x==788 else ink,True);label(x,212,detail,18,sub)
    rows=read_json(OUT/"article_windows.json")
    ids=["2f","2i","3ax"]
    for j,idx in enumerate(ids):
        row=next(x for x in rows if x["panel"]==idx and x["mode"]=="local")
        subid=row["sub"]
        sample=windows(subid,idx)
        top=252+320*j
        d.rounded_rectangle((34,top-6,1606,top+299),radius=12,fill="white")
        if j<2:
            authors,title,desc="Chu et al.  2025","图 "+idx+"   ·   左海马","12 号    /    7T T2"
        else:authors,title,desc="Tullo et al.  2018","图 3   ·   双侧丘脑","brain1    /    3T T1"
        label(56,top+18,authors,20,teal,True)
        label(54,top+59,title,28,ink,True)
        label(56,top+106,desc,20,sub)
        label(56,top+157,"法向夹角  %.2f°"%row["angle_deg"],20,ink)
        label(56,top+196,"推荐层距图窗中心",18,sub)
        label(56,top+224,"%.2f mm"%row["preview_center_distance_mm"],28,coral,True)
        for i,(center,field) in enumerate([(515,"paper"),(942,"local_preview"),(1369,"local_nearest")]):
            a=Image.fromarray(sample[field])
            a.thumbnail((396,231),Image.Resampling.LANCZOS)
            if a.height<200:a=a.resize((round(230*a.width/a.height),230),Image.Resampling.BICUBIC)
            x,y=center-a.width//2,top+12
            d.rounded_rectangle((center-197,y,center+197,y+232),radius=6,fill="#080E12")
            pic.paste(a,(x,y+(232-a.height)//2))
            if not i:msg="参考窗口   ·   "+("冠状位" if j<2 else "横断位")
            else:
                method="preview" if i==1 else "nearest"
                msg="第 %d / %d 层    ·    NCC %.3f"%(row[method+"_number"],row["planned_count"],row[method+"_ncc"])
            ww=d.textlength(msg,font=font(19,True))
            label(center-ww/2,top+254,msg,19,teal if i==1 else sub,True)
    label(50,1224,"同一影像的离线重切，不能据此推断真实扫描效果。NCC 衡量显示窗口的灰度相关性，1 表示完全正相关。",20,ink,True)
    label(50,1261,"海马切面由标题触发。丘脑目标来自正文。比较时仅按已知空间关系裁窗、投影和调整窗宽，未按相似度挑选 Agent 切片。",18,sub)
    label(50,1302,"图版来源   Chu et al. 10.1038/s41597-025-04586-9  ·  Tullo et al. 10.1038/sdata.2018.107   ·   CC BY 4.0，已裁切及调窗。",17,sub)
    label(50,1334,"体数据   Figshare+ 26075713 / CoBrALab atlases（CC BY-NC-SA 4.0）。本页用于非商业教学，含 CoBrALab 衍生内容。",17,sub)
    pic.save(PROJECT/"Atlas-MRI-paper-comparison.png")
if __name__=="__main__":compose()
