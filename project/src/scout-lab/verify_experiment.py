"""End-to-end checks of saved physical geometry, isolation, paired metrics and viewer data."""
import csv
import sys
import numpy as np
import nibabel as nib
from geometry import ROOT, ATLAS, DATA, Stack, array, read_json, write_json, points, relative_rotation
from estimator import load_scout
from infer import solve
from fetch_data import digest
from pack_scout import pack
from run_experiment import CONFIG, PRIMARY, protocol_signature
from evaluate import stat
from simulate import NAMES, native_file

BASE=ROOT/"results/held_out"
EXTRA=ROOT/"results/translation_only"
OUT=BASE/"evaluation"


def records(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def verify():
    fitted=read_json(ROOT/"models/model.json")
    assert [r["id"] for r in fitted["training"]]==CONFIG["development"]
    assert set(CONFIG["development"]).isdisjoint(CONFIG["held_out"])
    assert fitted["mean_sha256"]==digest(ROOT/"models/control_mean.nii.gz")
    for row in fitted["training"]:
        assert row["t1"]==digest(native_file(row["id"]))
        assert row["afids"]==digest(DATA/"ds004470"/(row["id"]+"_afids.fcsv"))
    assert read_json(BASE/"protocol-lock.json")==protocol_signature()
    assert read_json(OUT/"summary.json")["missing"]==[]
    header=records(OUT/"dataset.csv")
    assert {r["subject"] for r in header}==set(CONFIG["development"]+CONFIG["held_out"])
    counts={"participants":len(header),"held_out":len(CONFIG["held_out"]),"poses":0,"scouts":0,
            "matrices":0,"stacks":0,"layers":0}
    errors=[]
    for s in CONFIG["held_out"]:
        cases=[BASE/s/f"pose-{j}" for j in [0,1,2]]+[EXTRA/s]
        for t,folder in enumerate(cases):
            truth=read_json(folder/"simulator/truth.json")
            motion=array(truth["scanner_from_native"])
            ni=nib.load(native_file(s))
            assert ni.shape==(224,342,342) and max(ni.header.get_zooms())<1
            np.testing.assert_allclose(motion@ni.affine,truth["native_voxel_to_scanner"],atol=1.e-5)
            assert np.linalg.norm(motion[:3,3])<.95
            if t==3:
                np.testing.assert_array_equal(motion[:3,:3],np.eye(3))
                np.testing.assert_allclose(motion[:3,3],array(read_json(cases[1]/"simulator/truth.json")["scanner_from_native"])[:3,3])
            counts["poses"]+=1
            images,mats=load_scout(folder/"scouts/scout.npz")
            for k,name in enumerate(NAMES):
                file=nib.load(folder/"scouts"/(name+".nii.gz"))
                np.testing.assert_array_equal(np.asarray(file.dataobj)[:,:,0].T,images[k])
                np.testing.assert_allclose(file.affine,mats[k],atol=1.e-6)
                np.testing.assert_allclose(file.affine@[80,80,0,1],[0,0,0,1])
                counts["scouts"]+=1
            for k in "ABC":
                m=read_json(folder/k/"registration.json")
                inv=array(m["scanner_from_atlas"])
                np.testing.assert_allclose(inv@array(m["atlas_from_scanner"]),np.eye(4),atol=1.e-6)
                plan=read_json(folder/k/"plan.json")
                p=Stack.from_plan(read_json(PRIMARY)).transform(inv)
                dims,aff=p.pixel_grid()
                np.testing.assert_allclose(aff,array(plan["voxelColumnRowLayerToScannerRAS"]),atol=1.e-5)
                np.testing.assert_allclose(p.centers(),array([r["centerRAS"] for r in plan["slices"]]),atol=1.e-5)
                counts["matrices"]+=1
                if t not in [1,3]:continue
                scan=nib.load(folder/k/"stack.nii.gz")
                assert scan.header.get_xyzt_units()[0]=="mm" and scan.shape==dims
                assert int(scan.header["sform_code"])==1
                np.testing.assert_allclose(scan.affine,aff,atol=2.e-5)
                pixel_centers=np.array([[(dims[0]-1)/2,(dims[1]-1)/2,j] for j in range(dims[2])])
                errors.extend(np.linalg.norm(points(scan.affine,pixel_centers)-p.centers(),axis=1))
                counts["layers"]+=dims[2]
                counts["stacks"]+=1
    assert counts["stacks"]==len(CONFIG["held_out"])*6
    max_error=float(max(errors))
    assert max_error<.0001
    # Copy the three single-slice files into an inference-only packet, without the simulator object.
    default=CONFIG["held_out"][0]
    first=BASE/default/"pose-1"
    source=first/"scouts"
    packet=ROOT/"work/only-three.npz"
    pack([source/(k+".nii.gz") for k in NAMES],packet)
    a=solve(packet)
    estimated=array(a["scanner_from_atlas"])
    isolated=max(abs(estimated-array(read_json(first/"A/registration.json")["scanner_from_atlas"])).flat)
    assert isolated<.00001
    viewer=read_json(ROOT/"work/viewer-full.json")
    assert viewer["subjects"]==counts["held_out"] and viewer["layers"]==counts["layers"]
    assert viewer["geometries"]==counts["matrices"] and viewer["stacks"]==counts["stacks"]
    assert viewer["rms"]<.05
    app=nib.load(ROOT/"work/verified-viewer.nii")
    np.testing.assert_allclose(app.affine,nib.load(first/"A/stack.nii.gz").affine,atol=2.e-5)
    assert app.shape==(220,220,33)
    extra={"version":sys.version.split()[0],"counts":counts,"max_affine_vs_layer_mm":max_error,
           "isolated_three_file_max_matrix_entry_delta":float(isolated),"browser_vs_python":viewer}
    example=ROOT/"results/example"
    if (example/"complete.json").exists() and read_json(example/"complete.json")["subject"]==default:
        reg={}
        for k in "ABC":
            x,y=[array(read_json(b/k/"registration.json")["scanner_from_atlas"]) for b in [first,example]]
            reg[k]={"rotation_deg":relative_rotation(x,y),"translation_mm":float(np.linalg.norm(x[:3,3]-y[:3,3]))}
        extra["example_rerun_vs_batch"]=reg
    write_json(OUT/"verification.json",extra)
    print(counts,"max layer error",round(max_error,8))
    return extra


def paired():
    # Secondary, exploratory paired analysis. Each paired sample is one held-out person.
    rows=records(OUT/"paired.csv")
    table={(r["subject"],r["comparison"]):r for r in rows}
    contrast={}
    for metric in ("angle_deg","normal_offset_mm","center_mm","corner_rms_mm","tre32_mean","anchor_plane_mae_mm"):
        v=np.array([float(table[s,"A_vs_manual"][metric])-float(table[s,"C_vs_manual"][metric])
                    for s in CONFIG["held_out"]])
        contrast[metric]={**stat(v),"lower_under_C":int((v>0).sum()),"n":len(v)}
    qc={}
    for m in "AC":
        f=[r for r in rows if r["comparison"]==m+"_vs_manual"]
        qc[m]={"review":[r["subject"] for r in f if r["review"]=="True"],
               "failed":[r["subject"] for r in f if r["joint_pass"]=="False"],
               "unflagged_misses":[r["subject"] for r in f if r["review"]=="False" and r["joint_pass"]=="False"]}
    write_json(OUT/"paired-analysis.json",{"note":"Exploratory paired A minus C. Positive means lower absolute error under C.",
                                         "A_minus_C":contrast,"qc_against_derived_frame":qc})


if __name__=="__main__":
    verify()
    paired()

