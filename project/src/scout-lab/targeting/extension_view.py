"""Prepare lightweight paired T1 previews and post-prediction label contours."""
import csv,json
from dataclasses import replace
from pathlib import Path
import numpy as np
from . import HERE,agent,tiles
from .graphics import uri,gray
from .rank import rerank
from .extension import ORDERED,VALIDATION,MODELS,OUT,STORE,commit,files
from .extension_score import reference
from simulate import Scanner,perturbation
from geometry import read_json,array,points
from fetch_data import digest

CACHE=HERE/"work/display/validation.json"
def numeric(z):
    try:return float(z)
    except (TypeError,ValueError):return z
def load(name):
    with (OUT/name).open(encoding="utf-8-sig",newline="") as f:
        return [{k:numeric(z) for k,z in row.items()} for row in csv.DictReader(f)]
def make():
    lock=commit()
    sources=read_json(HERE/"extension_score_sources.json")
    plan=read_json(OUT/"template_plans.json")["hippocampus"]
    data=load("extension.csv")
    stats=read_json(OUT/"extension_summary.json")
    out={"summary":stats,"cases":{},"pairs":{}}
    for s in VALIDATION:
        meta,frames,_,xyz=reference(s,sources)
        ref=points(frames["primary"],xyz)
        machine=Scanner.from_file(files(s,"predict")[0],perturbation(s,1))
        sample=out["cases"][s]={"closure":meta["closure_mm"],"views":{}}
        with np.load(STORE/s/"scout.npz",allow_pickle=False) as h:
            sample["first"]=tiles.scout_tiles(h["images"])
        tilesets={}
        for k in MODELS:
            p=read_json(STORE/s/(k+".json"))
            r=next(r for r in data if r["subject"]==s and r["model"]==k and r["variant"]=="primary")
            before=sample["views"][k]=dict(metrics=r,images={})
            if r["error"]:continue
            pose=array(p["registration"]["scanner_from_atlas"])
            for b in ["base","rerank","local"]:
                obj=p["base" if b=="rerank" else b]
                q=rerank(plan,p["registration"],obj["plan"]) if b=="rerank" else obj["plan"]
                assert q["preview"]==r[b+"_preview"]
                st=agent.stack_from_export(q)
                ix=st.preview-1
                stack=replace(st,center=st.centers()[ix],count=1,preview=1)
                v,a=machine.scan(stack,.5)
                origin=st.pixel_grid(.5)[1]@array([0,0,ix,1])
                np.testing.assert_allclose(origin,a[:,3],atol=1e-5)
                fits=obj.get("evidence",{}).get("parts",[])
                pred=tiles.boundary(tiles.atlas_mask(plan,a,v.shape,pose,fits))
                manual=tiles.boundary(tiles.reference_mask(ref,a,v.shape))
                tilesets[k,b]=(v[:,:,0].T,pred[:,:,0].T>0,manual[:,:,0].T>0)
        if tilesets:
            joint=gray(np.stack([x[0] for x in tilesets.values()]),(.25,99.85),.90)
            for n,((k,b),(v,pred,manual)) in enumerate(tilesets.items()):
                rgb=np.repeat(joint[n,:,:,None],3,axis=2)
                rgb[pred]=[68,235,222]
                rgb[manual]=[255,195,69]
                rgb[pred&manual]=[255,255,255]
                sample["views"][k]["images"][b]={"plain":uri(joint[n],quality=95),"marked":uri(rgb,"PNG")}
        del machine
        print(s,flush=True)
    for k in MODELS:
        obs=[z for z in data if z["model"]==k and z["variant"]=="primary" and z["cohort"]=="validation" and not z["error"]]
        assert len(obs)==stats[k]["primary"]["valid"]
        out["pairs"][k]={"helpful":min(obs,key=lambda x:x["change_mm"])["subject"],
                         "worst":max(obs,key=lambda x:x["change_mm"])["subject"]}
    assert lock==commit()
    CACHE.parent.mkdir(exist_ok=True,parents=True)
    CACHE.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(",",":"),default=lambda a:a.tolist()),encoding="utf8")
    print(CACHE.name,CACHE.stat().st_size)
if __name__=="__main__":make()
