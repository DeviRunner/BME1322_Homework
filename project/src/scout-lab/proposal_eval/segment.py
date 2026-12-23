"""A development-only 2-D U-Net for predicting brain support on a single T1 scout.

Training labels are simulated from independent full-volume segmentations of the
locked 92 train and 26 validation T1 images. No NFBS or historical subject is used.
At prediction time only scout pixels and the order of the three standard planes enter.
"""
from pathlib import Path
import time, json, os, hashlib, sys
os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG',':4096:8')
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
BASE=Path(__file__).parent
LOC=BASE/'local'
DATA=BASE/'data'
OUT=BASE/'out'
NET=DATA/'scout_support.npz'
META=DATA/'scout_support.json'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')

def unit(c,n):
    return nn.Sequential(nn.Conv2d(c,n,3,padding=1,bias=False),nn.BatchNorm2d(n),nn.SiLU(),
                         nn.Conv2d(n,n,3,padding=1,bias=False),nn.BatchNorm2d(n),nn.SiLU())
class Small(nn.Module):
    def __init__(self):
        super().__init__()
        self.enc=nn.ModuleList([unit(4,12),unit(12,24),unit(24,48),unit(48,80)])
        self.base=unit(80,96)
        self.dec=nn.ModuleList([unit(176,64),unit(112,40),unit(64,24),unit(36,12)])
        self.top=nn.Conv2d(12,1,1)
        self.register_buffer('directions',torch.eye(3).reshape(3,3,1,1))
    def forward(self,x,view):
        tag=self.directions.index_select(0,view).expand(-1,-1,161,161)
        z=F.pad(torch.cat((2*x-1,tag),dim=1),(7,8,7,8))
        skips=[]
        for block in self.enc:
            z=block(z);skips.append(z);z=F.max_pool2d(z,2)
        z=self.base(z)
        for block in self.dec:z=block(torch.cat((F.interpolate(z,scale_factor=2),skips.pop()),1))
        return self.top(z)[:,:,7:168,7:168]
def archive(model):
    with NET.open('wb') as f:
        np.savez_compressed(f,**{k:v.detach().cpu().numpy() for k,v in model.state_dict().items()})
def restore(dev):
    meta=read(META)
    assert digest(NET)==meta['weights']
    model=Small()
    with np.load(NET,allow_pickle=False) as z:
        model.load_state_dict({k:torch.from_numpy(z[k]) for k in z.files})
    return model.to(dev).eval()
def samples(part):
    rows=read(DATA/'learn_input.json')['subjects']
    rec=[x for x in rows if x['role']==part]
    assert part in ('train','valid') and len(rec)=={'train':92,'valid':26}[part]
    assert len({d['sha'] for d in rows})==len({d['id'] for d in rows})==118
    assert len({d['source'] for d in rows})==118
    total=sum(r['n'] for r in rec)
    x=torch.empty((total,1,161,161),dtype=torch.uint8)
    y=torch.empty_like(x);j=0
    for r in rec:
        p=LOC/'learning'/(r['id']+'.npz')
        assert digest(p)==r['sha']
        with np.load(p,allow_pickle=False) as f:
            n=r['n'];x[j:j+n,0]=torch.from_numpy(f['x']);y[j:j+n,0]=torch.from_numpy(f['y']);j+=n
    assert j==total
    return x,y
def augment(x,y):
    xy=torch.cat([x,y],1)
    # Joint in-plane deformation for pixels and labels, no new subjects.
    grid=torch.linspace(-1.,1.,161,device=x.device)
    n=x.size(0)
    u=torch.rand(n,8,device=x.device)*2-1
    gridx=grid[None,None,:];gridy=grid[None,:,None]
    rotate=.12*u[:,0,None,None]
    gx=gridx*(1.+.105*u[:,1,None,None])+rotate*gridy+.07*u[:,2,None,None]
    gy=gridy*(1.+.105*u[:,3,None,None])-rotate*gridx+.07*u[:,4,None,None]
    both=F.grid_sample(xy,torch.stack([gx,gy],-1),align_corners=True)
    bias=1.+u[:,5,None,None]*.16+u[:,6,None,None]*.18*gridx+u[:,7,None,None]*.18*gridy
    intensity=(both[:,0].clamp_min(.001)**(.72+.64*torch.rand(n,1,1,device=x.device)))*bias
    return (intensity[:,None]+torch.randn_like(x)*.021).clamp_(0,1.27),both[:,1:2]
