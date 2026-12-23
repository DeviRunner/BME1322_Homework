import json
import subprocess
import unittest
import copy
import numpy as np
from .. import indirect as I
from ..scanner import HERE, checked_plan


class RelationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans=json.loads(subprocess.check_output(["node", str(HERE/"tests/indirect.cjs")]))

    def test_round_trip(self):
        self.assertEqual((HERE/"web/indirect-data.js").read_text(encoding="utf8"), I.script())
        self.assertEqual(len(self.plans), 240)
        for p in self.plans:
            stack=checked_plan(p)
            self.assertEqual(I.nearest(stack,I.prior(p["target"]["key"])),p["preview"])

    def test_reject_invented_geometry(self):
        source=next(p for p in self.plans if p["scope"]=="target")
        for k,v in [("relationVersion","bad"),("estimatedPointRAS",[1,2,3]),("anchorKeys",["hippocampus"]),
                    ("fov",[70,70]),("preview",1),("basis","parallel")]:
            with self.assertRaises(ValueError):
                checked_plan({**source,k:v})
        for k,v in [("labels",[14]),("hasMask",True),("source","sub"),("side","left")]:
            q=copy.deepcopy(source)
            q["target"][k]=v
            with self.assertRaises(ValueError):
                checked_plan(q)
        with self.assertRaises(ValueError):
            I.locate(np.eye(4),source,dict(images=None,pixel_to_scanner=None,truth=None))

    def test_gates(self):
        a=dict(delta=np.array([3,0,0]),flags=[])
        b=dict(delta=np.array([-3,0,0]),flags=[])
        missing=dict(flags=["insufficient_intersection"],delta=np.array([0,10,10]))
        for parts,status,x in [([missing],"insufficient",0),([a,b],"disagreement",0),([a,missing],"partial",1.5),
                               ([a,a],"complete",3),([dict(delta=np.array([4,4,0]),flags=[])],"displacement_limit",0)]:
            d,s=I.combine(parts)
            np.testing.assert_allclose(d,[x,0,0])
            self.assertEqual(status,s)
