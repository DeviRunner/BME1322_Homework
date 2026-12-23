"""Write once, before reading location outcomes. Historical study, not preregistration."""
from . import HERE, LOCK, MAN, GROUP, METHODS, VIEWS, MIDLINE, BOOT, RNG, save, sign
from proposal_eval.acquire import OUT, DATA

def main():
    files = [HERE/'__init__.py', HERE/'design.py', MAN/'manual_subjects.json', MAN/'plan_subjects.json',
             DATA/'fov_lock.json', DATA/'split.json', DATA/'acquisition.json', DATA/'scout_support.npz',
             OUT/'plans_seal.json', OUT/'score_seal.json', OUT/'plans.json', OUT/'fov.csv']
    design = dict(
        status='Retrospective reanalysis of existing T1 simulation data. No tuning or subject exclusion by QC.',
        participants=GROUP, n_per_cohort=20, views=VIEWS, methods=METHODS, primary_pose=1,
        target='Equal weight of all 32 consensus AFIDs. Compare only identically named points across people.',
        coordinates='Orthogonal projection to the image, u=100*(.5+x/W), v=100*(.5-y/H), top left origin, no clipping. Keep z in mm. Projection is not visibility.',
        metric='D=sqrt(mean over unordered participant pairs and landmarks of squared Euclidean distance in u,v). Units are percentage points. Smaller means less dispersion.',
        contrast='Adaptive minus fixed (identical first B transformation, centre and plane). Standard to fixed isolates in-plane centering. No QC-based removal.',
        primary_family='2 cohorts x 2 views. Exact paired swaps of participant methods on D squared differences, two-sided. Holm within 4. CIs for delta D by paired subject percentile bootstrap.',
        bootstrap=BOOT, seed=RNG,
        sensitivity=[
            'Normalize each axis to the same cohort geometric mean FOV as fixed. Report the unscaled mm endpoint as a physical control.',
            'All first poses separately by point, plus AC-PC on axial and ten midline landmarks on sagittal. Keep normal offsets and central +/-2.5 mm inclusion separate.',
            'Evaluate poses 2 and 3 separately. Within-person 1 vs 2, 1 vs 3 RMS. Leave one participant out and check change in all-landmark D.',
            'Secondary estimate from central slab only, same 5 mm depth for both methods. Same-point pairs jointly present. Give counts. No primary inference on selected pairs.'
        ], midline=MIDLINE,
        complementary='UNC T1, 10 paired participants at 3T and 7T. Same frozen generic FOV pipeline, no labels until predictions locked. Group by field. Both sides separately of caudate, putamen, thalamus and hippocampus. Measure projected 3D centroids and centres of intersections with a 5 mm central slab. Descriptive only.',
        exclusions='No NFBS synthetic internal landmarks, no development scans, no tuning of the planner, no pooling across sites or field strengths. Only T1 within the size estimator domain.',
        files=sign(files))
    save(LOCK,design,True)

if __name__=='__main__':
    main()
