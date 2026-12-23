"""Cross-check the two offline UIs with SciPy and the original Python scorer.
All fabricated UI probes are local-only tests. No test score is exported.
"""
import numpy as np
from geometry import points
from . import LOCAL,load,VIEWS, GROUPS
from .reader_results import input_data,complete,evaluate
from .manual import decision_matrix,CODE
from .project import read
from .analyze import dispersion

def main():
    p=load(LOCAL/'basis_check.json')
    s=load(LOCAL/'score-check.json')
    data=input_data()
    pose=p[0]['p']
    for v in p:
        # JS returns the three dot-product axes as rows. SciPy places them in columns.
        np.testing.assert_allclose(decision_matrix(v['view'],v['p'])[:3,:3].T,v['R'],atol=1e-7)
    for v,q in zip(['axial','sagittal'],s['probe'],strict=True):
        np.testing.assert_allclose(points(np.linalg.inv(decision_matrix(v,pose)),[14,8,3]),q,atol=1e-7)
    for rec,truth in zip(data.values(),s['masks'],strict=True):
        assert complete(rec,decision_matrix(rec['view'],pose))==truth
    for g,result,row in zip(GROUPS,s['all'],read('summary'),strict=True):
        assert result['group']==CODE[g] and row['cohort']==g
        assert result['n']==int(row['n_people']) and result['gui_warnings']==int(row['warning_n'])
        np.testing.assert_allclose(result['gui_mm'],float(row['gui_D_mm']),atol=1e-6)
        F=np.linalg.inv(decision_matrix(VIEWS[g],pose))
        def score(field):
            return dispersion(np.array([points(F,np.asarray(r[field]))[:,:2]
                    for r in data.values() if r['group']==CODE[g]]))
        np.testing.assert_allclose(result['manual_mm'],score('xyz'),atol=1e-6)
        if g=='NFBS':
            np.testing.assert_allclose(result['manual_8roi_mm'],score('roi'),atol=1.e-6)
            np.testing.assert_allclose(result['gui_8roi_mm'],float(read('nfbs_internal')[0]['gui_mm']),atol=1e-6)
    partial=evaluate(LOCAL/'test-ui-only.json')
    assert [a['confirmed']for a in partial]==[1,0,0] and partial[0]['skipped']==1
    assert all(a['reader_D_mm']==a['p_raw']==a['reader_8roi_mm']=='' for a in partial)
    print('PASS. Browser and Python agree on 185 mask checks, geometry, D and missing cases.')
    explorer=load(LOCAL/'explore-check.json')
    count=0
    for g in GROUPS:
        rows=[r for r in read('by_point') if r['cohort']==g]
        if g=='NFBS':
            rows.extend(r for r in read('nfbs_internal') if r['input']=='xyz' and r['region']!='All')
        for unit in ('mm','pp'):
            values=np.array(explorer[g][unit])
            expected=np.array([[float(r[m+'_'+unit]) for m in ('acquired','gui')] for r in rows])
            np.testing.assert_allclose(values,expected,atol=1.e-6)
            count+=values.size
    assert count==292
    print('PASS. All 292 explorer values agree with exported tables.')

if __name__=='__main__':
    main()
