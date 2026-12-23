"""Post hoc paired evaluation. The only held-out consumer of the manual landmarks."""
import csv
import argparse
from pathlib import Path
import numpy as np
import nibabel as nib
from geometry import ROOT, DATA, Stack, array, read_json, write_json, compare, points, relative_rotation
from references import manual, metrics
from fetch_data import manifest, file_ok
from run_experiment import CONFIG, protocol_signature
from simulate import native_file, perturbation


def save_rows(path,rows):
    if not rows:
        return
    cols=list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=cols)
        w.writeheader()
        for row in rows:
            w.writerow({k:round(float(v),6) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})


def stat(values):
    a=np.array(values,dtype=float)
    if len(a)==0 or not np.isfinite(a).all():
        raise ValueError("Cannot summarize empty or non-finite data")
    boots=np.random.default_rng(1332).choice(a,size=(10000,len(a)),replace=True)
    ci=np.percentile(np.median(boots,axis=1),[2.5,97.5])
    return {"median":float(np.median(a)),"mean":float(np.mean(a)),
            "q25":float(np.percentile(a,25)),"q75":float(np.percentile(a,75)),
            "p90":float(np.percentile(a,90)),"max":float(np.max(a)),
            "median_ci95":[float(x) for x in ci]}


def passes(x):
    g=CONFIG["joint_thresholds"]
    return bool(x["angle_deg"]<=g["angle_deg"] and x["normal_offset_mm"]<=g["normal_offset_mm"])


def summary(rows):
    out={}
    for comp in sorted(set(r["comparison"] for r in rows)):
        group=[r for r in rows if r["comparison"]==comp]
        assert len(group)==len(set(r["subject"] for r in group))
        entry={"n":len(group),"joint_pass":sum(passes(x) for x in group)}
        for col in ("angle_deg","center_mm","normal_offset_mm","layer_rms_mm","corner_rms_mm",
                    "rotation_deg","acpc_mid_mm","anchor_plane_mae_mm","ac_deg","ac_tre","pc_tre",
                    "tre32_mean","tre32_med","image_ncc"):
            if col in group[0]:
                entry[col]=stat([r[col] for r in group])
        if "review" in group[0]:
            entry["review_count"]=sum(int(r["review"]) for r in group)
        out[comp]=entry
    return out


def image_ncc(path1,path2):
    a,b=(np.asarray(nib.load(f).dataobj,dtype=np.float32) for f in (path1,path2))
    if a.shape!=b.shape:raise ValueError("Unmatched grids")
    # Relative image appearance only. No spatial registration or padding-based score.
    threshold=.12*np.percentile(np.maximum(a,b),97.5)
    mask=(a>threshold)|(b>threshold)
    return float(np.corrcoef(a[mask],b[mask])[0,1])


def verified_data(s,checks):
    for suffix in ["_T1w.nii.gz","_afids.fcsv"]:
        name=s+suffix
        meta=checks[name]
        if not file_ok(DATA/"ds004470"/name,meta["size"],meta["md5"]):
            raise ValueError("Cannot evaluate unverified "+name)
    img=nib.load(native_file(s))
    sc,qc=int(img.header["sform_code"]),int(img.header["qform_code"])
    gap=float(np.abs(img.get_sform()-img.get_qform()).max())
    if sc!=1 or gap>0.01 or max(img.header.get_zooms())>=1.:
        raise ValueError("Check the source coordinate system "+s)
    return {"subject":s,"split":"development" if s in CONFIG["development"] else "held_out",
            "shape":"x".join(map(str,img.shape)),
            "spacing_mm":"x".join("%.6f"%v for v in img.header.get_zooms()),
            "sform_code":sc,"qform_code":qc,"q_s_difference":gap,
            "origin_x":img.affine[0,3],"origin_y":img.affine[1,3],"origin_z":img.affine[2,3],
            "source_key":checks[s+"_T1w.nii.gz"]["key"],"md5":checks[s+"_T1w.nii.gz"]["md5"],
            "afids_md5":checks[s+"_afids.fcsv"]["md5"]}


