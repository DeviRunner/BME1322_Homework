"""Choose a preview from a fixed prescription using only the registered atlas.

Implements the pre-specified area control for contiguous packs. For commands
with a gap, voxel centers between slabs do not contribute to the score.
"""
import numpy as np
from scipy import ndimage as ndi
from .agent import stack_from_export
from .regions import groups
from geometry import points,array

def rerank(template,registration,original):
    st=stack_from_export(original)
    M=array(registration["scanner_from_atlas"])
    scores=[]
    step=st.thickness+st.gap
    for group in groups(template):
        pos=(points(M,group)-st.center)@st.n/step+(st.count-1)/2
        if st.gap>0:
            pos=pos[abs(pos-np.floor(pos+.5))*step<=st.thickness/2]
        h=np.histogram(pos,np.arange(st.count+1)-.5)[0]
        scores.append(ndi.gaussian_filter1d(h.astype(float),.72))
    weight=np.sum(scores,axis=0)
    if len(scores)==2:weight+=2*np.minimum(scores[0],scores[1])
    selected=int(np.argmax(weight))+1 if weight.max()>0 else st.preview
    return {**original,"preview":selected}
