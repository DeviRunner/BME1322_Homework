"""Exploratory analysis of a smaller slice budget and a preview-selection control.

Inspect 1, 5 or 9 of the original 1-mm layers, centered on the selected layer.
No fitting or change to the original saved predictions. Slice count, field and
gap remain matched between policies at each budget.
"""
import numpy as np
from scipy import ndimage as ndi
from geometry import read_json,write_json,array,Stack,points
from .agent import stack_from_export
from .regions import groups,corrected_groups
from .reference_roi import reference,ref_geometry
from .score_roi import inclusion
from .score_midline import write_rows
from .experiment import OUT,RUN,SUBJECTS,tasks

def same_rank(base,parts):
    areas=[]
    for part in parts:
        idx=(part-base.center)@base.n/(base.thickness+base.gap)+(base.count-1)/2
        hist=np.histogram(idx,np.arange(base.count+1)-.5)[0]
        areas.append(ndi.gaussian_filter1d(hist.astype(float),.72))
    score=sum(areas)
    if len(parts)==2 and np.min(areas,axis=0).max()>0:score+=2*np.min(areas,axis=0)
    return int(np.argmax(score))

def run():
    plans=read_json(OUT/"template_plans.json")
    rows=[]
    for sub in SUBJECTS:
        for key in tasks(sub):
            pred=read_json(RUN/sub/key/"prediction.json")
            template=plans[key]
            g=reference(sub,key)
            F,take=ref_geometry(sub,g)
            xyz=points(F,g["ijk"][take])
            raw=stack_from_export(pred["base"]["plan"])
            local=stack_from_export(pred["local"]["plan"])
            assert (raw.thickness,local.thickness,raw.gap,local.gap)==(1.,1.,0.,0.)
            assert raw.count==local.count and np.allclose(raw.fov,local.fov)
            rawhist,_=inclusion(raw,xyz)
            newhist,_=inclusion(local,xyz)
            M=array(pred["registration"]["scanner_from_atlas"])
            rank=same_rank(raw,[points(M,v) for v in groups(template)])
            matches=pred["local"]["evidence"]["parts"]
            if pred["local"]["evidence"]["applied"]:
                assert same_rank(local,[points(M,v) for v in corrected_groups(template,matches)])==local.preview-1
            rows.append(dict(sub=sub,target=key,base=raw.preview,rerank=rank+1,local=local.preview,
                             voxels=len(xyz),base_hist=rawhist.tolist(),local_hist=newhist.tolist()))
            del xyz
    write_json(OUT/"histograms.json",rows)
    long=[]
    for v in rows:
        for k in ("base","rerank","local"):
            center=v[k]-1
            hist=v["local_hist" if k=="local" else "base_hist"]
            for n in (1,5,9):
                off=min(max(0,center-n//2),len(hist)-n)
                long.append(dict(subject=v["sub"],target=v["target"],mode=k,depth=n,
                       first=off+1,selected=center+1,coverage_pct=100*sum(hist[off:off+n])/v["voxels"]))
    write_rows(OUT/"compact.csv",long)
    for category in ("chu",*tasks("cobra-1")):
        obs=[v for v in long if v['depth']==9 and (v["subject"].startswith("chu") if category=="chu" else
               v["subject"].startswith("cobra") and v["target"]==category)]
        print(category,*[(key,round(float(np.median([x["coverage_pct"] for x in obs if x["mode"]==key])),2))
                            for key in ("base","rerank","local")])
if __name__=="__main__":run()