def evaluate(base,subjects,allow_subset=False):
    signature=protocol_signature()
    plans={name:Stack.from_plan(read_json(ROOT/"plans"/(name+".json")))
           for name in [CONFIG["primary_plan"],*CONFIG["secondary_plans"]]}
    atlas=plans[CONFIG["primary_plan"]]
    rows,stability,secondary,audit=[],[],[],[]
    verified={x["name"]:x for x in manifest()}
    development=[verified_data(s,verified) for s in CONFIG["development"]]
    heldout=[]
    detail=[]
    for subject in subjects:
        if allow_subset and not all((base/subject/f"pose-{t}"/"complete.json").is_file() for t in (0,1,2)):
            continue
        audit.append(verified_data(subject,verified))
        heldout.append(subject)
        stored={}
        for trial in [0,1,2]:
            folder=base/subject/f"pose-{trial}"
            stamp=read_json(folder/"complete.json")
            if stamp["fingerprint"]!=signature or stamp["subject"]!=subject or stamp["trial"]!=trial:
                raise ValueError("Different protocol versions or misfiled data at "+str(folder))
            truth=read_json(folder/"simulator/truth.json")
            M=array(truth["scanner_from_native"])
            assert np.allclose(M,perturbation(subject,trial),atol=2.e-8)
            actual,R=manual(subject,M)
            models={m:read_json(folder/m/"registration.json") for m in ("A","B","C")}
            transforms={m:array(d["scanner_from_atlas"]) for m,d in models.items()}
            transforms.update({"manual":R,"identity":np.eye(4)})
            prescribed={k:atlas.transform(v) for k,v in transforms.items()}
            for name,d in models.items():
                saved=read_json(folder/name/"plan.json")
                np.testing.assert_allclose(array([v["centerRAS"] for v in saved["slices"]]),
                    prescribed[name].centers(),atol=1.e-5)
                np.testing.assert_allclose(array(d["atlas_from_scanner"])@transforms[name],np.eye(4),atol=1.e-6)
            stored[trial]=transforms
            header={"subject":subject,"trial":trial,"shift_mm":np.linalg.norm(M[:3,3]),
                    "motion_deg":relative_rotation(M,np.eye(4))}
            # Manual refers to an AC-PC frame derived from the held-out labels,
            # never to a radiographer's independently prescribed stack.
            for left,right in (("A","B"),("A","manual"),("B","manual"),("C","manual"),("C","B"),("identity","manual")):
                pair=left+"_vs_"+right
                entry={**header,"comparison":pair,**compare(prescribed[left],prescribed[right])}
                if right=="manual":
                    entry.update(metrics(transforms[left],actual,R))
                else:
                    entry["rotation_deg"]=relative_rotation(transforms[left],transforms[right])
                    if trial==1 and stamp["acquired"]:
                        entry["image_ncc"]=image_ncc(folder/left/"stack.nii.gz",folder/right/"stack.nii.gz")
                if left in models:
                    qc=models[left]["diagnostics"]
                    entry.update({"similarity":qc["score"],"multistart_deg":qc["multistart_deg"]})
                    if "review" in qc:
                        entry.update({"review":qc["review"],"review_flags":" ".join(qc["flags"])})
                entry["joint_pass"]=passes(entry)
                rows.append(entry)
            if trial==1:
                for name,plan in plans.items():
                    secondary.append({**header,"protocol":name,"comparison":"A_vs_B",
                                      **compare(plan.transform(transforms["A"]),plan.transform(transforms["B"]))})
            if trial in (1,2):
                for method in ("A","B","C","identity"):
                    expected=M@stored[0][method]
                    obs=transforms[method]
                    stability.append({**header,"comparison":method,
                                      "rotation_deg":relative_rotation(expected,obs),
                                      **compare(atlas.transform(obs),atlas.transform(expected))})
            detail.append({"subject":subject,"trial":trial,"scanner_from_native":M,
                           "scanner_from_atlas":transforms,
                           "landmarks":{"AC":actual[0],"PC":actual[1]},
                           "quality":{k:d["diagnostics"] for k,d in models.items()}})
        print("scored",subject,flush=True)

    primary=[x for x in rows if x["trial"]==1]
    if not primary:
        raise ValueError("No complete subjects")
    per_person=[]
    for row in stability:
        if row["trial"]!=1:continue
        second=next(r for r in stability if r["trial"]==2 and r["subject"]==row["subject"]
                    and r["comparison"]==row["comparison"])
        out={k:row[k] for k in ("subject","comparison")}
        for key in ["angle_deg","normal_offset_mm","center_mm","rotation_deg","layer_rms_mm","corner_rms_mm"]:
            out[key]=(row[key]+second[key])/2
        per_person.append(out)
    rec={"protocol":CONFIG,"tested":heldout,"missing":[x for x in subjects if x not in heldout],
         "primary":summary(primary),"stability":summary(per_person),
         "secondary":{k:summary([x for x in secondary if x["protocol"]==k])["A_vs_B"] for k in plans}}
    folder=base/("subset" if allow_subset else "evaluation")
    folder.mkdir(exist_ok=True)
    for name,table in [("paired",primary),("all-poses",rows),("stability",stability),
                       ("by-protocol",secondary),("dataset",development+audit)]:
        save_rows(folder/(name+".csv"),table)
    write_json(folder/"summary.json",rec)
    write_json(folder/"detail.json",detail)
    print(len(heldout),"subjects. Median angle/center/normal offset (deg,mm,mm), paired pass:")
    for key,vals in rec["primary"].items():
        print(key,[round(vals[k]["median"],3) for k in ("angle_deg","center_mm","normal_offset_mm")],vals["joint_pass"])
    return rec


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--base",type=Path,default=ROOT/"results/held_out")
    parser.add_argument("--available",action="store_true")
    args=parser.parse_args()
    evaluate(args.base,CONFIG["held_out"],args.available)

