"""Lossless offline filmstrips from the saved scanner signal, using the GUI display window."""
from . import *
from .windows import PLOTS
from scan_agent.scanner import gray
from PIL import Image
import nibabel as nib,numpy as np
import gzip,io,base64,shutil,math
from pathlib import Path
from collections import Counter
def enc(b):return base64.b64encode(b).decode('ascii')
def png(im):
    f=io.BytesIO();Image.fromarray(im).save(f,format='PNG');return 'data:image/png;base64,'+enc(f.getvalue())
def srcurl(f):
    t='png' if f.suffix=='.png'else 'jpeg'
    return 'data:image/'+t+';base64,'+enc(f.read_bytes())
def prepare():
    seen={};codes={};raw={}
    for r in read(OUT/'trials.json'):
        if r['state']!='acquired': continue
        key=r['run'];d=scanpath(key)
        p=read(d/'plan.json');name=r['volume']+'-p'+str(r['trial']);sc=WORK/'scouts'/name
        record=read(sc/'simulator.json')
        M=np.array(record['motion'])
        vol=nib.load(d/'stack.nii.gz');a=np.asanyarray(vol.dataobj)
        upper=float(np.percentile(a[::2,::2,::2],99.8))
        gui=gray(a.transpose(2,1,0),upper*1.02,low=.018*upper,gamma=.92)
        rec=gui[r['preview']-1]
        np.testing.assert_array_equal(rec,np.asarray(Image.open(d/'recommended.png')))
        thumbs=FIG/'recommended';thumbs.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(d/'recommended.png',thumbs/(key+'.png'))
        W,H,L=a.shape;buf=gui.tobytes();h=hashlib.sha256(buf).hexdigest()
        if h not in seen:
            x=gzip.compress(buf,compresslevel=4,mtime=0);seen[h]=len(x)
            assert gzip.decompress(x)==buf
            (WORK/'films').mkdir(exist_ok=True)
            (WORK/'films'/(h+'.gz')).write_bytes(x)
        cog=[]
        for j,im in enumerate(np.load(sc/'input.npz')['images']):
            px=gray(im,1.1,.032)
            Image.fromarray(px).save(sc/f'scout{j+1}.png')
            cog.append(png(px))
        R=M[:3,:3];t=M[:3,3];theta=np.degrees(np.arccos(np.clip((np.trace(R)-1)/2,-1,1)))
        assert theta<10 and max(abs(t))<10
        codes[key]=dict(film=h,w=W,h=H,n=L,preview=r['preview'],mm=r['mm'],fov=p['fov'],review=p['review'],flags=p['reviewFlags'],
            search=p['search'],shift=t,angle=theta,center=p['slices'][r['preview']-1]['centerRAS'],scouts=cog,previewPNG=srcurl(d/'recommended.png'))
        raw[key]=dict(film_sha256=h,w=W,h=H,count=L,search=p['search'],review=p['review'],rotation_deg=theta,displacement_RAS_mm=t.tolist(),
            pixel_to_scanner=p['voxelColumnRowLayerToScannerRAS'],scouts_id=name)
    write(WORK/'media.json',codes)
    write(OUT/'signals.json',raw)
    print(len(codes),'visits,',len(seen),'distinct display stacks',round(sum(seen.values())/1048576,2),'MiB compressed')
    print('layers',sum(x['n']for x in codes.values()))
if __name__=='__main__':prepare()
