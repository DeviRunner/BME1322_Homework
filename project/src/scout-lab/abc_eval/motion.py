"""Known random motion in native scanner RAS+ mm. Never imported by a registration model."""
import numpy as np,hashlib
from scipy.spatial.transform import Rotation
from geometry import homogeneous
from simulate import Scanner
NTRAIN=36
NVALID=3
NTEST=3
SEED="BME1332-v3-20261218"
def seed(split,k,purpose):
    return int.from_bytes(hashlib.sha256((SEED+"|"+split+"|"+k+"|"+str(purpose)).encode()).digest()[:8],"little")
def count(mode):return {"train":NTRAIN,"valid":NVALID,"reg":NTEST,"plan":NTEST}[mode]
def movement(mode,k,trial):
    if trial==0:return np.eye(4)
    n=count(mode)
    assert 1<=trial<=n
    g=np.random.default_rng(seed(mode,k,"motion"+str(trial)))
    t=g.uniform(-10.,10.,size=3)
    axis=g.normal(size=3);axis/=np.linalg.norm(axis)
    angle=(trial-1+g.random())*10./n
    M=homogeneous(Rotation.from_rotvec(np.deg2rad(angle)*axis).as_matrix(),t)
    assert np.max(abs(M[:3,3]))<10 and angle<10
    return M
def params(M):
    return dict(translation_ras_mm=M[:3,3],translation_norm_mm=float(np.linalg.norm(M[:3,3])),
        rotation_deg=float(np.rad2deg(Rotation.from_matrix(M[:3,:3]).magnitude())),scanner_from_native=M)
def observe(v,F,mode,k,trial):
    M=movement(mode,k,trial)
    # Identical physical poses and realization of the noise for all paired methods.
    # The origin is scanner zero; no image-content centering or landmark input.
    return Scanner(v,M@F).scout(seed(mode,k,"scout"+str(trial)))
