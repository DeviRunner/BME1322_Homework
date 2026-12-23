from audit_core import *
from PIL import Image,ImageDraw
from figures import font
from estimator import appearance
canvas=Image.new("RGB",(1600,1120),"#0d1822");d=ImageDraw.Draw(canvas)
for j,k in enumerate(("mni","calibrated")):
    v,o=appearance(k)[0::2]
    Y,Z=np.meshgrid(np.linspace(55,-65,800),np.linspace(49,-35,560))
    ijk=np.stack([np.zeros_like(Y),Y,Z])
    gray=sample(v,homogeneous(translation=o),ijk)
    gray=np.clip((gray-.07)*255/.96,0,255).astype(np.uint8)
    for i in (0,1):
        x,y=i*800,j*560
        canvas.paste(Image.fromarray(gray),(x,y))
        d.text((x+20,y+10),k+"   x=0",fill="#ffeeaa",font=font(21,True))
        if i:
            for p,t,c in [(P[0],"AC","#5affef"),(P[1],"PC","#5affef"),(CC[0],"G","#f6aa53"),(CC[1],"S","#f6aa53"),(SRC[18],"19","#c1aaff"),(SRC[19],"20","#c1aaff")]:
                a=x+(55-p[1])*799/120;b=y+(49-p[2])*559/84
                d.ellipse((a-6,b-6,a+6,b+6),outline=c,width=2)
                xx,yy={"G":(-12,-27),"S":(23,-15),"19":(-20,20),"20":(30,22),"AC":(-29,20),"PC":(26,16)}[t]
                d.text((a+xx,b+yy),t,font=font(20,True),anchor="mm",fill=c,stroke_width=2,stroke_fill="#19232e")
canvas.save(OUT/"source-view.png")

