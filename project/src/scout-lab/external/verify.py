"""Recompute the primary geometry by a second route and cross-check the audit tables."""
import csv
import json
from pathlib import Path
from collections import Counter
import numpy as np
from fetch import HERE, DATA, ids, inventory, validated
from audit import freeze, OUTPUT
from geometry import ROOT, write_json
from predict import signatures, prediction_file
from fetch_data import digest

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def vector(a):
    return a/np.linalg.norm(a)

def reference_geometry(path,pose,plan):
    """Independent eigenvector calculation, performed in native space first."""
    text=path.read_text(encoding="utf-8-sig").splitlines()
    coord=next(s.split("=")[-1].strip().upper() for s in text if "CoordinateSystem" in s)
    assert coord in ("0","1","LPS","RAS")
    items=list(csv.reader(s for s in text if s and not s.startswith("#")))
    xyz={int(i[11]):np.array(i[1:4],float) for i in items}
    assert len(items)==len(xyz)==32 and sorted(xyz)==list(range(1,33))
    if coord in ("1","LPS"):
        xyz={k:v*[-1,-1,1] for k,v in xyz.items()}
    right=[6,8,12,15,17,21,23,25,27,29,31]
    midline=[xyz[k] for k in (1,2,3,4,5,10,11,14,19,20)]
    midline.extend((xyz[i]+xyz[i+1])/2 for i in right)
    _,directions=np.linalg.eigh(np.cov(np.asarray(midline).T))
    lateral=directions[:,0]
    if sum((xyz[i]-xyz[i+1])@lateral for i in right)<0:
        lateral=-lateral
    anterior=vector(xyz[1]-xyz[2])
    superior=vector(np.cross(lateral,anterior))
    target_axes=np.stack([np.cross(anterior,superior),anterior,superior],axis=1)
    a,p=np.array(plan["referencePointsRAS"])
    forward=vector(a-p)
    source_axes=np.stack([[1.,0,0],forward,np.cross([1.,0,0],forward)],axis=1)
    source_to_scanner=pose[:3,:3]@target_axes@source_axes.T
    mid=pose[:3,:3]@((xyz[1]+xyz[2])/2)+pose[:3,3]
    center=mid+source_to_scanner@(plan["centerRAS"]-(a+p)/2)
    return vector(source_to_scanner@plan["sliceDirection"]),center

def shared_errors():
    paired=rows(ROOT/"results/held_out/evaluation/paired.csv")
    bucket={}
    for r in paired:
        assert r["trial"]=="1"
        bucket.setdefault(r["comparison"],{})[r["subject"]]=r
    B,C,CB=(bucket[m] for m in ("B_vs_manual","C_vs_manual","C_vs_B"))
    assert set(B)==set(C)==set(CB) and len(C)==20
    both={s:{k:float(d[s]["angle_deg"]) for k,d in zip(("B","C","C_vs_B"),(B,C,CB))}
          for s in sorted(B) if B[s]["joint_pass"]==C[s]["joint_pass"]=="False"}
    return {"B_vs_manual":sum(b["joint_pass"]=="True" for b in B.values()),
            "C_vs_B":sum(b["joint_pass"]=="True" for b in CB.values()),"both_missed":both}

