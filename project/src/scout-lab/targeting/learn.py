"""Training-only. Extract annotated patch exemplars on the 12 development subjects."""
import argparse
from pathlib import Path
import numpy as np
import nibabel as nib
from PIL import Image,ImageDraw,ImageFont
from geometry import ROOT, points, read_json, write_json
from simulate import native_file, sample
from references import manual
from train_control import DEV
from fetch_data import digest

HERE=Path(__file__).resolve().parent
PATCH=HERE/"model"
CACHE=HERE/"work"/"training"
DX=1.5
S=.625
XX,YY,ZZ=np.mgrid[-6:7,-105:106,-75:76]
GRID=np.stack((XX*DX,YY*S-8.,ZZ*S+4.))
ORG=GRID[:,0,0,0]
STEP=np.array([DX,S,S])
def cache():
    CACHE.mkdir(exist_ok=True,parents=True)
    for sub in DEV:
        p=CACHE/(sub+".npz")
        if p.is_file(): continue
        loc,T=manual(sub,np.eye(4))
        im=nib.load(native_file(sub))
        img=np.asanyarray(im.dataobj)
        v=sample(img,np.linalg.inv(T)@im.affine,GRID)
        v=np.clip(v/max(np.percentile(v,98),1.),0.,1.2)
        np.savez_compressed(p,v=v,xyz=points(np.linalg.inv(T),loc))
        print("training view",sub,flush=True)

def training_sheet():
    # Draw AP as decreasing to the right to match our sagittal display.
    # Screen spans posterior offsets y = -27 ... -57 mm and z = 30 ... -2.
    from scipy import ndimage as ndi
    W,H=320,334
    pic=Image.new('RGB',(4*W,3*H),'#101820')
    draw=ImageDraw.Draw(pic)
    font=ImageFont.truetype("arial.ttf",14)
    z,y=np.mgrid[30:-2.01:-.1,-25:-55.01:-.1]
    for i,s in enumerate(DEV):
        x0=13+i%4*W
        y0=10+i//4*H
        with np.load(CACHE/(s+".npz")) as h:
            v=h["v"]
            coords=h["xyz"]
        q=ndi.map_coordinates(v,np.stack([(0*y-ORG[0])/DX,(y-ORG[1])/S,(z-ORG[2])/S]),order=1)
        tile=Image.fromarray(np.clip((q-.12)*282.,0,255).astype('uint8')).convert("RGB")
        pic.paste(tile,(x0,y0))
        draw.text((x0+3,y0+1),s,fill="#00ffdd",font=font)
        for j in range(5,32,5):
            draw.text((x0+10*j-7,y0+1),str(25+j),fill="#ffe398",font=font)
            draw.text((x0+1,y0+10*j-7),str(30-j),fill="#ffe398",font=font)
            for k in range(5,32,5):
                draw.line((x0+10*j-3,y0+10*k,x0+10*j+3,y0+10*k),fill="#78dae3")
                draw.line((x0+10*j,y0+10*k-3,x0+10*j,y0+10*k+3),fill="#78dae3")
    pic.save(CACHE/"development_splenium.png")

def fit():
    from scipy import ndimage as ndi
    posterior=read_json(HERE/"development_cc.json")
    assert set(posterior)==set(DEV)
    trained,anchors=[],[]
    report=[]
    for sub in DEV:
        with np.load(CACHE/(sub+".npz")) as h:
            v=h["v"]
            xyz=h["xyz"]
        labels=np.vstack((xyz[[0,1,18,19]],[0.,*posterior[sub]]))
        # The five targets are AC, PC, genu, inferior splenium and posterior splenium.
        labels[:,0]=0.
        anchors.append(labels)
        coords=np.mgrid[-2:3,-22:23,-22:23]
        patches=[]
        for base in labels:
            patch=ndi.map_coordinates(v,coords+((base-ORG)/STEP)[:,None,None,None],order=1)
            patches.append(patch)
        trained.append(patches)
        report.append({"id":sub,"T1":digest(native_file(sub)),
                       "afids":digest(ROOT/"data"/"ds004470"/(sub+"_afids.fcsv"))})
    PATCH.mkdir(exist_ok=True,parents=True)
    np.savez_compressed(PATCH/"patches.npz",examples=np.asarray(trained,dtype='float32'),
                        anchors=np.array(anchors),steps=STEP)
    write_json(PATCH/"train.json",dict(development=report,sha256=digest(PATCH/"patches.npz"),
        posterior_source="Non-expert visual readings on development T1, distinct from AFID 20",
        targets=["AC","PC","CC genu anterior","CC splenium inferior","CC splenium posterior"]))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--inspect",action="store_true")
    opts=parser.parse_args()
    cache()
    training_sheet()
    if not opts.inspect: fit()
