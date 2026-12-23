"""Simulator only. Consume the native scans, emit anonymized scout packets only."""
from . import *
from concurrent.futures import ProcessPoolExecutor
from abc_eval.motion import observe,movement
from estimator import validate
import numpy as np
import nibabel as nib


def collect(r):
    path=ROOT/r["source"]
    assert sha(path)==r["sha"]
    image=nib.load(path)
    assert list(image.shape)==r["shape"] and image.header.get_xyzt_units()[0]=="mm"
    np.testing.assert_allclose(image.affine,r["affine"])
    v=np.asanyarray(image.dataobj,dtype=np.float32)
    assert np.isfinite(v).all()
    names=[]
    for t in TRIALS:
        key=seed_key(r)
        assert not np.allclose(movement("reg",key,t),movement("reg","history_"+r["cohort"]+"_"+r["id"],t))
        obs=observe(v,image.affine,"reg",key,t)
        assert set(obs)=={"images","pixel_to_scanner"}
        x,frames=validate(obs["images"],obs["pixel_to_scanner"])
        assert x.shape==(3,161,161) and frames.shape==(3,4,4)
        p=PACKETS/(packet_name(r,t)+".npz")
        if not p.exists():
            with p.with_suffix(".part").open("wb") as f:
                np.savez(f,**obs)
            p.with_suffix(".part").replace(p)
        with np.load(p,allow_pickle=False) as z:
            assert set(z.files)==set(obs)
            for k in obs:np.testing.assert_array_equal(obs[k],z[k])
        names.append(p)
    return names


def run():
    if not __debug__:raise RuntimeError("Checks must be enabled")
    verify()
    if INPUT.exists():
        check_packets()
        return
    PACKETS.mkdir(exist_ok=True,parents=True)
    rows=load(ROSTER)
    paths=[]
    with ProcessPoolExecutor(4) as pool:
        for i,names in enumerate(pool.map(collect,rows),1):
            paths+=names
            if i%10==0:print("Acquired",i,"people,",len(paths),"packets",flush=True)
    manifest=sign(sorted(paths))
    assert len(set(manifest.values()))==len(manifest)==180
    save(INPUT,dict(utc=utc(),freeze=sha(LOCK),scouts=manifest),True)
    print("Inputs locked",sha(INPUT), flush=True)


if __name__=="__main__":run()
