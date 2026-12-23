"""Simulation side only. Does not use manual annotation files."""
import numpy as np
from scipy import ndimage as ndi
from .observe import Observation

def observe(scanner,request,seed,noise=.012):
    # The normalization and point spread function use only the requested pixels.
    im,M=scanner.scan(request.stack,request.pitch)
    _,check=request.stack.pixel_grid(request.pitch)
    np.testing.assert_allclose(M,check,atol=1e-7)
    im=ndi.gaussian_filter(np.maximum(im,0),(.46,.46,0))
    hi=np.percentile(im,99)
    if hi<1e-6: raise ValueError("Outside the acquired subject")
    im=np.clip(im/hi,0,1.2)
    rng=np.random.default_rng(seed)
    if noise: im=np.hypot(im+rng.normal(0.,noise,im.shape),rng.normal(0.,noise,im.shape))
    return Observation(request,im)
