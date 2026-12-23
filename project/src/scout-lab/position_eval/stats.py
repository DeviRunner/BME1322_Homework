"""Paired, subject-level statistics. Never use pairs, landmarks or poses as independent n."""
import numpy as np
from . import BOOT, RNG


def matrix(x):
    """Mean squared difference across corresponding targets for each pair of subjects."""
    assert x.ndim==3 and np.isfinite(x).all()
    d = x[:,None,:,:]-x[None,:,:,:]
    return np.mean(np.sum(d*d,axis=-1),axis=-1)


def dispersion(x):
    return float(np.sqrt(2.*np.var(x,axis=0,ddof=1).sum(axis=-1).mean()))


def swap_test(a,b):
    """All 2^n paired label swaps on D(a)^2-D(b)^2.

    D^2 is twice the trace of sample covariance divided by number of targets.
    Within-person method swaps leave each midpoint unchanged and flip its contribution.
    """
    n,k,_ = a.shape
    mid = (a+b)/2.
    w = (4./(k*(n-1))) * np.sum((mid-mid.mean(axis=0))*(a-b),axis=(1,2))
    obs = dispersion(a)**2-dispersion(b)**2
    np.testing.assert_allclose(obs, w.sum(), atol=1.e-9, rtol=1.e-10)
    mask = np.arange(n)%3==1
    x,y = a.copy(),b.copy()
    x[mask],y[mask] = b[mask],a[mask]
    np.testing.assert_allclose(dispersion(x)**2-dispersion(y)**2, np.where(mask,-w,w).sum(),atol=1.e-9)
    null = np.zeros(1)
    for wi in w:
        null = np.concatenate([null+wi,null-wi])
    return int(np.count_nonzero(np.abs(null)>=abs(w.sum())-max(1.e-12,abs(w.sum())*1.e-10)))/len(null)


def holm(p):
    ix = np.argsort(p)
    out = np.zeros(len(p))
    out[ix] = np.minimum(1.,np.maximum.accumulate(np.asarray(p)[ix]*np.arange(len(p),0,-1)))
    return out


def bootstrap_samples(n,seed=RNG):
    return np.random.default_rng(seed).multinomial(n, np.ones(n)/n, size=BOOT).astype(float)


def bootstrap_values(x,counts):
    n = len(x)
    d = matrix(x)
    np.testing.assert_allclose(np.sqrt(d.sum()/(n*(n-1))),dispersion(x),atol=1.e-10)
    return np.sqrt(np.einsum('bi,bi->b',counts@d,counts)/(n*(n-1)))


def comparison(a,b,counts,infer):
    """a minus b, negative favours a. Both tensors are subjects x targets x 2."""
    assert a.shape==b.shape
    da,db = dispersion(a),dispersion(b)
    delta = da-db
    keep = np.arange(len(a))
    loo = np.array([dispersion(a[keep!=i])-dispersion(b[keep!=i]) for i in keep])
    vals = bootstrap_values(a,counts)-bootstrap_values(b,counts)
    lo,hi = np.percentile(vals,[2.5,97.5])
    return dict(reference_D=db, candidate_D=da, change_pp=delta, relative_change_pct=100*delta/db,
                low_pp=lo, high_pp=hi, loo_min_pp=loo.min(), loo_max_pp=loo.max(),
                raw_p=swap_test(a,b) if infer else '', holm_p='')


def scale_matched(x,wh,ref):
    """Remove the effect of a cohort-wide change in FOV, preserving individual variations."""
    return 50+(x-50)*np.exp(np.mean(np.log(wh/ref),axis=0))[None,None,:]


def within(x):
    """Each subject contributes the 1-to-2 and 1-to-3 squared distances equally."""
    assert x.ndim==4 and x.shape[1]==3
    return np.sqrt(np.square(x[:,1:]-x[:,:1]).sum(axis=-1).mean())


def visible(x,inside):
    """Only compare homologous targets jointly in the slab. Conditional descriptive result."""
    i,j = np.triu_indices(len(x),1)
    ok = inside[i] & inside[j]
    if not np.any(ok):
        return '',0
    d2 = np.square(x[i]-x[j]).sum(axis=-1)
    return float(np.sqrt(d2[ok].mean())),int(ok.sum())
