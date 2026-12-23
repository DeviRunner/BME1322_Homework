"""Retrospective comparison of the saved acquisition grid with three-scout GUI plans."""
from pathlib import Path
from abc_eval import ROOT, MAN, sha, load, save, sign, verify_files

HERE = Path(__file__).resolve().parent
RES = ROOT.parent / 'results' / 'acquired_fov'
LOCAL = HERE/'local'
LOCK = HERE/'protocol.json'
GROUPS = ('NFBS','LHSCPD','SNSX')
VIEWS = dict(NFBS='sagittal',LHSCPD='axial',SNSX='sagittal')
N = dict(NFBS=125,LHSCPD=40,SNSX=20)
SEED = 'BME1332-acquired-grid-20261220-v1'
