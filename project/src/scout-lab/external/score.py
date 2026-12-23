"""Independent scoring after checking all prediction files for the requested cohort."""
import csv
import math
import argparse
from collections import Counter
import numpy as np
from scipy.stats import binomtest
from fetch import HERE,inventory,validated
from audit import OUTPUT,freeze
from geometry import ROOT, read_json, write_json, array, require_rigid, homogeneous, points, compare
from references import landmarks, metrics, acpc_transform, manual
from evaluate import stat, passes, save_rows
from predict import PROTOCOL,CFG,PLAN,MODELS,SPLIT,prediction_file,signatures
from simulate import perturbation

METRICS=PROTOCOL["metrics"]
PAIRINGS=[("A","C"),("A","MNI_wide"),("A","Mix_narrow"),("MNI_wide","C"),("Mix_narrow","C")]


def wilson(k,n):
    z=1.95996398454
    m=k/n
    center=(m+z*z/(2*n))/(1+z*z/n)
    delta=z/(1+z*z/n)*math.sqrt(m*(1-m)/n+z*z/(4*n*n))
    return [max(0.,center-delta),min(1.,center+delta)]


def describe(group):
    valid=[r for r in group if r["valid"]]
    failed=[r["subject"] for r in group if not r["joint_pass"]]
    miss=[r["subject"] for r in group if not r["joint_pass"] and not r["review"]]
    n=len(group);success=n-len(failed)
    result={"n":n,"n_valid":len(valid),"joint_pass":success,"rate":success/n,
        "wilson95":wilson(success,n),"failed":failed,"unflagged_failures":miss,
        "n_flagged":sum(r["review"] for r in group),"invalid":{r["subject"]:r["reason"] for r in group if not r["valid"]}}
    if valid:
        result.update({metric:stat([r[metric] for r in valid]) for metric in METRICS})
    return result


def paired(rows,first,second):
    a={r["subject"]:r for r in rows if r["method"]==first}
    b={r["subject"]:r for r in rows if r["method"]==second}
    assert sorted(a)==sorted(b)
    improved=[s for s in a if b[s]["joint_pass"] and not a[s]["joint_pass"]]
    lost=[s for s in a if a[s]["joint_pass"] and not b[s]["joint_pass"]]
    stayed=[s for s in a if a[s]["joint_pass"] and b[s]["joint_pass"]]
    joint_miss=[s for s in a if not a[s]["joint_pass"] and not b[s]["joint_pass"]]
    common=[s for s in a if a[s]["valid"] and b[s]["valid"]]
    count=len(improved)+len(lost)
    info={"n":len(a),"jointly_valid":len(common),"newly_passed":improved,"lost_pass":lost,
        "both_pass":stayed,"both_fail":joint_miss,
        "exact_mcnemar_exploratory":float(binomtest(len(improved),count).pvalue) if count else 1.}
    if common:
        for m in METRICS:
            diffs=np.array([a[s][m]-b[s][m] for s in common])
            info[m]={**stat(diffs),"lower_error_second":int((diffs>0).sum())}
    return info


def validate_record(s,cohort,rec,lock):
    assert rec["id"]==s and rec["cohort"]==cohort and rec["signatures"]==lock
    geom=rec["geometry"]
    if "problem" in rec:return
    motion=perturbation(s,1,1332)
    if cohort=="grid_center":
        motion=motion@homogeneous(translation=-array(geom["grid_center_RAS"]))
    np.testing.assert_allclose(motion,geom["scanner_from_native"],atol=1.e-6)
    for name,m in rec["models"].items():
        if "error" in m:continue
        res=PLAN.transform(require_rigid(m["scanner_from_atlas"]))
        np.testing.assert_allclose(res.center,m["center"],atol=1.e-5)
        np.testing.assert_allclose(res.n,m["normal"],atol=1.e-6)


