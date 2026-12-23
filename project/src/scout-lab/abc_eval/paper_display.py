"""Generate source-plane previews without changing locked matches or any numerical score.

The optimizer serializes [upper, lower]. The old preview function expected [lower, upper].
The scoring path uses the fitted plane geometry, never these display pixels.
"""
from . import HERE,OUT,WORK,MAN,load,save,sha,sign,verify_files
from .match import query
from .panel_defs import LOC,dataset
from PIL import Image
from scipy import ndimage as ndi
import cv2,numpy as np,nibabel as nib,io

D=OUT/'paper_planes'
def render(k,meta):
    raw=meta['best'];fit=raw['fit']
    axis=LOC[k][0];x0,y0,x1,y1=LOC[k][1]
    v=nib.load(dataset(raw['scan'],raw['source_index']))
    sl=[slice(None)]*3;sl[axis]=fit['nearest']
    if meta['used']:assert meta['plane']['index_0']==fit['nearest']
    u=np.asarray(v.dataobj[tuple(sl)],dtype=np.float32)
    u=np.clip(u/raw['scale'],0.,1.6)
    layer=u.T[::-1,::(-1 if axis==0 else 1)]
    y,x=np.mgrid[:y1-y0,:x1-x0]
    offsets=np.stack([x-x.mean(),y-y.mean()]).reshape(2,-1)
    pos=np.asarray(fit['affine2'])@offsets+np.asarray(fit['xy'])[:,None]
    blur=max(.4,np.mean(fit['step'])*.39)
    filtered=cv2.GaussianBlur(layer,(0,0),float(blur))
    val=ndi.map_coordinates(filtered,pos[::-1],order=1,prefilter=False).reshape(x.shape)
    hi,lo=fit['window']
    assert 0<=lo<hi
    im=np.rint(np.clip((val-lo)/(hi-lo),0.,1.)*255).astype(np.uint8)
    q,mask=query(k)
    return im,q,mask>.5
def main():
    ver=MAN/'planning_results.json'
    verify_files(load(ver)['files'])
    references=load(OUT/'planning/references.json')
    record={};replacements={};files=[]
    for k,s in references.items():
        dst=D/(k+'_match.png')
        if k=='ed_sa':
            from .ed_panel import prepare
            _,q,ok,_=prepare()
            ok=ok>.5
            im=np.asarray(Image.open(dst).convert('L'))
        else:
            im,q,ok=render(k,s)
            output=io.BytesIO()
            Image.fromarray(im).save(output,format='PNG')
            replacements[dst]=output.getvalue()
        cc=float(np.corrcoef(q[ok],im[ok])[0,1])
        print(k,f"retrieval={s['best']['score']:.4f}",f"redisplayed={cc:.4f}",bool(s['used']),flush=True)
        assert abs(cc-s['best']['score'])<.045
        if s['used']:assert cc>.89
        record[k]=dict(used=s['used'],retrieved=s['best']['score'],redisplayed=cc,masked_pixels=int(ok.sum()))
        files.extend([dst,D/(k+'_paper.png')])
    for path,payload in replacements.items():
        temp=path.with_suffix('.tmp')
        temp.write_bytes(payload);temp.replace(path)
    verify_files(load(ver)['files'])
    save(D/'display_audit.json',dict(version=2,source=sha(__file__),scores=sha(ver),panels=record,files=sign(files),
        note="Publication previews generated from locked integer source layers with the intended positive intensity window. The first PNG writer had interpreted a pair of upper and lower bounds in reverse order. This display-only repair did not change the selected subject, NIfTI slice, physical mapping, registration, planning or scores."))
if __name__=='__main__':main()
