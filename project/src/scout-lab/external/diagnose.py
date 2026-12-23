"""Post-scoring diagnostic. No optimizer, no updates to predictions, models or QC rules."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
import csv
from collections import Counter
import numpy as np
from scipy.spatial.transform import Rotation
from fetch import DATA
from audit import OUTPUT, WORK, freeze
from geometry import ROOT, points, read_json, write_json
from evaluate import save_rows
from references import acpc_transform, landmarks
from predict import prediction_file, MODELS
from estimator import Similarity, load_scout, SCALES, MID, AXIS_SCALE, matrix
from fetch_data import digest


def score_at(objective,scanner_from_atlas):
    # Here the parameterization origin is zero. No search takes place.
    m=np.linalg.inv(scanner_from_atlas)
    rot=Rotation.from_matrix(m[:3,:3]).as_euler("xyz")
    q=np.r_[m[:3,3]-MID,rot*AXIS_SCALE]
    np.testing.assert_allclose(matrix(q,np.zeros(3)),m,atol=1.e-6)
    return float(np.mean(objective.evaluate(q,detail=True)))


def diagnose(cohort):
    summary=read_json(OUTPUT/(cohort+".json"))
    with (OUTPUT/(cohort+".csv")).open(encoding="utf-8-sig",newline="") as f:
        table={(r["subject"],r["method"]):r for r in csv.DictReader(f)}
    out=[]
    for s in summary["participants"]:
        record=read_json(prediction_file(cohort,s))
        if not any(table[s,m]["valid"]=="True" for m in ("A","C")):continue
        source=(ROOT/"results/held_out"/s/"pose-1/scouts" if cohort=="original" else WORK/cohort/s)/"scout.npz"
        assert digest(source)==record["packet_sha256"]
        fid=ROOT/"data/ds004470"/(s+"_afids.fcsv") if cohort=="original" else DATA/"reference"/(s+".fcsv")
        truth=np.array(record["geometry"]["scanner_from_native"])
        ref=acpc_transform(points(truth,landmarks(fid)))
        raw,mats=load_scout(source)
        lo,hi=np.percentile(raw,[12,96])
        images=np.clip((raw-lo)/max(hi-lo,1.e-5),0.,1.08)
        for method in ("A","C"):
            r=table[s,method]
            if r["valid"]!="True":continue
            predicted=record["models"][method]
            obj=Similarity(images,mats,np.zeros(3),SCALES[-1],2,MODELS[method][0])
            planned_score=score_at(obj,np.array(predicted["scanner_from_atlas"]))
            assert abs(planned_score-predicted["diagnostics"]["score"])<1e-5
            reference_score=score_at(obj,ref)
            difference=planned_score-reference_score
            out.append({"cohort":cohort,"subject":s,"method":method,"joint_pass":r["joint_pass"],
                "review":r["review"],"flags":r["flags"],"predicted_similarity":planned_score,
                "reference_similarity":reference_score,"similarity_delta":difference})
    result={}
    for m in ("A","C"):
        valid=[r for r in out if r["method"]==m]
        failures=[r for r in valid if r["joint_pass"]=="False"]
        result[m]={"valid":len(valid),"miss_with_estimate":len(failures),
            "flag_counts_valid_rows":dict(Counter(k for r in valid for k in r["flags"].split())),
            "n_higher_similarity_despite_miss":sum(r["similarity_delta"]>1e-5 for r in failures),
            "n_lower_similarity_in_misses":sum(r["similarity_delta"]< -1e-5 for r in failures),
            "median_wncc_at_reference":float(np.median([r["reference_similarity"] for r in valid])),
            "median_wncc_at_estimate":float(np.median([r["predicted_similarity"] for r in valid]))}
    return out,result


if __name__=="__main__":
    freeze()
    allrows=[];overall={}
    for cohort in ("original","external"):
        rows,results=diagnose(cohort)
        allrows.extend(rows)
        overall[cohort]=results
        print(cohort,results)
    save_rows(OUTPUT/"posthoc-similarity.csv",allrows)
    write_json(OUTPUT/"posthoc-similarity.json",overall)
