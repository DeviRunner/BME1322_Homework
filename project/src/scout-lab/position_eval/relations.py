"""Exploratory, translation-free relative anatomy. No choice feeds back into primary results."""
import numpy as np
from . import GROUP,VIEWS,METHODS
from .analyze import read,selection,Positions
from .project import write
from .stats import dispersion


def split_variation(x):
    centre = x.mean(axis=1,keepdims=True)
    relative = x-centre
    k = x.shape[1]
    i,j = np.triu_indices(k,1)
    vectors = x[:,j]-x[:,i]
    d,dc,dr,dv = (dispersion(a) for a in (x,centre,relative,vectors))
    np.testing.assert_allclose(dc**2+dr**2,d**2,rtol=1.e-10)
    np.testing.assert_allclose(dv**2,2*k*dr**2/(k-1),rtol=1.e-10)
    return d,dc,dr,dv


def main():
    table = []
    pairs = []
    for file,groups in [('positions.csv',tuple(GROUP.values())),('unc_positions.csv',('UNC_3T','UNC_7T'))]:
        rows = read(file)
        for g in groups:
            for view in VIEWS:
                block = selection(rows,g,view)
                baseline = None
                for method in METHODS:
                    x = Positions(block,method)
                    uv = x.uv[:,0]
                    k = uv.shape[1]
                    d,dc,dr,dv = split_variation(uv)
                    if method=='standard':
                        baseline = dv
                    if method=='fixed':
                        np.testing.assert_allclose(dv,baseline,atol=1.e-8)
                    info = dict(cohort=g,view=view,method=method,n_people=len(uv),targets=k)
                    table.append(dict(**info,D_pp=d,centroid_D_pp=dc,relative_to_centroid_D_pp=dr,
                                      all_vectors_D_pp=dv,unique_vectors=k*(k-1)//2,
                                      all_vectors_D_mm=split_variation(x.mm[:,0])[-1]))
                    choices = [(0,1),(18,19)] if k==32 else [(i,i+1) for i in range(0,k,2)]
                    for i,j in choices:
                        vec = uv[:,j:j+1]-uv[:,i:i+1]
                        vec_mm = x.mm[:,0,j:j+1]-x.mm[:,0,i:i+1]
                        pairs.append(dict(**info,origin=x.names[i],destination=x.names[j],
                                          vector_D_pp=dispersion(vec),vector_D_mm=dispersion(vec_mm)))
    write('relations.csv',table)
    write('named_vectors.csv',pairs)

if __name__=='__main__':
    main()
