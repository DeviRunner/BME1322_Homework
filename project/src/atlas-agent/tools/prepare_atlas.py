"""Recreate atlas-data.js from pinned, co-registered TemplateFlow NIfTIs.

Only needed to rebuild the bundled atlas. Requires Python 3.10+ and NumPy.
"""

import argparse
import base64
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct
from urllib.request import urlopen

import numpy as np

SPACE = "MNI152NLin6Asym"
BASE_URL = f"https://templateflow.s3.amazonaws.com/tpl-{SPACE}/tpl-{SPACE}_"
SHAPE = (182, 218, 182)
ORIGIN = (-91, -126, -72)
SOURCES = {
    "brain": ("res-01_desc-brain_mask.nii.gz", "6d540075dac093fa5070a929dc5ea52795d54cc9ab57fe1272086dc70314b428"),
    "t1": ("res-01_T1w.nii.gz", "f675946c0a077e0682885c3d6085f10acb0dd22b2274a6cbbf04969c08a77258"),
    "sub": ("res-01_atlas-HOSPA_desc-th25_dseg.nii.gz", "4a8c9c8036c10c637d46b2c2a8e63d64c26ccd57e0b8ed236b7f875985981a7e"),
    "ctx": ("res-01_atlas-HOCPA_desc-th25_dseg.nii.gz", "1b4d9cb8b7ae0c9734d01af39a6977aa27c88d6c645d85bcef2fb803734d67c5"),
    "cerebellum": ("res-01_atlas-Diedrichsen2009_dseg.nii.gz", "b8c6e7446fa0c91b2ea3174395d1834845fdbac8e44a21f55a3806c68e39bdc2"),
    "sub.tsv": ("atlas-HOSPA_dseg.tsv", "0503599182be67d206deb8b6c6d3288fa9eecba3e1a158008c649d1836573d25"),
    "ctx.tsv": ("atlas-HOCPA_dseg.tsv", "5419f44f2002f7ecfe6051342cb8080ca3c7590b42cabe9aa69723cbb84596e1"),
    "cerebellum.tsv": ("res-01_atlas-Diedrichsen2009_dseg.tsv", "dc682c847972bd37badaa979526cf22a25bc79cdf50f4f49c107391c517fe7ad"),
}


def fetch(name, cache):
    suffix, expected_hash = SOURCES[name]
    path = cache / (name if name.endswith(".tsv") else name + ".nii.gz")
    if path.is_file():
        data = path.read_bytes()
    else:
        with urlopen(BASE_URL + suffix, timeout=60) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError(f"Unexpected source version for {name}. Check {BASE_URL + suffix}")
    if not path.exists():
        path.write_bytes(data)
    return data


def read_volume(name, cache):
    # These pinned NIfTI-1 files use little endian, unit scaling and an RAS+
    # sform. Reject changes rather than inferring orientation from the filename.
    raw = gzip.decompress(fetch(name, cache))
    dimensions = struct.unpack_from("<4h", raw, 40)
    affine = np.frombuffer(raw, dtype="<f4", count=12, offset=280).reshape(3, 4)
    datatype = struct.unpack_from("<h", raw, 70)[0]
    if (struct.unpack_from("<i", raw)[0] != 348
            or dimensions != (3, *SHAPE)
            or struct.unpack_from("<h", raw, 254)[0] == 0
            or not np.array_equal(affine, np.column_stack((np.eye(3), ORIGIN)))
            or struct.unpack_from("<2f", raw, 112) != (1.0, 0.0)
            or datatype != (4 if name == "t1" else 2)):
        raise ValueError(f"Unexpected grid, scale or data type in {name}")
    offset = int(struct.unpack_from("<f", raw, 108)[0])
    # x is the fastest varying dimension in both NIfTI and the browser.
    return np.frombuffer(raw, dtype="<i2" if name == "t1" else "u1", offset=offset).reshape(SHAPE[::-1])


def pack_brain_envelope(cache, output):
    # Current frames have one LR axis and two directions in the sagittal
    # plane. Per-Z AP limits and the LR interval preserve their true extrema.
    mask = read_volume("brain", cache)
    x = np.flatnonzero(mask.any(axis=(0, 1))) + ORIGIN[0]
    yz = []
    for z, row in enumerate(mask.any(axis=2), ORIGIN[2]):
        y = np.flatnonzero(row) + ORIGIN[1]
        if len(y):
            yz.append([z, int(y[0]), int(y[-1])])
    data = {"sha256": SOURCES["brain"][1], "count": int(np.count_nonzero(mask)),
            "x": [int(x[0]), int(x[-1])], "yz": yz}
    source = ('"use strict";\n'
              '// TemplateFlow tpl-MNI152NLin6Asym_res-01_desc-brain_mask. See tools/prepare_atlas.py.\n'
              'globalThis.BRAIN_ENVELOPE=' + json.dumps(data, separators=(",", ":")) + ';\n')
    output.write_text(source, encoding="utf-8", newline="\n")


def pack(cache, output):
    cache.mkdir(parents=True, exist_ok=True)
    pack_brain_envelope(cache, output.with_name("brain-envelope.js"))
    atlas = {"space": SPACE, "shape": SHAPE, "origin": ORIGIN, "labels": {}, "volumes": {}}
    for key in ("t1", "sub", "ctx", "cerebellum"):
        voxels = read_volume(key, cache)
        if key == "t1":
            # Display window only. No interpolation, flipping or resampling.
            window = (voxels.astype(np.float32) - 1600) * (255 / (9050 - 1600))
            voxels = np.rint(np.clip(window, 0, 255)).astype("u1")
        else:
            lines = fetch(key + ".tsv", cache).decode("utf-8-sig").splitlines()
            table = {int(row["index"]): row["name"].strip() for row in csv.DictReader(lines, delimiter="\t")}
            if set(np.unique(voxels)) != {0, *table}:
                raise ValueError(f"Mismatch between volume and label table in {key}")
            atlas["labels"][key] = table
        compressed = gzip.compress(voxels.tobytes(), compresslevel=8, mtime=0)
        atlas["volumes"][key] = base64.b64encode(compressed).decode("ascii")
        print(f"{key}: {voxels.shape}, {len(compressed):,} bytes compressed")

    source = "// Generated by tools/prepare_atlas.py. See README.md for sources and credits.\n"
    source += "globalThis.ATLAS_DATA = " + json.dumps(atlas, separators=(",", ":")) + ";\n"
    pending = output.with_suffix(".tmp")
    pending.write_text(source, encoding="utf-8", newline="\n")
    pending.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, required=True, help="Download/cache directory")
    args = parser.parse_args()
    pack(args.cache, Path(__file__).resolve().parents[1] / "atlas-data.js")
