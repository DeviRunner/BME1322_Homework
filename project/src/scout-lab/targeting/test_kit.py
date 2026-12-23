"""Run this module from the full workspace after packaging. The extracted kit
must work with a single T1 and no participant label maps, T2 sources or article files.
"""
import sys,subprocess,tempfile
from zipfile import ZipFile
from pathlib import Path
from .package_demo import TARGET,HERE
from fetch_data import digest
from geometry import read_json

TEST=r"""
from pathlib import Path
import nibabel as nib
import numpy as np
from geometry import ROOT,read_json
from targeting.run import ALLOWED,simulate
from targeting.live import create
from targeting import HERE
assert ROOT==Path.cwd() and ALLOWED==("chu-12",)
assert len([p for p in (HERE/"data").rglob("*") if p.is_file()])==1
dest=ROOT/"test_demo"
text=read_json(HERE/"studies.json")[0]["title"]
a=simulate(text,subject="chu-12",output=dest)
ex=ROOT.parent/"example/chu-12"
r=read_json(ex/"prediction.json")
for k in ("base","strict","local"):
    q=a[k]["plan"];p=r[k]["plan"]
    assert q["preview"]==p["preview"] and q["count"]==p["count"]
    np.testing.assert_allclose([v["centerRAS"] for v in q["slices"]],[v["centerRAS"] for v in p["slices"]],atol=1e-7)
    if k!="strict":
        name=k+"_T1.nii.gz"
        np.testing.assert_array_equal(np.asarray(nib.load(ex/name).dataobj),np.asarray(nib.load(dest/name).dataobj))
print("OK: isolated single-input replay, all slice centers, both T1 stacks exactly reproduced.")
"""
def run():
    with tempfile.TemporaryDirectory(dir=HERE/"work") as temp:
        dest=Path(temp)
        with ZipFile(TARGET) as z:
            for path in z.namelist():
                assert (dest/path).resolve().is_relative_to(dest.resolve())
            z.extractall(dest)
        root=dest/"Atlas-MRI"
        for line in (root/"SHA256SUMS.txt").read_text(encoding="utf8").splitlines():
            expected,rel=line.split("  ",1)
            assert expected==digest(root/rel)
        for key,value in read_json(root/"records/target_v1/freeze.json").items():
            assert digest(root/key)==value
        subprocess.run([sys.executable,"-X","utf8","-c",TEST],cwd=root/"scout-lab",check=True,timeout=120)
if __name__=="__main__":run()
