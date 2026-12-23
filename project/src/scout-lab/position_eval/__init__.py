"""Offline, paired evaluation of anatomy in normalized reconstructed FOVs."""
from pathlib import Path
from abc_eval import ROOT, MAN, sha, load, save, sign, verify_files

HERE = Path(__file__).resolve().parent
RES = ROOT.parent / 'results' / 'position'
LOCAL = HERE / 'local'
LOCK = HERE / 'design.json'
VIEWS = ('axial', 'sagittal')
METHODS = ('standard', 'fixed', 'adaptive')
GROUP = {'lhstest': 'LHSCPD', 'snsx': 'SNSX'}
MIDLINE = (1, 2, 3, 4, 5, 10, 11, 14, 19, 20)
BOOT = 20000
RNG = 261220
