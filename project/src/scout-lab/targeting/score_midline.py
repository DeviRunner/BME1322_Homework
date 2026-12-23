"""Retrospective, post-prediction evaluation. Subject-level resampling throughout."""
import csv
from pathlib import Path
import numpy as np
from scipy.stats import binomtest
from geometry import ROOT,array,read_json,write_json,points,compare,angle,Stack
from references import landmarks,acpc_transform
from . import midline
from .replay import HERE,EXT,STORE,SITES,inputs,freeze

TP=Stack.from_plan(read_json(ROOT/"plans/whole-acpc.json"))
OUT=HERE/"results"
def distance(a,b):return np.linalg.norm(a-b,axis=-1)
def write_rows(path,rows):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        keys=list(dict.fromkeys(k for row in rows for k in row))
        w=csv.DictWriter(f,fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

def evaluation():
    lock=freeze()
    with (ROOT/"visual-review/landmark-review.csv").open(encoding="utf-8-sig") as f:
        cc={row["image"]:array([[0,row["genu_y_mm"],row["genu_z_mm"]],
                                [0,row["posterior_y_mm"],row["posterior_z_mm"]]]) for row in csv.DictReader(f)}
    rows=[]
    for site,subjects in SITES.items():
        for s in subjects:
            ref_file=ROOT/f"data/ds004470/{s}_afids.fcsv" if site=="snsx" else EXT/f"data/reference/{s}.fcsv"
            native=landmarks(ref_file)
            for t in ([1,0,2] if site=="snsx" else [1]):
                pred=read_json(STORE/site/s/f"pose-{t}/result.json")
                assert pred["lock"]==lock
                _,motion,_,_=inputs(s,t)
                gt=points(motion,native)
                frame=acpc_transform(gt)
                ref=TP.transform(frame)
                if s in cc:ccref=points(frame,cc[s])
                for k,v in pred["models"].items():
                    row=dict(site=site,subject=s,trial=t,initial=k,error=v.get("error",""))
                    rows.append(row)
                    if "before" not in v:continue
                    M=array(v["before"])
                    before=np.vstack((midline.AC,midline.CC[0],[0,-37.77625,5.97],midline.CC[1]))
                    p0=points(M,before)
                    p1=np.stack([array(v["landmarks"]["landmarks"][label]["scanner"]) for label in midline.KEYS]) if "landmarks" in v else p0
                    A=v.get("updates",{}).get("acpc",dict(matrix=M,flags=["no_packet"]))
                    B=v.get("updates",{}).get("callosal",dict(matrix=M,flags=["no_packet"]))
                    row.update(input_QC="|".join(v.get("input_qc",[])),ACPC_review="|".join(A["flags"]),CC_review="|".join(B["flags"]))
                    for mode,mat,pts,ccpts in [("base",M,p0,p0),("local",array(A["matrix"]),p0 if A["flags"] else p1,p0 if B["flags"] else p1)]:
                        errs=compare(TP.transform(mat),ref)
                        r={"angle":errs["angle_deg"],"offset":errs["normal_offset_mm"],
                           "pass":int(errs["angle_deg"]<=5 and errs["normal_offset_mm"]<=3),
                           "AC":distance(pts[0],gt[0]),"PC":distance(pts[1],gt[1]),
                           "mid":distance(pts[:2].mean(0),gt[:2].mean(0)),
                           "genu":distance(ccpts[2],gt[18]),"inferior":distance(ccpts[3],gt[19])}
                        if s in cc:
                            pair=ccpts[[2,4]]
                            r.update(cc_angle=angle(pair[0]-pair[1],ccref[0]-ccref[1]),
                                     cc_posterior=distance(pair[1],ccref[1]),cc_genu=distance(pair[0],ccref[0]))
                        row.update({mode+"_"+j:float(y) for j,y in r.items()})
    return rows

def summary(rows,site,k):
    allsub=[x for x in rows if x['site']==site and x['initial']==k and x['trial']==1]
    obs=[x for x in allsub if 'local_pass' in x]
    out=dict(total=len(allsub),valid=len(obs),initial_flags=sum(bool(x["input_QC"]) for x in obs),
             ac_review=sum(bool(x["ACPC_review"]) for x in obs),cc_review=sum(bool(x["CC_review"]) for x in obs))
    rng=np.random.default_rng(4529)
    bootstrap=rng.integers(0,len(obs),size=(5000,len(obs)))
    for j in ["pass","angle","offset","AC","PC","mid","genu","inferior","cc_angle","cc_genu","cc_posterior"]:
        if "base_"+j not in obs[0]:continue
        a,b=[array([r[f"{q}_{j}"] for r in obs]) for q in ["base","local"]]
        if j=="pass":
            n1=int((b>a).sum())
            n0=int((b<a).sum())
            out[j]=dict(base=int(a.sum()),local=int(b.sum()),gained=n1,lost=n0,
                        mcnemar=float(binomtest(n1,n1+n0).pvalue) if n1+n0>0 else 1.)
        else:
            out[j]=dict(base=np.median(a),local=np.median(b),
                        base_p90=np.percentile(a,90),local_p90=np.percentile(b,90),
                        better=int((b<a-1e-6).sum()),worse=int((b>a+1e-6).sum()),
                        paired_delta=np.median(b-a),paired_ci=np.percentile(np.median((b-a)[bootstrap],axis=1),[2.5,97.5]))
    if site=="snsx":
        # Across-pose consistency of the same subject's normal and planned center in native coordinates.
        stability=[]
        for sub in SITES[site]:
            pts=[]
            for t in [0,1,2]:
                v=read_json(STORE/site/sub/f"pose-{t}/result.json")["models"][k]
                M=np.linalg.inv(inputs(sub,t)[1])
                pts.append([TP.transform(M@array(p)) for p in (v["before"],v["updates"]["acpc"]["matrix"])])
            vals=[]
            for ix in range(2):
                pairs=[compare(pts[i][ix],pts[j][ix]) for i,j in ((0,1),(1,2),(0,2))]
                vals.extend([np.median([p[m] for p in pairs]) for m in ("angle_deg","center_mm")])
            stability.append(vals)
        out["pose_stability"]={"base_angle_center_local_angle_center":np.median(stability,axis=0)}
    return out

def run():
    rows=evaluation()
    write_rows(OUT/"midline.csv",rows)
    data={}
    for site in SITES:
        data[site]={}
        for k in ["C","A"]:
            m=summary(rows,site,k)
            data[site][k]=m
            print(site,k,"passes",m["pass"],"referrals",m["ac_review"],m["cc_review"])
            print("medians:",{j:[round(float(m[j][v]),2) for v in ["base","local"]] for j in
                ["angle","offset","AC","PC","genu","inferior","cc_angle","cc_posterior"] if j in m})
    write_json(OUT/"midline.json",data)

if __name__=="__main__":run()
