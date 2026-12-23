"""Exploratory case-deletion sensitivity, not nested cross-validation or a new test sample.

Rebuild the development appearance omitting one of its twelve people each time.
Every resulting fixed template is applied to the same untouched internal test scouts.
No case-specific selection is performed. Outcomes are disclosed for every deletion.
"""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import importlib.util
import numpy as np
import nibabel as nib
from scipy.ndimage import gaussian_filter
from fetch import HERE
from audit import OUTPUT,WORK,freeze
from geometry import ROOT,ATLAS,read_json,write_json,compare,array,relative_rotation
from train_control import aligned,DEV
from simulate import perturbation
from references import manual
from evaluate import passes,save_rows,stat
from predict import PLAN,CFG,SPLIT
from fetch_data import digest
import estimator as original


def solver(avg):
    # Same original optimizer. Spatial support in C depends only on coordinates.
    spec=importlib.util.spec_from_file_location("deletion_estimator",ROOT/"estimator.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    image,origin=original.atlas_images()
    blend=.75*avg+.25*image
    grid=np.ogrid[:182,:218,:182]
    weights=np.exp(-.5*sum(((x+o-c)/r)**2 for x,o,c,r in zip(grid,origin,[0.,-16.,-2.],[35.,48.,30.]))).astype("float32")
    weights+=.035
    @lru_cache(maxsize=3)
    def ref(sigma,model):
        return gaussian_filter(blend,sigma),weights,origin
    mod.references=ref
    for sigma in original.SCALES:
        ref(sigma,"calibrated")
    return mod


def sample_stack():
    ref=nib.load(ATLAS/"T1w.nii.gz")
    # train_control.aligned divides by a float64 percentile. Preserve this
    # precision until serialization, as in the original training run.
    stack=np.empty((len(DEV),*ref.shape),np.float64)
    for j,s in enumerate(DEV):
        stack[j]=aligned(s,ref.affine,ref.shape)
    return stack


def template(a):
    # Same trimmed mean and smoothing as train_control.fit.
    avg=(a.sum(0)-a.max(0)-a.min(0))/(len(a)-2)
    return gaussian_filter(avg,.45).astype(np.float32)


def predict_deletions(jobs):
    files=WORK/"jackknife"
    files.mkdir(exist_ok=True,parents=True)
    header={"experiment":digest(HERE/"frozen.json"),"script":digest(HERE/"template_stability.py")}
    packets={s:original.load_scout(ROOT/"results/held_out"/s/"pose-1/scouts/scout.npz") for s in SPLIT["test"]}
    cache=None
    result={}
    for j,s in enumerate(DEV):
        path=files/(s+".json")
        if path.exists() and read_json(path)["lock"]==header:
            result[s]=read_json(path)["predictions"]
            continue
        if cache is None:
            cache=sample_stack()
            full=template(cache)
            np.testing.assert_array_equal(full,np.asanyarray(nib.load(ROOT/"models/control_mean.nii.gz").dataobj))
            test=solver(full)
            for sigma in original.SCALES:
                a=test.references(sigma,"calibrated")
                b=original.references(sigma,"calibrated")
                for x,y in zip(a,b):np.testing.assert_array_equal(x,y)
            del full,test
        fold=template(np.delete(cache,j,axis=0))
        fit=solver(fold)
        def predict_one(t):
            T,_=fit.estimate(*packets[t],model="calibrated")
            return t,np.linalg.inv(T)
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            result[s]=dict(pool.map(predict_one,SPLIT["test"]))
        fit.references.cache_clear()
        del fit,fold
        write_json(path,{"lock":header,"excluded":s,"predictions":result[s]})
        print("omitted",s,"predicted",len(result[s]),flush=True)
    return result


def evaluate_deletions(result):
    rows=[]
    for t in SPLIT["test"]:
        base=array(read_json(OUTPUT/"predictions/original"/(t+".json"))["models"]["C"]["scanner_from_atlas"])
        benchmark=PLAN.transform(base)
        _,R=manual(t,perturbation(t,1,CFG["seed"]))
        reference=PLAN.transform(R)
        first_ok=passes(compare(benchmark,reference))
        for s in DEV:
            moved=array(result[s][t])
            diff=compare(PLAN.transform(moved),benchmark)
            error=compare(PLAN.transform(moved),reference)
            rows.append({"subject":t,"omitted":s,"same_pass_result":first_ok==passes(error),
              "original_pass":first_ok,"pass":passes(error),
              "angle_change_deg":diff["angle_deg"],"normal_change_mm":diff["normal_offset_mm"],
              "center_change_mm":diff["center_mm"],"rotation_change_deg":relative_rotation(moved,base),
              "angle_to_manual_deg":error["angle_deg"],"normal_to_manual_mm":error["normal_offset_mm"]})
    folds=[]
    for s in DEV:
        x=[r for r in rows if r["omitted"]==s]
        folds.append({"omitted":s,"n":len(x),"n_pass":sum(r["pass"] for r in x),
          "changed_subjects":" ".join(r["subject"] for r in x if not r["same_pass_result"]),
          "median_center_change_mm":np.median([r["center_change_mm"] for r in x]),
          "median_normal_angle_change_deg":np.median([r["angle_change_deg"] for r in x])})
    subject_rows=[]
    for t in SPLIT["test"]:
        group=[r for r in rows if r["subject"]==t]
        one={"subject":t,"original_pass":group[0]["original_pass"],"num_omissions":len(group),
             "num_pass":sum(r["pass"] for r in group),"pass_result_changed":any(not r["same_pass_result"] for r in group)}
        for k in ["angle_change_deg","normal_change_mm","center_change_mm","rotation_change_deg"]:
            one["max_"+k]=max(r[k] for r in group)
            one["median_"+k]=np.median([r[k] for r in group])
        subject_rows.append(one)
    totals=[r["n_pass"] for r in folds]
    summary={"n_source_developers":len(DEV),"n_subjects":len(SPLIT["test"]),
       "min_passes":min(totals),"max_passes":max(totals),"fold_counts":totals,
       "changed":[r["subject"] for r in subject_rows if r["pass_result_changed"]]}
    for k in ("max_angle_change_deg","max_normal_change_mm","max_center_change_mm","median_center_change_mm"):
        summary[k]=stat([r[k] for r in subject_rows])
    save_rows(OUTPUT/"template-omissions.csv",rows)
    save_rows(OUTPUT/"template-folds.csv",folds)
    save_rows(OUTPUT/"template-subjects.csv",subject_rows)
    write_json(OUTPUT/"template-stability.json",summary)
    print("pass counts",totals,"changed",summary["changed"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--jobs",type=int,default=2)
    args=parser.parse_args()
    freeze()
    evaluate_deletions(predict_deletions(args.jobs))

