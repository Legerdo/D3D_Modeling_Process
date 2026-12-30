"""밑면의 가림은 삼각형 충돌 여부나 봉합한 변의 개수와 독립적이다."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import environment
environment.use_library()
import numpy as np
from tools.review import sole_coverage


def plate(y=0., *, left=-1., right=11., reverse=False, double=False):
    pts=np.asarray([[left,y,-1],[right,y,-1],[right,y,11],[left,y,11]],float)
    tris=np.asarray([[0,1,2],[0,2,3]])
    return (pts, tris[:,::-1] if reverse else tris, double)


class SoleTest(unittest.TestCase):
    def setUp(self):
        self.foot=[plate(18,left=0,right=10)]

    def test_cap_covers_foot(self):
        r=sole_coverage.project(self.foot,[plate()])
        self.assertFalse(r["review"])
        self.assertEqual(r["minimum_cover_mm"],18.)
        self.assertEqual(r["exposed"],0)

    def test_open_wall_does_not_cover(self):
        q=plate()
        wall=q[0].copy()
        wall[:,2]=3
        wall[2:,1]=30
        r=sole_coverage.project(self.foot,[(wall,q[1],True)])
        self.assertEqual(r["samples"],r["exposed"])
        self.assertTrue(r["review"])
        self.assertIsNone(r["minimum_cover_mm"])

    def test_adjacent_panels_are_measured_together(self):
        r=sole_coverage.project(self.foot,[plate(right=5),plate(left=5)])
        self.assertEqual(r["exposed"],0)
        gap=sole_coverage.project(self.foot,[plate(right=4),plate(left=6)])
        self.assertEqual(gap["visible_pct"],20)
        self.assertGreater(gap["inner_exposed"],0)

    def test_back_faces_and_layer_order(self):
        self.assertEqual(sole_coverage.project(self.foot,[plate(reverse=True)])["visible_pct"],100)
        self.assertFalse(sole_coverage.project(self.foot,[plate(reverse=True,double=True)])["review"])
        self.assertEqual(sole_coverage.project(self.foot,[plate(23)])["visible_pct"],100)

    def test_missing_input_is_not_a_pass(self):
        for target,cover in (([],[plate()]),(self.foot,[])):
            with self.assertRaises(ValueError):sole_coverage.project(target,cover)
        with self.assertRaises(ValueError):sole_coverage.project(self.foot,[plate()],pitch=float("nan"))


if __name__=="__main__":
    unittest.main()
