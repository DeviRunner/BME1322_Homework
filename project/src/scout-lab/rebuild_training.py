"""Rebuild the CNN train/validation arrays in a new directory using frozen development transforms.

Only local original files with the published training hashes are accepted. No test
images or test labels are loaded. The provided demo weights are never overwritten.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import shutil
import tempfile
import time

for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
import nibabel as nib
from abc_eval import MAN, MODELS, ROOT, HERE, load, save, sha, build, prepare
from abc_eval.motion import count, movement, observe
from geometry import require_rigid


def check_sources(base):
    records = load(MAN / "training_references.json")
    selection = load(MAN / "development.json")
    if len(records) != len(selection) or len(records) != 266:
        raise ValueError("Expected 204 training images and 62 validation images.")
    splits = load(MAN / "subjects.json")["participants"]
    held_out = set(splits["reg"])
    if (set(splits["train"]) & set(splits["valid"]) or
            held_out & (set(splits["train"]) | set(splits["valid"]))):
        raise ValueError("Subject overlap in split manifest")
    missing = []
    for row, ref in zip(selection, records, strict=True):
        part = row["split"]
        if (part not in ("train", "valid") or not row["accepted"]
                or row["id"] not in splits[part] or row["n"] != count(part)
                or any(row[key] != ref[key] for key in ("id", "contrast", "split"))):
            raise ValueError("Development split mismatch")
        image = (base / ref["relative_path"]).resolve()
        if base not in image.parents:
            raise ValueError("Input outside --source-root")
        if not image.is_file():
            missing.append(ref["relative_path"])
        elif sha(image) != ref["sha256"]:
            raise ValueError(f"Unexpected original file hash: {image}")
    if missing:
        raise ValueError(f"{len(missing)} source files missing. First: {missing[0]}. See data.md.")
    print("Verified 266 development images. The 92/26/58 subject splits are disjoint.", flush=True)
    return records, selection


def reproject(job):
    base, ref, folder = job
    image = nib.load(base / ref["relative_path"])
    pixels = np.asanyarray(image.dataobj, dtype=np.float32)
    native = require_rigid(ref["native_from_atlas"])
    mode, subject = ref["split"], ref["id"]
    frames, labels, motions = [], [], []
    for trial in range(1, count(mode) + 1):
        observation = observe(pixels, image.affine, mode, subject, trial)
        motion = movement(mode, subject, trial)
        frames.append(observation["images"])
        labels.append(motion @ native)
        motions.append(motion)
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / "three.npz"
    np.savez(path, images=np.stack(frames), pixel_to_scanner=observation["pixel_to_scanner"],
             scanner_from_atlas=np.stack(labels), motion=np.stack(motions))
    if sha(path) != ref["packet_sha256"]:
        raise ValueError(f"Packet differs from the original training run: {folder.name}. "
                         "Check Python, NumPy, SciPy, NiBabel and the input files.")


def rebuild(base, out, workers, records, selection):
    if out.is_relative_to(ROOT.parent):
        raise ValueError("Choose a new output directory outside src/ for the local training copy.")
    out.mkdir(parents=True, exist_ok=False)
    lab = out / "abc_eval"
    build.PACK = lab / "work/learning"
    build.PACK.mkdir(parents=True)
    meta = load(MODELS / "fit.json")["development"]
    # Reuse the original packing code with isolated temporary and output directories.
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        prepare.DEV = Path(tmp)
        jobs = [(base, ref, prepare.dest(row)) for ref, row in zip(records, selection, strict=True)]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for i, _ in enumerate(pool.map(reproject, jobs), 1):
                if i % 25 == 0 or i == len(jobs):
                    print(f"Verified {i}/{len(jobs)} packets", flush=True)
        for mode in ("train", "valid"):
            fresh = build.pack(selection, mode)
            for key in ("X", "Y", "n", "participants"):
                if fresh[key] != meta[mode][key]:
                    raise ValueError(f"{mode} {key} differs from archived training metadata")
    for name in ("__init__.py", "train.py"):
        shutil.copyfile(HERE / name, lab / name)
    save(lab / "models/fit.json", {"development": meta})
    print(f"All four training-array hashes match. Run python -m abc_eval.train in {out} "
          "using the separate training environment.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT,
                        help="Local scout-lab directory containing the original development files")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--output", type=Path, help="New local directory for the isolated training run")
    args = parser.parse_args()
    start = time.perf_counter()
    try:
        base = args.source_root.resolve(strict=True)
        records, selection = check_sources(base)
        if args.output is not None:
            rebuild(base, args.output.resolve(), args.workers, records, selection)
        print(f"Elapsed {time.perf_counter()-start:.1f} s")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
