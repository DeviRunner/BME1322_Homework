"""Run the frozen size-estimator segmentation network in the PyTorch environment."""
import numpy as np
from proposal_eval.segment import NET, restore, torch
from . import HERE, LOCAL, sha, save

@torch.inference_mode()
def run():
    torch.set_num_threads(3)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = restore(device)
    packets = sorted(LOCAL.glob('*.npz'))
    assert len(packets)==60
    records = {}
    for i in range(0, len(packets), 6):
        batch = packets[i:i+6]
        tiles = []
        for f in batch:
            with np.load(f, allow_pickle=False) as z:
                assert set(z.files)=={'images','pixel_to_scanner'}
                tiles.append(z['images'])
        x = torch.from_numpy(np.concatenate(tiles)).to(device)[:,None]
        y = model((x*200).round().clamp(0,255)/200, torch.arange(len(x), device=device)%3).sigmoid()
        y = np.rint(y[:,0].cpu().numpy().reshape(-1,3,161,161)*255).astype(np.uint8)
        for f,arr in zip(batch,y,strict=True):
            mask = LOCAL/(f.stem+'.npy')
            np.save(mask,arr,allow_pickle=False)
            records[f.stem] = dict(input=sha(f),pred=sha(mask))
    save(LOCAL/'segments.json',dict(device=device,torch=torch.__version__,script=sha(HERE/'unc_support.py'),
                                   weights=sha(NET),records=records),True)
    print('Estimated scout support',len(records),device,flush=True)

if __name__=='__main__':
    run()
