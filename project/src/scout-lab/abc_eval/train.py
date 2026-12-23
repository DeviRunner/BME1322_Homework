"""Train on development packets only. Run with PyTorch; the exported model is NumPy-only."""
import os
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG",":4096:8")
from . import MODELS,WORK,MAN,load,sha,save
import argparse,random,time
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

PACK=WORK/"learning"
STAGES=[(3,24,5,2,3),(24,48,3,2,3),(48,48,3,1,3),(48,72,3,2,3),
        (72,96,3,2,1),(96,96,3,1,1),(96,128,3,2,1)]
class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers=nn.ModuleList([nn.Sequential(nn.Conv2d(i,j,k,s,k//2,groups=g,bias=False),nn.BatchNorm2d(j),nn.SiLU())
                                   for i,j,k,s,g in STAGES])
        self.output=nn.Sequential(nn.Flatten(),nn.Linear(128*6*6,192),nn.SiLU(),nn.Dropout(.1),nn.Linear(192,9))
    def forward(self,x):
        for f in self.layers:x=f(x)
        return self.output(x)
def split(mode,info):
    x=PACK/(mode+'-X.npy'); y=PACK/(mode+'-Y.npz')
    assert sha(x)==info['X'] and sha(y)==info['Y']
    with np.load(y,allow_pickle=False) as t:
        return np.load(x,mmap_mode='r'),t['pose'],t['category'],t['subjects']
def export(m,mean,sd,out,check):
    def arr(t):return t.detach().cpu().numpy().copy()
    z={'mean':arr(mean),'sd':arr(sd),'stages':np.array(STAGES)}
    m.eval()
    with torch.no_grad():
        for i,(conv,bn,act) in enumerate(m.layers):
            scale=bn.weight/(bn.running_var+bn.eps).sqrt()
            z['w'+str(i)]=arr(conv.weight*scale[:,None,None,None])
            z['b'+str(i)]=arr(bn.bias-bn.running_mean*scale)
        for i,fc in enumerate((m.output[1],m.output[4])):
            z['fc'+str(i)]=arr(fc.weight)
            z['fb'+str(i)]=arr(fc.bias)
        z['check_indices']=np.arange(len(check))*11
        z['check_result']=arr(m(check))
    np.savez(out,**z)
def evaluate(m,x,y,c,people,mu,sd,batch,device):
    m.eval()
    with torch.no_grad():
        out=torch.cat([m(torch.tensor(x[i:i+batch],device=device).float()/127.5-1.) for i in range(0,len(x),batch)])
        pred=(out[:,:6]*sd+mu).cpu().numpy()
        acc=(out[:,6:].argmax(1).cpu().numpy()==c)
        # The epoch criterion is a development-only approximation in rotation vector space.
        a=np.linalg.norm(pred[:,0:3]-y[:,0:3],axis=1)
        b=np.linalg.norm(pred[:,3:6]-y[:,3:6],axis=1)
        mean_id=lambda t:float(np.mean([t[people==p].mean() for p in np.unique(people)]))
        return dict(center=mean_id(a),rotvec=mean_id(b),acc=mean_id(acc),
                    loss=mean_id(a+b+2.*(~acc)))
def run(args):
    if (MAN/'reg_frozen.json').exists():raise RuntimeError("Model frozen")
    p=MODELS/'fit.json';meta=load(p)['development']
    x,y,c,ppl=split('train',meta['train'])
    valid=split('valid',meta['valid'])
    assert set(ppl).isdisjoint(set(valid[-1]))
    torch.set_num_threads(3)
    torch.manual_seed(args.seed);np.random.seed(args.seed);random.seed(args.seed)
    torch.backends.cudnn.benchmark=False
    torch.backends.cudnn.deterministic=True
    torch.backends.cudnn.allow_tf32=False
    torch.backends.cuda.matmul.allow_tf32=False
    device=torch.device("cuda" if args.device=="auto" and torch.cuda.is_available() else
                        ("cpu" if args.device=="auto" else args.device))
    m=Model().to(device)
    mu=torch.tensor(y.mean(0),device=device)
    sd=torch.tensor(np.maximum(4.5,y.std(0)),device=device)
    opt=torch.optim.AdamW(m.parameters(),lr=.001,weight_decay=.018)
    n=len(y);b=args.batch;steps=n//b
    lr=torch.optim.lr_scheduler.OneCycleLR(opt,max_lr=.0015,epochs=args.epochs,steps_per_epoch=steps,pct_start=.11,
                                        div_factor=9.,final_div_factor=40.)
    dst=MODELS/args.name
    dst.mkdir(exist_ok=True,parents=True)
    best=np.inf;hist=[];ckpt=dst/'model.pt';ts=time.time()
    signs=torch.tensor([-1.,1.,1.,1.,-1.,-1.],device=device)
    axis=torch.linspace(-1.,1.,161,device=device)
    check=torch.tensor(x[np.arange(16)*11],device=device).float()/127.5-1.
    print("device",device,"parameters",sum(v.numel() for v in m.parameters()),n,steps,flush=True)
    for epoch in range(args.epochs):
        m.train();order=np.random.permutation(n);losses=torch.zeros((),device=device)
        for j in range(steps):
            ids=order[j*b:(j+1)*b]
            xx=torch.from_numpy(x[ids]).to(device).float()/255.
            yy=torch.from_numpy(y[ids]).to(device)
            cc=torch.from_numpy(c[ids]).to(device)
            # Scanner L/R reflection affects the first two images and conjugates the rotation.
            flip=torch.rand((b,1),device=device)<.5
            xx[:,:2]=torch.where(flip[:,:,None,None],xx[:,:2].flip(-1),xx[:,:2])
            yy=torch.where(flip,yy*signs,yy)
            def jitter(k=1):return 2.*torch.rand((b,k,1,1),device=device)-1.
            bias=1.+.12*jitter(3)*axis+.12*jitter(3)*axis[:,None]
            xx=(xx.pow(1.+.26*jitter())*(1.+.14*jitter())*bias+
                .04*jitter()+torch.randn_like(xx)*(.018*(1.+jitter())))
            xx=xx.clamp_(0.,1.)*2.-1.
            opt.zero_grad(set_to_none=True)
            pred=m(xx)
            err=F.smooth_l1_loss(pred[:,:6],(yy-mu)/sd,beta=.5)+.10*F.cross_entropy(pred[:,6:],cc)
            err.backward();nn.utils.clip_grad_norm_(m.parameters(),3.)
            opt.step();lr.step();losses+=err.detach()
        row=evaluate(m,*valid,mu,sd,b,device)
        row.update(epoch=epoch+1,seconds=round(time.time()-ts,2),train_loss=float(losses.item()/steps))
        if row['loss']<best:
            best=row['loss'];bestrow=row
            torch.save(m.state_dict(),ckpt)
        hist.append(row)
        print("%d  train %.4f  dev %.3f mm, %.3f deg, %.2f%%  %.1f s"%(epoch+1,row['train_loss'],row['center'],row['rotvec'],100*row['acc'],row['seconds']),flush=True)
        save(dst/'history.json',dict(history=hist,best=bestrow))
    m.load_state_dict(torch.load(ckpt,map_location=device,weights_only=True))
    check=torch.tensor(valid[0][np.arange(16)*11],device=device).float()/127.5-1.
    export(m,mu,sd,dst/"portable.npz",check)
    info=dict(config=vars(args),device=str(device),torch=str(torch.__version__),trainer=sha(__file__),source=sha(p),
              weights=sha(ckpt),portable=sha(dst/'portable.npz'),valid=bestrow,history=sha(dst/"history.json"),
              rule="minimum subject mean of anchor error (mm) + rotvec difference (deg) + 2*wrong contrast on validation")
    save(dst/'cnn.json',info);print("exported",bestrow)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('--seed',type=int,default=1332);p.add_argument('--epochs',type=int,default=36)
    p.add_argument('--batch',type=int,default=24);p.add_argument('--device',default="auto")
    p.add_argument('--name',default="cnn")
    run(p.parse_args())