def train(dev):
    if META.exists():
        assert read(META)['weights']==digest(NET)
        print('frozen model exists',flush=True);return
    seed=19332
    torch.manual_seed(seed);np.random.seed(seed)
    torch.backends.cudnn.benchmark=False;torch.backends.cudnn.deterministic=True
    model=Small().to(dev,memory_format=torch.channels_last)
    x,y=samples('train');vx,vy=samples('valid')
    bs=24;epochs=18
    optim=torch.optim.AdamW(model.parameters(),lr=2.e-3,weight_decay=.01)
    cycles=torch.optim.lr_scheduler.OneCycleLR(optim,3.e-3,epochs=epochs,steps_per_epoch=len(x)//bs,pct_start=.13)
    best=-1.;hist=[];st=time.time()
    amp=dev=='cuda'
    scaler=torch.cuda.amp.GradScaler(enabled=amp)
    for ep in range(epochs):
        model.train();losses=[]
        for i in torch.randperm(len(x)).split(bs):
            if len(i)!=bs:continue
            u=x[i].to(dev).float()/200;v=y[i].to(dev).float()
            u,v=augment(u,v)
            optim.zero_grad(set_to_none=True)
            with torch.autocast(device_type=dev,enabled=amp):
                logits=model(u,(i%3).to(dev))
                p=logits.float().sigmoid()
                dice=((2*(p*v).sum((2,3))+1)/(p.sum((2,3))+v.sum((2,3))+1)).mean()
                loss=F.binary_cross_entropy_with_logits(logits.float(),v)+1.-dice
            scaler.scale(loss).backward()
            scaler.step(optim);scaler.update();cycles.step()
            losses.append(loss.detach())
        model.eval();dv=[]
        with torch.inference_mode():
            for i in torch.arange(len(vx)).split(bs):
                u=vx[i].to(dev).float()/200;v=vy[i].to(dev).float()
                p=(model(u,(i%3).to(dev))>0).float()
                dv.append((2*(p*v).sum((1,2,3))+1.e-6)/(p.sum((1,2,3))+v.sum((1,2,3))+1.e-6))
        score=float(torch.cat(dv).mean());mean=float(torch.stack(losses).mean())
        hist.append(dict(epoch=ep+1,train_loss=mean,validation_mask_dice=score))
        if score>best:
            best=score;best_ep=ep+1;archive(model)
        print('epoch',ep+1,'loss',round(mean,5),'valid Dice',round(score,5),'seconds',round(time.time()-st,1),flush=True)
    write(META,dict(input_manifest=digest(DATA/'learn_input.json'),weights=digest(NET),source=digest(__file__),
       torch=torch.__version__,seed=seed,parameters=sum(p.numel() for p in model.parameters()),
       train_people=92,validation_people=26,train_planes=len(x),validation_planes=len(vx),batch_size=bs,
       validation_target='T1 whole volume SynthStrip mask sampled at the scout plane, not manual labels',
       selected_epoch=best_ep,validation_dice=best,epochs=hist))

@torch.inference_mode()
def run(dev):
    model=restore(dev);out=LOC/'pred_masks';out.mkdir(parents=True,exist_ok=True)
    rec=[]
    # Each packet contains only images and geometry. Do not load labels or transforms.
    packets=sorted((LOC/'packets').glob('*.npz'))
    assert len(packets)==909
    for a in range(0,len(packets),6):
        batch=packets[a:a+6]
        X=[]
        for f in batch:
            with np.load(f,allow_pickle=False) as z:
                assert set(z.files)=={'images','pixel_to_scanner'}
                X.append(z['images'])
        x=torch.from_numpy(np.concatenate(X)).to(dev)[:,None]
        y=model((x*200).round().clamp(0,255)/200,(torch.arange(len(x),device=dev)%3)).sigmoid()
        y=np.rint(y[:,0].cpu().numpy().reshape(-1,3,161,161)*255).astype(np.uint8)
        for f,arr in zip(batch,y):
            file=out/(f.stem+'.npy');np.save(file,arr,allow_pickle=False)
            rec.append(dict(packet=f.stem,image=digest(f),prediction=digest(file)))
    write(OUT/'support_seal.json',dict(model=digest(META),n=len(rec),records=rec))
    print('sealed scout support',len(rec),flush=True)
if __name__=='__main__':
    torch.set_num_threads(3)
    device='cuda' if torch.cuda.is_available() else 'cpu'
    if '--inference' not in sys.argv:train(device)
    run(device)
