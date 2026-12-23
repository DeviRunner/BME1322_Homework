"""Post-hoc comparison only. Does not change the frozen studies or application."""
import os
for k in ["OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS","NUMEXPR_NUM_THREADS"]:
    os.environ[k]="1"

from pathlib import Path
HERE=Path(__file__).resolve().parent
from abc_eval import ROOT, MAN, OUT, WORK, MODELS, load, save, sha, verify_files
from indirect_eval import OUT as IRESULT, WORK as IWORK, LOCK as ILOCK, PLANS, ROSTER, check_seal
