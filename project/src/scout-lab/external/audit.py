"""Check that the saved C/B appearance can be built from 12 development cases alone."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
from pathlib import Path
import sys
import numpy as np
import nibabel as nib
from fetch import HERE, CATALOG, ids
from geometry import ROOT, DATA, ATLAS, read_json, write_json
from train_control import fit, DEV
from run_experiment import protocol_signature, CONFIG
from simulate import native_file
from fetch_data import digest

OUTPUT=HERE/"results"
WORK=HERE/"work"
LOCK=HERE/"frozen.json"


def signatures():
    return {"source":protocol_signature(),
        "model":digest(ROOT/"models/control_mean.nii.gz"),
        "atlas":digest(ATLAS/"T1w.nii.gz"),
        "reference_anchors":digest(ATLAS/"afids.fcsv"),
        "external_plan":digest(HERE/"protocol.json"),"external_catalog":digest(CATALOG),
        "external_ids":ids()}


def freeze():
    current=signatures()
    if LOCK.exists() and read_json(LOCK)!=current:
        raise ValueError("Files changed since the cross-cohort analysis was specified")
    if not LOCK.exists():
        write_json(LOCK,current)
    return current


def check_split():
    frozen=freeze()
    model=read_json(ROOT/"models/model.json")
    trained=[v["id"] for v in model["training"]]
    testing=CONFIG["held_out"]
    assert trained==list(DEV)==CONFIG["development"]
    assert testing==model["evaluation_exclusions"]
    assert not set(trained).intersection(testing)
    assert len(trained)==len(set(trained))==12 and len(testing)==len(set(testing))==20
    hashes={s:digest(native_file(s)) for s in trained+testing}
    assert len(set(hashes.values()))==len(hashes)
    for v in model["training"]:
        assert hashes[v["id"]]==v["t1"]
        assert digest(DATA/"ds004470"/(v["id"]+"_afids.fcsv"))==v["afids"]
    assert model["mean_sha256"]==frozen["model"]
    packets=0
    for s in testing:
        for j in range(3):
            d=ROOT/"results/held_out"/s/f"pose-{j}"
            assert read_json(d/"complete.json")["fingerprint"]==frozen["source"]
            with np.load(d/"scouts/scout.npz",allow_pickle=False) as z:
                assert sorted(z.files)==["images","pixel_to_scanner"]
                assert z["images"].shape==(3,161,161) and z["pixel_to_scanner"].shape==(3,4,4)
            packets+=1
    return {"train":trained,"test":testing,"subject_id_intersection":sorted(set(trained)&set(testing)),
        "n_unique_source_file_hashes":len(set(hashes.values())),"sha256_by_subject":hashes,
        "checked_packets_and_protocol_fingerprints":packets,"model_sha256":frozen["model"]}


def refit():
    results=check_split()
    path=WORK/"reproduction"
    path.mkdir(exist_ok=True,parents=True)
    # fit() restricts its arguments to the declared 12 development IDs.
    mean=fit(path,names=tuple(results["train"]))
    original=nib.load(ROOT/"models/control_mean.nii.gz")
    check=nib.load(path/"control_mean.nii.gz")
    np.testing.assert_array_equal(check.affine,original.affine)
    diff=np.abs(np.asarray(original.dataobj)-np.asarray(check.dataobj))
    audit={"max_voxel_error":float(diff.max()),"voxel_count":int(diff.size),
        "different_voxel_count":int(np.count_nonzero(diff)),
        "same_compressed_sha256":digest(path/"control_mean.nii.gz")==results["model_sha256"]}
    assert np.allclose(diff,0,atol=1.e-6)
    results["reconstruction_from_development_only"]=audit
    write_json(OUTPUT/"split-audit.json",results)
    print(audit)


if __name__=="__main__":refit()

