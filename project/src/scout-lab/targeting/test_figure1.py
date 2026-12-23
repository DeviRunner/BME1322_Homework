"""Post-lock source comparison for Fig.1 using ONLY the T2s released for sub-10."""
from .panels import *
from .sources import DATA
from geometry import points
def check():
    sub="chu-10"
    paneldata=[(k,patch(sub,k),5.74) for k in RECT[sub]]
    paneldata.extend([("corZoom",gray(sub)[570:837,1446:1892],4.30),
                      ("corWide",gray(sub)[275:364,1695:1784],1.1)])
    t2=nib.load(coalign.volume(sub))
    rec=[]
    for f in [coalign.volume(sub),*sorted((DATA/"chu").glob("sub-10*T2w.nii.gz"))]:
        img=nib.load(f)
        a=np.asanyarray(img.dataobj)
        print(f.name,flush=True)
        for side in (0,1):
            _,c=local_field(sub,side)
            start=points(np.linalg.inv(img.affine)@t2.affine,c).round().astype(int)
            if f.suffix==".nii":
                x,y,z=start
                vol=a[x-87:x+88,y-87:y+88,z-39:z+40].transpose(1,0,2)[::-1]
            else:
                x,z,y=start
                vol=a[x-87:x+88,z-30:z+31,y-87:y+88].transpose(2,0,1)[::-1,::-1,::-1]
            v=np.ascontiguousarray(vol,dtype=np.float32)
            if side:v=v[:,::-1].copy()
            for key,ref,scale in paneldata:
                trials=[]
                for sc in ([scale] if key.startswith("1-") else ([3.1,3.6,4.05,4.3,4.6,5.0] if key=="corZoom" else [.94,1.04,1.13,1.24])):
                    score,guess=match3d(v,ref,sc)
                    trials.append((score,sc,guess))
                _,sc,g=max(trials,key=lambda o:o[0])
                (best,zz,cy,cx,mag),gap=refine(ref,v,g,sc)
                if f.suffix==".nii":
                    xyz=start+np.array([(cx-87)*(-1 if side else 1),87-cy,zz-39])
                else:xyz=start+np.array([(cx-87)*(1 if side else -1),30-zz,87-cy])
                original=points(np.linalg.inv(t2.affine)@img.affine,xyz)
                rec.append(dict(key=key,sub=sub,file=f.name,hemisphere="R" if side else "L",ijk=xyz,
                                tensor_ijk=original,ncc=best,scale=mag,margin=gap))
                print(side,key,np.round([best,mag,gap],3),original.round(1),flush=True)
    write_json(OUT/"fig1_check.json",rec)
if __name__=="__main__":check()
