"""Assemble an offline, self-contained review with all of the locked cases."""
from pathlib import Path
import csv,json
import numpy as np
import nibabel as nib
from geometry import ROOT,points,read_json,write_json,array,Stack
from . import HERE,midline
from .replay import SITES,STORE,inputs
from .experiment import OUT,RUN,STUDIES,SUBJECTS,tasks
from .reference_roi import reference,ref_geometry
from .score_midline import TP
from .sources import scout_file
from . import graphics,tiles
from references import landmarks,acpc_transform

BUILD=HERE/"work"/"display"
def readrows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def case(sub,key,plan,score,hist,cost):
    fg=reference(sub,key)
    F,use=ref_geometry(sub,fg)
    gt=points(F,fg["ijk"][use])
    folder=RUN/sub/key
    p=read_json(folder/"prediction.json")
    with np.load(folder/"observed.npz") as f:local=tiles.observation_tiles(f["signal"])
    data=dict(subject=sub,key=key,score=score,hist=hist,compact=cost,
              quality=p["registration"]["diagnostics"],localizer=local,series={},
              strict=dict(parts=p["strict"]["evidence"]["parts"],flags=p["strict"]["flags"]),
              request=p["request"]["virtual"])
    for mode in ("base","local"):
        pred=p[mode]
        parts=pred.get("evidence",{}).get("parts",[])
        m=array(p["registration"]["scanner_from_atlas"])
        pack={"plan":pred["plan"],"parts":parts,"flags":pred["flags"]}
        for contrast in (["T1","T2"] if sub.startswith("chu") else ["T1"]):
            v=nib.load(folder/(mode+"_"+contrast+".nii.gz"))
            pack[contrast]=tiles.display_wave(None,np.asanyarray(v.dataobj),v.affine,plan,m,parts,gt)
            if contrast=="T2":pack["T2plan"]=read_json(folder/(mode+"_T2_plan.json"))
        data["series"][mode]=pack
    return data

def pack_targets():
    scores=readrows(OUT/"targets.csv")
    budget=readrows(OUT/"compact.csv")
    hists=read_json(OUT/"histograms.json")
    plans=read_json(OUT/"template_plans.json")
    cases={}
    pres={}
    for sub in SUBJECTS:
        with np.load(scout_file(sub)) as h:pres[sub]=tiles.scout_tiles(h["images"])
        for key in tasks(sub):
            path=BUILD/"cases"/(sub+"_"+key+".json")
            if not path.exists():
                score=next(x for x in scores if x["subject"]==sub and x["structure"]==key)
                cost={x['mode']:float(x['coverage_pct']) for x in budget if x["subject"]==sub and x["target"]==key and x["depth"]=="9"}
                hist=next(x for x in hists if x["sub"]==sub and x["target"]==key)
                write_json(path,case(sub,key,plans[key],score,hist,cost))
            cases[sub+"_"+key]=read_json(path)
        print(sub,flush=True)
    return cases,pres

def pack_midline():
    from .replay import EXT
    scores=readrows(OUT/"midline.csv")
    cc=readrows(ROOT/"visual-review/landmark-review.csv")
    vis={x["image"]:array([[0,x["genu_y_mm"],x["genu_z_mm"]],[0,x["posterior_y_mm"],x["posterior_z_mm"]]]) for x in cc}
    results=[]
    for site in SITES:
        for s in SITES[site]:
            record=next(r for r in scores if r['site']==site and r['subject']==s and r['trial']=="1" and r['initial']=="C")
            folder=STORE/site/s/"pose-1"
            d=read_json(folder/"result.json")["models"]["C"]
            out=dict(score=record)
            if "error" in d:results.append(out);continue
            M=array(d["before"])
            req=midline.request(M)
            size,frame=req.stack.pixel_grid(req.pitch)
            def project(points_ras):
                return points(np.linalg.inv(frame),points_ras)
            _,motion,_,_=inputs(s)
            P=ROOT/f"data/ds004470/{s}_afids.fcsv" if site=="snsx" else EXT/f"data/reference/{s}.fcsv"
            true=points(motion,landmarks(P))
            local=d["landmarks"]["landmarks"]
            with np.load(folder/"sagittal.npz") as h:
                out["views"]=tiles.observation_tiles(h["signal"])
            for key,prior,anchors in [("acpc",midline.AC,["AC","PC"]),("callosal",midline.CC,["genu","splenium_posterior"])]:
                flags=d["updates"][key]["flags"]
                est=project([local[q]["scanner"] for q in anchors])
                start=project(points(M,prior))
                if key=="acpc":reference_points=project(true[:2])
                elif s in vis:reference_points=project(points(acpc_transform(true),vis[s]))
                else:reference_points=project(true[[18]])
                out[key]={"start":start,"estimated":est if not flags else start,"reference":reference_points,
                          "flags":flags,"scores":[local[q]["score"] for q in anchors]}
            results.append(out)
    return results

def display():
    panels=[]
    for row in read_json(OUT/"article_windows.json"):
        if row["mode"]!="local":continue
        sub=row['sub'];key=row['panel']
        imgs=graphics.windows(sub,key)
        item={"id":key,"sub":sub,"images":{k:graphics.uri(v,quality=94) for k,v in imgs.items()}}
        item.update({m:next(x for x in read_json(OUT/"article_windows.json") if x["mode"]==m and x["panel"]==key)
                     for m in ("base","local")})
        panels.append(item)
    cases,scouts=pack_targets()
    mid=pack_midline()
    return dict(studies=STUDIES,intents=read_json(OUT/"intents.json"),midline=mid,midstats=read_json(OUT/"midline.json"),
                targets=cases,scouts=scouts,panels=panels,summary=read_json(OUT/"target_summary.json"),
                articles=read_json(OUT/"panel_correspondences.json"),
                tullo=read_json(OUT/"tullo_correspondences.json"),
                sources={n:(HERE/"data"/"figures"/(n+".source")).read_text() for n in ("chu1","chu2","tullo3")})

def run():
    BUILD.mkdir(exist_ok=True,parents=True)
    data=display()
    f=BUILD/"display.json"
    f.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"),default=lambda x:x.tolist()),encoding="utf8")
    print(f.stat().st_size,len(data["targets"]),len(data["midline"]))
if __name__=="__main__":run()