def score(cohort):
    lock=signatures()
    ids=CFG["held_out"] if cohort=="original" else read_json(HERE/"frozen.json")["external_ids"]
    records=[read_json(prediction_file(cohort,s)) for s in ids]
    keys=["A","C"] if cohort=="grid_center" else list(MODELS)
    for s,rec in zip(ids,records):validate_record(s,cohort,rec,lock)
    assert len({r["geometry"]["sha256"] for r in records})==len(ids)
    rows=[]
    geo=[]
    items=inventory()
    hashes=[]
    for rec in records:
        subject=rec["id"]
        g=rec["geometry"]
        problem=rec.get("problem")
        if cohort!="original":
            assert g["sha256"] not in set(SPLIT["sha256_by_subject"].values())
            geo.append({"subject":subject,"cohort":cohort,"shape":"x".join(map(str,g["shape"])),
                "spacing":"x".join("%.5f"%v for v in g["spacing"]),"qform":g["qform"],"sform":g["sform"],
                "s_q_maxdiff":g.get("q_s_maxdiff"),"units":g["units"],
                "native_grid_center_norm_mm":np.linalg.norm(g["grid_center_RAS"]),
                "scanner_zero_in_fov":bool(((array(g["origin_voxel"])>=0)&(array(g["origin_voxel"])<=array(g["shape"])-1)).all()),
                "sha256":g["sha256"],"source":g["source_key"]})
        if not problem:
            motion=require_rigid(g["scanner_from_native"])
            if cohort=="original":
                actual,ref=manual(subject,motion)
            else:
                path=validated(items["reference/"+subject+".fcsv"])
                x=landmarks(path)
                if not np.isfinite(x).all():raise ValueError("Invalid reference "+subject)
                actual=points(motion,x)
                ref=acpc_transform(actual)
                vox=points(np.linalg.inv(array(g["source_affine"])),x)
                geo[-1]["n_fiducials_inside"]=int(np.count_nonzero(((vox>=0)&(vox<array(g["shape"]))).all(1)))
                geo[-1]["ac_pc_length_mm"]=np.linalg.norm(x[0]-x[1])
                geo[-1]["ac_pc_midpoint_norm_mm"]=np.linalg.norm(actual[:2].mean(axis=0))
                geo[-1]["label_md5"]=items["reference/"+subject+".fcsv"]["md5"]
        for name in keys:
            m=rec["models"].get(name,{})
            err=problem or m.get("error")
            line={"subject":subject,"cohort":cohort,"method":name,"valid":not bool(err),"reason":err or ""}
            if err:
                line.update({"review":True,"joint_pass":False})
            else:
                trans=require_rigid(m["scanner_from_atlas"])
                estimated=PLAN.transform(trans)
                d=m["diagnostics"]
                line.update(compare(estimated,PLAN.transform(ref)))
                line.update(metrics(trans,actual,ref))
                line.update({"review":d["review"],"flags":" ".join(d["flags"]),"score":d["score"],
                             "rerun_max_abs":m.get("rerun_matrix_error"),"joint_pass":passes(line)})
            rows.append(line)
    main={k:describe([r for r in rows if r["method"]==k]) for k in keys}
    contrasts={a+"_minus_"+b:paired(rows,a,b) for a,b in PAIRINGS if a in keys and b in keys}
    if cohort=="original":
        legacy=read_json(ROOT/"results/held_out/evaluation/summary.json")["primary"]
        for name in ("A","C"):
            base=legacy[name+"_vs_manual"]
            assert main[name]["joint_pass"]==base["joint_pass"]
            for key in METRICS:
                assert abs(main[name][key]["median"]-base[key]["median"])<1.e-5
    result={"cohort":cohort,"participants":ids,"methods":main,"contrasts":contrasts,
            "contrast_direction":"Positive difference in absolute error means the second method has lower error."}
    save_rows(OUTPUT/(cohort+".csv"),rows)
    if geo:save_rows(OUTPUT/(cohort+"-headers.csv"),geo)
    write_json(OUTPUT/(cohort+".json"),result)
    print(cohort,flush=True)
    for k,v in main.items():
        print(k, v["joint_pass"],"/",v["n"],"valid",v["n_valid"],
             *[round(v[m]["median"],3) if m in v else None for m in METRICS],flush=True)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--original-only",action="store_true")
    a=p.parse_args()
    freeze()
    score("original")
    if not a.original_only:
        score("external")
        score("grid_center")

