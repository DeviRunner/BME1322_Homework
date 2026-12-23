"""Display the original images in an anatomical frame defined solely by published reference points.
No influence of the candidate registrations on this reformat or the grid.
The grid is in reference RAS mm, +y (anterior) at left and +z (superior) up.
"""
from audit_core import *
from PIL import Image,ImageDraw
from figures import font
from functools import lru_cache
from estimator import appearance

def frame_for(s):
    if s in ("MNI","MIX","MEAN"):return np.eye(4)
    x=landmarks(paths(s)[1])
    return acpc_transform(x)

@lru_cache(maxsize=2)
def volume(s):
    if s=="MIX":
        a,_,o=appearance("calibrated")
        return a,homogeneous(translation=o)
    path={"MNI":ATLAS/"T1w.nii.gz","MEAN":ROOT/"models/control_mean.nii.gz"}.get(s)
    if path is None:path=paths(s)[0]
    im=nib.load(path)
    return np.asanyarray(im.dataobj),np.linalg.inv(frame_for(s))@im.affine

def values(s,x,y,z):
    img,aff=volume(s)
    return sample(img,aff,np.stack(np.broadcast_arrays(x,y,z)))

@lru_cache(None)
def window(s):
    if s=="MNI":return 750,8740
    if s in ("MIX","MEAN"):return .02,1.0
    X,Y,Z=np.meshgrid(np.arange(-5.,5.,1.),np.arange(-47.,38.,.5),np.arange(-10.,29.,.5),indexing="ij")
    v=values(s,X,Y,Z)
    w=np.percentile(v,[6,97])
    return max(0.,w[0]-.08*(w[1]-w[0])),w[1]+.08*(w[1]-w[0])

def gray(s,data):
    lo,hi=window(s)
    return Image.fromarray(np.rint(255*np.clip((data-lo)/(hi-lo),0,1)).astype("uint8")).convert("RGB")

def sagittal(s,ymax=45,ymin=-55,zmax=35,zmin=-15,scale=8,x=0,grid=False):
    width=int(round((ymax-ymin)*scale))+1
    height=int(round((zmax-zmin)*scale))+1
    Y,Z=np.meshgrid(np.linspace(ymax,ymin,width),np.linspace(zmax,zmin,height))
    v=values(s,x,Y,Z)
    im=gray(s,v)
    if grid:
        d=ImageDraw.Draw(im,"RGBA")
        for i in range(ymax,ymin-1,-1):
            X=(ymax-i)*scale
            if i%5==0:
                d.line((X,0,X,height),fill=(55,200,255,95),width=1)
                d.text((X,1),str(i),font=font(13,True),anchor="mt",fill=(188,239,255,255),stroke_width=1,stroke_fill="black")
            for j in range(zmax,zmin-1,-1):
                U=(zmax-j)*scale
                if i%5==0 or j%5==0:d.point((X,U),fill=(45,247,213,210))
        for j in range(zmax,zmin-1,-5):
            yy=(zmax-j)*scale
            d.line((0,yy,width,yy),fill=(85,197,255,95),width=1)
            d.text((2,yy),str(j),font=font(13,True),anchor="lm",fill=(188,239,255,255),stroke_width=1,stroke_fill="black")
            d.text((width-2,yy),str(j),font=font(13,True),anchor="rm",fill=(188,239,255,255),stroke_width=1,stroke_fill="black")
    return im

def panel(names,file,x=0):
    canvas=Image.new("RGB",(1620,448*((len(names)+1)//2)),"#0d1822")
    d=ImageDraw.Draw(canvas)
    for i,s in enumerate(names):
        a=(i%2)*810;b=(i//2)*448
        canvas.paste(sagittal(s,x=x,grid=True),(a,b+36))
        d.text((a+8,b+17),s+"   x="+str(x),fill="#c1ddec",font=font(19,True),anchor="lm")
    canvas.save(OUT/file)
    print(file,flush=True)

if __name__=="__main__":
    primary=read_json(ER/"original.json")["participants"]
    for name,ss in [("main",["MNI","MIX","sub-C032","sub-C034","sub-C018","sub-C013"]),("external",["sub-156","sub-087","sub-103","sub-124"])]:
        panel(ss,"read-"+name+".png")
    rest=[s for s in primary if s not in ("sub-C032","sub-C034","sub-C018","sub-C013")]
    for i in range(0,len(rest),6):panel(rest[i:i+6],"read-"+str(1+i//6)+".png")

