"""Run 'python -m unittest -v test_scout' from scout-lab. No participant images required."""
import unittest
from io import BytesIO
import numpy as np
from scipy.spatial.transform import Rotation
from geometry import (ROOT,ATLAS,Stack,compare,homogeneous,points,require_rigid,
                      read_json,relative_rotation,RAS_TO_LPS)
from simulate import Scanner,perturbation,seed_for,sample
from estimator import load_scout,validate
from infer import solve
from references import acpc_transform,landmarks

PLAN=Stack.from_plan(read_json(ROOT/"plans/whole-acpc.json"))


class Geometry(unittest.TestCase):
    def test_inverse_rotation_and_translation(self):
        R=Rotation.from_euler("xyz",[13.,-8.,4.],degrees=True).as_matrix()
        t=np.array([11.,-12.,23.])
        T=homogeneous(R,t)
        scanner=PLAN.transform(np.linalg.inv(T))
        np.testing.assert_allclose(scanner.center,R.T@(PLAN.center-t),atol=1.e-7)
        np.testing.assert_allclose(scanner.n,R.T@PLAN.n,atol=1.e-7)
        np.testing.assert_allclose(points(T,scanner.centers()),PLAN.centers(),atol=1.e-6)
        np.testing.assert_allclose(scanner.transform(T).corners(),PLAN.corners(),atol=1.e-6)

    def test_reject_scaling_and_reflection(self):
        for factor in (1.05,-1.,0.):
            with self.assertRaises(ValueError):
                require_rigid(np.diag([factor,1.,1.,1.]))

    def test_pixel_centers_and_lps(self):
        for file in sorted((ROOT/"plans").glob("whole-*.json")):
            plan=Stack.from_plan(read_json(file)).transform(perturbation("grid",1))
            out=plan.export()
            (w,h,k),m=plan.pixel_grid()
            np.testing.assert_allclose(out["imageOrientationPatientLPS"],
                                       np.r_[RAS_TO_LPS@plan.u,RAS_TO_LPS@(-plan.v)])
            for j,r in enumerate(out["slices"]):
                np.testing.assert_allclose(points(m,[(w-1)/2,(h-1)/2,j]),r["centerRAS"],atol=1.e-6)
                np.testing.assert_allclose(RAS_TO_LPS@points(m,[0,0,j]),r["firstPixelCenterLPS"])
            self.assertEqual(k,len(out["slices"]))

    def test_metrics_separate_inplane_and_through_plane(self):
        moved=PLAN.transform(homogeneous(translation=PLAN.u*8+PLAN.n*2))
        m=compare(moved,PLAN)
        self.assertAlmostEqual(m["normal_offset_mm"],2.)
        self.assertAlmostEqual(m["center_mm"],np.sqrt(68.))
        self.assertAlmostEqual(m["corner_rms_mm"],np.sqrt(68.))

    def test_manual_frame_equivariance(self):
        x=landmarks(ATLAS/"afids.fcsv")
        M=perturbation("labels",2)
        np.testing.assert_allclose(acpc_transform(points(M,x)),M@acpc_transform(x),atol=1.e-6)

    def test_seed_and_motion_bound(self):
        np.testing.assert_array_equal(perturbation("C",0),np.eye(4))
        for t in range(1,51):
            m=perturbation("C",t)
            np.testing.assert_array_equal(m,perturbation("C",t))
            self.assertLess(np.linalg.norm(m[:3,3]),.95)
            self.assertTrue(1<=relative_rotation(m,np.eye(4))<=5)


class ScannerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene=Scanner.from_file(ATLAS/"T1w.nii.gz",np.eye(4))
        cls.packet=cls.scene.scout(21)

    def test_scout_origin_shape_and_information_barrier(self):
        with BytesIO() as clean,BytesIO() as bad:
            np.savez_compressed(clean,**self.packet)
            clean.seek(0)
            im,m=load_scout(clean)
            self.assertEqual(im.shape,(3,161,161))
            np.testing.assert_allclose(m@[80,80,0,1],np.tile([0,0,0,1],(3,1)))
            np.savez(bad,**self.packet,ground_truth=np.eye(4))
            bad.seek(0)
            with self.assertRaises(ValueError):
                load_scout(bad)
            with self.assertRaises(ValueError):
                validate(np.zeros_like(im),m)
            m[0,0,3]+=1
            with self.assertRaises(ValueError):
                validate(im,m)

    def test_scan_oblique_profile(self):
        p=PLAN.transform(perturbation("nifti",1))
        p.count=3;p.preview=2;p.thickness=4.8;p.gap=1.2
        data,m=self.scene.scan(p,pixel_mm=1.5,subsamples=7)
        for i,j,k in [(56,100,0),(80,72,1),(106,97,2)]:
            pt=points(m,[i,j,k])
            xyz=pt[:,None]+p.n[:,None]*(np.arange(7)-3)*p.thickness/7
            vals=sample(self.scene.image,self.scene.voxel_to_scanner,xyz)
            self.assertAlmostEqual(float(data[i,j,k]),float(np.mean(vals)),delta=.002)

    def test_synthetic_registration_in_isolation(self):
        # Same anatomy on both sides isolates inversion, handedness and numerical fit.
        # These errors must never be reported as clinical or held-out performance.
        for t in [0,1,2]:
            with BytesIO() as path:
                M=perturbation("phantom",t)
                sim=Scanner(self.scene.image,M@self.scene.voxel_to_scanner)
                np.savez(path,**sim.scout(seed_for("phantom",t)))
                path.seek(0)
                result=solve(path,"mni")
                P=result["scanner_from_atlas"]
                np.testing.assert_allclose(P@result["atlas_from_scanner"],np.eye(4),atol=1.e-6)
                self.assertLess(relative_rotation(P,M),.35)
                self.assertLess(compare(PLAN.transform(P),PLAN.transform(M))["center_mm"],.4)


if __name__=="__main__":
    unittest.main()

