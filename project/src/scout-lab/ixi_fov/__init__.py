"""Additional, subject-disjoint IXI Guy's Hospital cohort for the FOV analysis."""
from pathlib import Path
from abc_eval import ROOT, MAN, sha, load, save, sign, verify_files

HERE = Path(__file__).resolve().parent
LOCAL = HERE / 'local'
LOCK = HERE / 'protocol.json'
RESULTS = ROOT.parent / 'results' / 'report_v4'
