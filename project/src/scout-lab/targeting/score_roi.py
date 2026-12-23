"""After-the-fact target scoring at a matched acquisition budget."""
import numpy as np
import nibabel as nib
from geometry import read_json,write_json,array,points,angle
from .reference_roi import reference,ref_geometry
from .score_midline import write_rows
from .sources import SUBJECTS,WORK
from .experiment import OUT,RUN,tasks,freeze
from .agent import stack_from_export
from .regions import groups

METHODS=("base","strict","local")
def inclusion(stack,xyz):
    # Count the centers of *every* manual reference voxel. Clipping is counted,
    # including the finite slice profile and the in-plane crop.
    sp=stack.thickness+stack.gap
    idx=np.zeros(stack.count,dtype=np.int64)
    across=0
    axes=np.column_stack([stack.u,stack.v,stack.n])
    for start in range(0,len(xyz),180000):
        d=(xyz[start:start+180000]-stack.center)@axes
        inplane=(abs(d[:,0])<=stack.fov[0]/2)&(abs(d[:,1])<=stack.fov[1]/2)
        z=d[:,2]/sp+(stack.count-1)/2
        ix=np.floor(z+.5).astype(int)
        inside=(abs(ix-z)*sp<=stack.thickness*.5+1e-7)&(ix>=0)&(ix<stack.count)
        idx+=np.bincount(ix[inside&inplane],minlength=stack.count)
        across+=np.count_nonzero(inside)
    return idx,across

def compute(sub,key,plans,lock,variant="primary"):
    path=RUN/sub/key
    pred=read_json(path/"prediction.json")
    assert pred["lock"]==lock
    template=plans[key]
    obj=reference(sub,key)
    frame,mask=ref_geometry(sub,obj,variant)
    gi=read_json(WORK/sub/"simulator.json")
    source_from_ref=np.linalg.inv(gi["voxel_to_scanner"])@frame
    total=mask.sum()
    sides=[]
    for j in (0,1):
        ix=obj["ijk"][mask&(obj["side"]==j)]
        sidepoints=points(frame,ix)
        inside=0
        for start in range(0,len(ix),200000):
            ijk=points(source_from_ref,ix[start:start+200000])
            inside+=((ijk>=-.5)&(ijk<array(gi["original_shape"])-.5)).all(axis=1).sum()
        sides.append((sidepoints,inside))
    out=dict(subject=sub,structure=key,variant=variant,n=int(total),
             manual_volume_mm3=float(total*abs(np.linalg.det(frame[:3,:3]))),
             t1_supported_percent=100*sum(x[1] for x in sides)/total,
             initial_review="|".join(pred["registration"]["diagnostics"]["flags"]))
    actual=np.vstack([sidepoints.mean(0) for sidepoints,_ in sides])
    M=array(pred["registration"]["scanner_from_atlas"])
    basegroups=np.stack([points(M,a.mean(0)) for a in groups(template)])
    assert len(basegroups)==2
    for mode in METHODS:
        item=pred[mode]
        stack=stack_from_export(item["plan"])
        flags=item.get("evidence",{}).get("flags",[])
        estimated=basegroups if mode=="base" else array(item["evidence"]["estimated_centroids_RAS"])
        err=np.linalg.norm(actual-estimated,axis=1)
        delta=(actual-estimated)@stack.n
        count=[inclusion(stack,x) for x,_ in sides]
        volumes=np.vstack([x[0] for x in count])
        area=volumes.sum(0)
        preview=stack.preview-1
        selected=volumes[:,preview]
        side_coverage=volumes.sum(1)/np.array([len(a) for a,b in sides])
        res=dict(center_mm=err.mean(),left_mm=err[0],right_mm=err[1],
                 coverage=100*area.sum()/total,min_side_pct=100*side_coverage.min(),
                 normal_abs_mm=np.mean(abs(delta)),through_covered_pct=100*sum(x[1] for x in count)/total,
                 preview=preview+1,preview_fraction_pct=100*area[preview]/max(area.max(),1),
                 preview_both=int(min(selected)>0),preview_hit=int(sum(selected)>0),
                 best=int(np.argmax(area))+1,roll_deg=angle(stack.n,stack_from_export(pred["base"]["plan"]).n,True),
                 review="|".join(flags),matched=sum(not a["flags"] for a in item.get("evidence",{}).get("parts",[])))
        if sub.startswith("chu"):
            res.update(T2_normal_deg=angle(stack.n,frame[:3,2],True),
                       T2_raw_number=points(np.linalg.inv(frame),stack.centers()[preview])[2]+1)
        for k,v in res.items():out[mode+"_"+k]=v
    return out

def aggregate(rows):
    metrics=["center_mm","coverage","min_side_pct","preview_fraction_pct","normal_abs_mm"]
    records={}
    for tag,select in [("chu",lambda x:x["subject"].startswith("chu"))]+[(k,lambda x,k=k:x["subject"].startswith("cobra") and x["structure"]==k) for k in tasks("cobra-1")]:
        obs=[x for x in rows if select(x)]
        block=dict(n=len(obs),modes={})
        for mode in METHODS:
            m={k:np.median([r[mode+"_"+k] for r in obs]) for k in metrics}
            m.update(used=sum(int(r[mode+"_matched"]>0) for r in obs),preview_hit=sum(r[mode+"_preview_hit"] for r in obs),
                     minimum_coverage=min(r[mode+"_coverage"] for r in obs))
            block["modes"][mode]=m
        block["improved_center"]=sum(int(r["local_center_mm"]<r["base_center_mm"]-.0001) for r in obs)
        block["lost_coverage"]=sum(int(r["local_coverage"]<r["base_coverage"]-.0001) for r in obs)
        records[tag]=block
    return records

def run():
    lock=freeze()
    plans=read_json(OUT/"template_plans.json")
    rows=[];sensitivity=[]
    for s in SUBJECTS:
        for key in tasks(s):
            v=compute(s,key,plans,lock)
            rows.append(v)
            if s.startswith("chu"):
                print(s,"base and local:",[round(float(v[p+"_"+k]),2) for p in ("base","local") for k in ("center_mm","coverage","T2_normal_deg","preview_fraction_pct")],flush=True)
                for variant in ("header","reverse","with_ERC"):
                    sensitivity.append(compute(s,key,plans,lock,variant))
    write_rows(OUT/"targets.csv",rows)
    write_rows(OUT/"reference_sensitivity.csv",sensitivity)
    stat=aggregate(rows)
    write_json(OUT/"target_summary.json",stat)
    print("Minimum T1 volume support",min(r["t1_supported_percent"] for r in rows))
    for k,c in stat.items():
        print(k,[(p,*[round(float(c["modes"][p][a]),2) for a in ("center_mm","coverage","minimum_coverage","used")]) for p in METHODS],flush=True)

if __name__=="__main__":run()
