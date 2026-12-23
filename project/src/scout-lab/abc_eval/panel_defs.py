"""Coordinates in the CC BY publication thumbnails. No model prediction is used in the search."""
from . import DATA
# axis of the slice, x0,y0,x1,y1 of the panel (right and bottom excluded), nominal mm per figure pixel.
LOC={
 'a3_ax':(2,(24,24,120,139),1.62),
 'a3_sa':(0,(299,32,394,127),1.96),
 'a3_co':(1,(565,33,661,127),1.77),
 'a7_ax':(2,(24,143,120,254),1.62),
 'a7_sa':(0,(298,151,394,246),1.96),
 'a7_co':(1,(565,151,661,244),1.77),
 'b3_ax':(2,(26,307,123,420),1.62),
 'b7_ax':(2,(305,307,401,420),1.62),
 'wm_co':(1,(13,4,198,202),.94),
 'wm_ax':(2,(11,219,193,420),.91),
}
def fig(k):return DATA/'papers'/('thala' if k.startswith('wm') else 'pair')/'Fig1.jpg'
def dataset(g,n):
    if g=="wm":return DATA/'THA'/f'THA{n:02d}'/'WMnMPRAGE_bias_corr.nii.gz'
    f={'7':'s2_T1','3':'s2_aligned3','raw3':'s1_T1'}[g]
    return DATA/"UNC"/f"UNC{n:02d}_{f}.nii.gz"
def valid(g):return [k for k in LOC if (k.startswith('wm') if g=='wm' else k[1]==g[-1])]
