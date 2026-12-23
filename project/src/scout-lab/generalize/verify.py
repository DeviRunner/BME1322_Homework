"""Verify the deliverable without network access. Use --full in the training workspace."""
import argparse,csv,io
from pathlib import Path
import numpy as np
from scipy.stats import binomtest
from geometry import Stack,points,require_rigid,write_json,array
from . import HERE,ROOT,ART,OUT,WORK
from .collect import sha,read
from .infer import verified

def local_checks():
    assert verified()=="R"
    base=read(ROOT/"external/frozen.json")
    assert sha(ROOT/"models/control_mean.nii.gz")==base["model"]
    assert all(sha(ROOT/k)==s for k,s in base["source"].items())
    fit=read(ART/"training.json")
    lock=read(HERE/"frozen.json")
    cohort=read(HERE/"cohort.json")
    assert sha(HERE/"cohort.json")==fit["cohort"]
    for k,h in fit["artifacts"].items():assert sha(ART/(k+".nii.gz"))==h
    for name in ("fit","engine","teacher","develop","study","evaluation","predict","cohort","sampling","collect"):
        assert sha(HERE/(name+".py"))==lock["sources"]["generalize/"+name+".py"]
    splits=[set(cohort['splits'][k]) for k in ("train","valid","test")]
    assert [len(t) for t in splits]==[108,26,26]
    assert len(set.union(*splits))==len({x["sha"] for x in cohort["records"]})==160
    used=[k for row in fit["sites"] for k in row["ids"]]
    assert len(set(used))==len(used)==92 and set(used)<=splits[0]
    assert [r["n"] for r in fit["sites"]]==[12,23,11,23,23]
    assert all(v["weight"]==.2 for v in fit["sites"])
    summary=read(OUT/"summary.json")
    assert summary["freeze"]==sha(HERE/"frozen.json") and summary["replay_matrix_max"]<1.e-6
    raw=list(csv.DictReader((OUT/"alignment.csv").open(encoding="utf-8-sig")))
    assert len(raw)==318 and len({r["id"] for r in raw})==86
    pairs={}
    for site in ("LHSCPD","SNSX","IXI_UCLA"):
        rows=[z for z in raw if (z["site"]==site if site!="IXI_UCLA" else z["reference"]=="MNI-3D-MI")]
        stats=summary[site]
        for m in ("C","C2","C2-T"):
            w=[v for v in rows if v["model"]==m]
            passed={v["id"] for v in w if v["valid"]=="1" and float(v["angle_deg"])<=5. and float(v["normal_offset_mm"])<=3.}
            assert len(w)==stats[m]["n"] and len(passed)==stats[m]["passed"]
            assert passed=={v["id"] for v in w if int(v['joint'])}
            assert not {v["id"] for v in w}.intersection(used)
            for key in ("angle_deg","normal_offset_mm","center_mm"):
                a=[float(v[key]) for v in w if v["valid"]=="1"]
                np.testing.assert_allclose(np.median(a),stats[m][key]["median"],atol=1.e-8)
            pairs[m]=passed
        plus,minus=pairs["C2"]-pairs["C"],pairs["C"]-pairs["C2"]
        exact=binomtest(len(plus),len(plus)+len(minus)).pvalue if plus or minus else 1.
        assert exact==stats["joint"]["exact_p"] and sorted(plus)==stats["joint"]["gained"] and sorted(minus)==stats["joint"]["lost"]
    r=read(OUT/"real_scout.json")
    assert r["check"]["same_frame"] and r["check"]["single_T1_plane_correlation"]>.9999
    example=HERE/"example/prisma3T"
    saved=read(example/"predictions.json")
    D=require_rigid(r["DICOM_RAS_from_local_RAS"])
    with np.load(example/"scout.npz",allow_pickle=False) as packet:
        assert set(packet.files)=={"images","pixel_to_scanner"}
        np.testing.assert_allclose(packet["pixel_to_scanner"]@array([80,80,0,1]),np.tile([0,0,0,1],(3,1)))
    for m in ("C","C2"):
        q=saved[m]
        np.testing.assert_allclose(D@require_rigid(q['scanner_from_atlas']),q["DICOM_RAS_from_atlas"],atol=1e-6)
        plan=Stack.from_plan(read(ROOT/"plans/whole-acpc.json")).transform(q["scanner_from_atlas"])
        old=read(example/(m+"_plan.json"))
        assert old["simulationOnly"] and old["space"]=="virtual-scanner"
        np.testing.assert_allclose(plan.centers(),[z["centerRAS"] for z in old["slices"]],atol=1.e-6)
    print("PASS: original C, new C2 weights, 160 split, 92 used, 86 aggregate rows, exact paired tests and real scout geometry")
    return dict(legacy_C_unchanged=True,training=92,valid=26,new_test=26,manual=60,full_csv_recomputed=True,original_C_replay_max=summary["replay_matrix_max"])
def full_checks():
    from .study import verify,packets,DONE,stored
    from .single import check as single_check
    from .real_predict import check as real_check
    from .cohort import audit
    from .gallery import FOLDER,PLAN
    from estimator import load_scout
    verify()
    single_check()
    assert real_check()
    db=audit()
    assert db["protected"]==85 and not db["sha256_overlap"]
    count=0
    for site,k,j,file in packets():
        a,b=load_scout(file)
        assert a.shape==(3,161,161) and b.shape==(3,4,4)
        x=read(stored(site,k,j))
        for tag,r in x["models"].items():
            if "error" in r:
                assert k=="sub-124"
                continue
            F=require_rigid(r["scanner_from_atlas"])
            G=require_rigid(r["atlas_from_scanner"])
            np.testing.assert_allclose(F@G,np.eye(4),atol=1.e-6)
            count+=1
    assert count==480
    f=read(FOLDER/"manifest.json")
    assert len(f["files"])==86 and f["input"]==sha(DONE)
    for k,h in f["files"].items():
        p=FOLDER/(k+".json")
        assert sha(p)==h
        ex=read(p)
        assert len(ex["scouts"])==3
        for key,t in ex["stacks"].items():
            assert len(t["scans"])==3 and all(u.startswith("data:image/webp;base64,") for u in t["scans"])
            if key=="Ref":continue
            M=read(stored(ex["site"],k,1))["models"]["C" if key=="C" else "R"]["scanner_from_atlas"]
            nom=PLAN.transform(M)
            np.testing.assert_allclose(t["center"],nom.center,atol=2.e-6)
            np.testing.assert_allclose(t["n"],nom.n,atol=2.e-6)
    print("PASS: all primary and supplementary commitments, valid 6-DoF inverses, case gallery, original files and test exclusion")
    return dict(packets=161,valid_transforms=count,expected_failures=3,gallery=86,real_cases=1,duplicate_file_hashes=0,
                real_sealed=True,matched_control_sealed=True,protected=85)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--full",action="store_true");a=p.parse_args()
    info=local_checks()
    if a.full:
        info.update(full_checks())
        write_json(OUT/"verification.json",info)
