"""Visual checks with adjacent sagittal sections for vessels and poorly defined margins."""
from read_planes import *

def anchors(name):
    return {i["image"]:np.array([[0.,float(i["genu_y_mm"]),float(i["genu_z_mm"])],
        [0.,float(i["posterior_y_mm"]),float(i["posterior_z_mm"])]])
        for i in read_rows(OUT/name)}

def crops(names,table,suffix):
    scale=9
    size=216
    canvas=Image.new("RGB",(6*222+117,len(names)*222+40),"#10212c")
    d=ImageDraw.Draw(canvas)
    for i,k in enumerate(("genu","posterior")):
        for j,x0 in enumerate((-1.25,0,1.25)):
            left=117+(i*3+j)*222
            d.text((left+107,20),k+"  "+str(x0),font=font(17,True),fill="#dceeff",anchor="mm")
    for ii,s in enumerate(names):
        yy=ii*222+40
        d.text((9,yy+45),s,font=font(20,True),fill="#dceeff",anchor="lm")
        for i,(_,y,z) in enumerate(table[s]):
            d.text((8,yy+92+38*i),f"{y:g}, {z:g}",font=font(17),fill="#82e4cf",anchor="lm")
            for j,x0 in enumerate((-1.25,0,1.25)):
                left=117+(i*3+j)*222
                rr,cc=np.mgrid[0:size,0:size]
                result=gray(s,values(s,x0,y-(cc-size/2)/scale,z-(rr-size/2)/scale))
                canvas.paste(result,(left,yy))
                x=left+size/2;y0=yy+size/2
                for k in (-1,1):
                    d.line((x+k*6,y0,x+k*23,y0),fill="#44ece2",width=1)
                    d.line((x,y0+k*6,x,y0+k*23),fill="#44ece2",width=1)
                for k in range(-5,6):
                    d.line((x+k*scale,y0+80,x+k*scale,y0+(90 if k%5==0 else 85)),fill="#d6eeff")
                    d.line((x+80,y0+k*scale,x+(90 if k%5==0 else 85),y0+k*scale),fill="#d6eeff")
    canvas.save(OUT/f"margins-{suffix}.png")

if __name__=="__main__":
    table=anchors("landmark-review-initial.csv")
    priority=["MNI","MIX","sub-C032","sub-C034","sub-C018","sub-C013"]
    names=priority+[s for s in table if s not in priority]
    for i in range(0,len(names),6):crops(names[i:i+6],table,i//6+1)