def verify():
    lock=freeze()
    assert len([validated(e) for e in inventory().values()])==84
    split=read(OUTPUT/"split-audit.json")
    assert not split["subject_id_intersection"] and split["reconstruction_from_development_only"]["different_voxel_count"]==0
    source_hashes=set(split["sha256_by_subject"].values())
    new_hashes={s:digest(DATA/"images"/(s+".nii.gz")) for s in ids()}
    assert len(source_hashes|set(new_hashes.values()))==72
    plan=read(ROOT/"plans/whole-acpc.json")
    flags={}
    summary={"verified_files":84,"n_unique_compressed_T1":72,"original_agreement":shared_errors(),
             "cohorts":flags}
    protocol=read(HERE/"protocol.json")
    assert protocol["joint"]=={"angle_deg":5,"normal_offset_mm":3}
    assert read(ROOT/"protocol.json")["joint_thresholds"]==protocol["joint"]
    by_cohort={}
    for label in ("original","external","grid_center"):
        cohort=read(OUTPUT/(label+".json"))
        subjects=split["test"] if label=="original" else lock["external_ids"]
        assert cohort["participants"]==subjects
        methods={"A","C"} if label=="grid_center" else set(protocol["variants"])
        table=rows(OUTPUT/(label+".csv"))
        indexed={(r["subject"],r["method"]):r for r in table}
        assert len(indexed)==len(table)==len(subjects)*len(methods)
        valid=0
        diff=[]
        for s in subjects:
            rec=read(prediction_file(label,s))
            assert rec["signatures"]==signatures()
            info=rec["geometry"]
            if label=="original":
                path=ROOT/"data/ds004470"/(s+"_afids.fcsv")
                assert info["sha256"]==split["sha256_by_subject"][s]
            else:
                path=DATA/"reference"/(s+".fcsv")
                assert info["sha256"]==new_hashes[s]
            if not rec.get("problem"):
                nref,cref=reference_geometry(path,np.array(info["scanner_from_native"]),plan)
            for m in methods:
                r=indexed[s,m]
                if r["valid"]=="False":
                    assert r["joint_pass"]=="False" and r["reason"]
                    continue
                valid+=1
                v=rec["models"][m]
                n=vector(np.asarray(v["normal"]))
                c=np.asarray(v["center"])
                theta=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(n,nref)),abs(n@nref)))
                delta=abs((c-cref)@nref)
                diff.append([abs(theta-float(r["angle_deg"])),abs(delta-float(r["normal_offset_mm"])),
                             abs(np.linalg.norm(c-cref)-float(r["center_mm"]))])
                assert (r["joint_pass"]=="True")==bool(theta<=5 and delta<=3)
        md=np.max(diff,axis=0) if diff else np.zeros(3)
        assert max(md)<1e-4, (label,md)
        for m in methods:
            agg=cohort["methods"][m]
            rr=[indexed[s,m] for s in subjects]
            vv=[r for r in rr if r["valid"]=="True"]
            assert len(rr)==agg["n"] and len(vv)==agg["n_valid"]
            assert sum(r["review"]=="True" for r in rr)==agg["n_flagged"]
            assert sum(r["joint_pass"]=="True" for r in rr)==agg["joint_pass"]
            assert [r["subject"] for r in rr if r["joint_pass"]==r["review"]=="False"]==agg["unflagged_failures"]
            for key in protocol["metrics"]:
                if vv:assert abs(np.median([float(r[key]) for r in vv])-agg[key]["median"])<1e-5
        flags[label]={"participants":len(subjects),"measurements":len(table),"independently_checked":valid,
                      "max_discrepancy_deg_normal_mm_center_mm":md.tolist()}
        if label!="grid_center":
            replay=read(OUTPUT/(label+"-replay.json"))
            assert replay["same_pixel_geometry"] and replay["template_sha256"]==lock["model"]
            assert replay["matched_matrices"]==cohort["methods"]["C"]["n_valid"]
            assert replay["matched_matrices"]+replay["same_rejections"]+replay["no_input"]==len(subjects)
        else:
            for s in subjects:
                g=read(prediction_file("external",s))["geometry"]
                h=read(prediction_file("grid_center",s))["geometry"]
                if "scanner_from_native" not in g:continue
                p=np.array(g["scanner_from_native"])
                q=np.array(h["scanner_from_native"])
                np.testing.assert_allclose(p[:3,:3],q[:3,:3],atol=1e-7)
                np.testing.assert_allclose(p[:3,3],q[:3,:3]@g["grid_center_RAS"]+q[:3,3],atol=2e-6)
        by_cohort[label]=indexed
    headers=rows(OUTPUT/"external-headers.csv")
    assert [r["subject"] for r in headers]==ids()
    def spread(key):
        values=[float(r[key]) for r in headers if r[key]]
        return [float(v) for v in np.percentile(values,[0,50,100])]
    summary["header_check"]={
        "voxel_spacing_and_n":dict(Counter(r["spacing"] for r in headers)),
        "forms_and_units":dict(Counter("/".join([r["sform"],r["qform"],r["units"]]) for r in headers)),
        "largest_s_q_difference":spread("s_q_maxdiff")[-1],
        "all_32_fiducials_in_volume":sum(r["n_fiducials_inside"]=="32" for r in headers),
        "ac_pc_length_mm":spread("ac_pc_length_mm"),"grid_midpoint_distance_mm":spread("native_grid_center_norm_mm"),
        "ac_pc_midpoint_distance_mm":spread("ac_pc_midpoint_norm_mm"),
        "zero_in_volume":sum(r["scanner_zero_in_fov"]=="True" for r in headers)}
    for m in ("A","C"):
        passes=lambda label:{s for s in ids() if by_cohort[label][s,m]["joint_pass"]=="True"}
        a,b=passes("external"),passes("grid_center")
        summary.setdefault("header_sensitivity",{})[m]={"gained":len(b-a),"lost":len(a-b),"status_changed":len(a^b)}
    write_json(OUTPUT/"verification.json",summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=="__main__":verify()
