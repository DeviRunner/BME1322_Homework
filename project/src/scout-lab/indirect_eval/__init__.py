"""Independent, retrospective target-withholding experiment for Atlas MRI."""
import os
for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"

from pathlib import Path
from datetime import datetime, timezone
from abc_eval import MAN, MODELS, ROOT, sha, load, save, sign, verify_files

HERE = Path(__file__).resolve().parent
ROSTER = MAN/"manual_subjects.json"
LOCK = HERE/"frozen.json"
PLANS = HERE/"plans.json"
WORK = HERE/"work"
PACKETS = WORK/"scouts"
INPUT = HERE/"inputs.json"
OUT = HERE/"results"
SEALED = OUT/"sealed.json"
TARGETS = {"pineal": 14, "pmj": 4}
TRIALS = (1, 2, 3)
NAMESPACE = "indirect-audit-v1-canonical"
GROUPS = ("SNSX", "LHSCPD")
METHODS = ("anchor", "prior", "agent", "rigid", "labelled")
def utc():
    return datetime.now(timezone.utc).isoformat()
def seed_key(r):
    return NAMESPACE + "." + r["cohort"] + "." + r["id"]
def packet_name(r,t):
    from hashlib import sha256
    return sha256((seed_key(r) + f".{t}").encode()).hexdigest()[:20]
def verify():
    lock = load(LOCK)
    verify_files(lock["files"])
    for k,h in lock["shared_atlas"].items():
        if sha(ROOT.parent/"atlas-agent"/k) != h:
            raise RuntimeError("Shared atlas mismatch: "+k)
    return lock
def check_packets():
    verify()
    inputs=load(INPUT)
    assert inputs["freeze"] == sha(LOCK) and len(inputs["scouts"]) == 180
    verify_files(inputs["scouts"])
    return inputs
def check_seal():
    check_packets()
    seal = load(SEALED)
    assert seal["freeze"] == sha(LOCK) and seal["input"] == sha(INPUT)
    assert len(seal["files"]) == 360
    verify_files(seal["files"])
    return seal
