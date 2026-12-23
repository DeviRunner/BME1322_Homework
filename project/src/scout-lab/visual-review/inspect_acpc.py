"""Use reference planes through AC or PC. No prediction is used in reformatting."""
from read_planes import *

def orth(s,k,index,width=265,span=24):
    bands=(SRC if s in ("MNI","MIX") else points(np.linalg.inv(frame_for(s)),landmarks(paths(s)[1])))
    x,y,z=bands[k]
    R,C=np.mgrid[0:width,0:width]
    U=(C-(width-1)/2)*span/(width-1)
    V=((width-1)/2-R)*span/(width-1)
    off=[(0,-U,V),(U,0,V),(U,V,0)][index]
    return gray(s,values(s,x+off[0],y+off[1],z+off[2]))

def montage(names,tag):
    W=261;pitch=W+5
    canvas=Image.new("RGB",(112+6*pitch,45+len(names)*pitch),"#10212c");d=ImageDraw.Draw(canvas)
    for i in range(6):
        d.text((112+pitch*i+W/2,22),("AC" if i<3 else "PC")+"  "+["SAG","COR","AX"][i%3],
               font=font(20,True),fill="#d8eef7",anchor="mm")
    for r,s in enumerate(names):
        y=45+pitch*r
        d.text((6,y+128),s,fill="#e2eaf3",font=font(20,True),anchor="lm")
        for i in range(6):
            x=112+pitch*i
            im=orth(s,i//3,i%3,W)
            canvas.paste(im,(x,y))
            cx=x+(W-1)/2;cy=y+(W-1)/2
            for direction in (-1,1):
                for a,b in ((1,0),(0,1)):
                    d.line((cx+direction*14*a,cy+direction*14*b,cx+direction*39*a,cy+direction*39*b),
                        fill="#47ffdf",width=2)
            d.line((x+12,y+W-17,x+12+5*(W-1)/24,y+W-17),fill="white",width=3)
    canvas.save(OUT/("acpc-"+tag+".png"))

if __name__=="__main__":
    names=["MNI","MIX","sub-C032","sub-C034","sub-C018"]
    montage(names,"main")
    rest=[s for s in read_json(ER/"original.json")["participants"] if s not in names]
    for j in range(0,len(rest),6):montage(rest[j:j+6],str(j//6+1))

