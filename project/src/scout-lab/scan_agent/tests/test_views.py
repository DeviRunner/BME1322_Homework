"""End-to-end checks of anatomy-only input, slice directions and the physical contract."""
import json
from pathlib import Path
import subprocess
import unittest

import numpy as np

from ..scanner import checked_plan
from ..openai_intent import TARGETS


class ViewTests(unittest.TestCase):
    def test_catalog(self):
        output = subprocess.run(['node', str(Path(__file__).with_name('recommend.cjs'))],
                                stdout=subprocess.PIPE, check=True, encoding='utf-8').stdout
        plans = [json.loads(row) for row in output.splitlines()]
        self.assertEqual({p['target']['key'] for p in plans}, set(TARGETS))
        self.assertEqual(len(plans), 59 + 57 * 3 + 2)
        for p in plans:
            stack = checked_plan(p)
            pos = p['preview']-1
            np.testing.assert_allclose(stack.centers()[pos], p['slices'][pos]['centerRAS'], atol=.0002)
            if p['target']['hasMask']:
                self.assertTrue(p['slices'][pos]['hasTargetVoxelCenter'])


if __name__ == '__main__':
    unittest.main()
