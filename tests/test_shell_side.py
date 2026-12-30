"""접합선·복사 껍질 방향과 정점 대응의 회귀 검사."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.base import Problem
from scripts import environment
environment.use_library()
import numpy as np
from tools.review.shell_side import Shell,Monitor


class Surface:
    def __init__(self, gap=.0005):
        self.p=np.array([[0.,0.,0.],[.03,0.,0.],[0.,.03,0.]])
        self.p=np.vstack((self.p,self.p+[0.,0.,gap]))
        self.t=np.array([[0,1,2],[5,4,3]])

    def surface(self,key):
        return self.p,self.t


class ShellTest(unittest.TestCase):
    def test_rebuilt_faces_keep_only_the_current_order(self):
        from tools.review.pose_batch import tree_indices
        cache={}
        a=np.array([[10,13,19],[19,21,10]])
        fixed=tree_indices(cache,a)
        for name in ("skin","outline"):
            order=tree_indices(cache,a.copy(),name)[1]
            for i in range(120):
                self.assertIs(order,tree_indices(cache,a.copy(),name)[1])
            other=np.array([[13,19,21],[21,10,13]])
            ids,updated=tree_indices(cache,other,name)
            self.assertIsNot(updated,order)
            np.testing.assert_array_equal(ids[updated],other)
            other[:]=a
            ids,updated=tree_indices(cache,other,name)
            np.testing.assert_array_equal(ids[updated],a)
        self.assertEqual(len(cache),3)
        self.assertIs(fixed[1],tree_indices(cache,a)[1])

    def test_match_reverse_diagonal_without_reversing_winding(self):
        from tools.geometry.outline_pair import corner_order
        front=[[10,11,12,13],[10,13,14,15]]
        reverse=np.array([[3,2,1,0],[4,3,0,5]])
        ix=corner_order(front,reverse,np.arange(10,16))
        self.assertEqual(np.take_along_axis(reverse,ix,axis=1).tolist(),[[0,3,2,1],[0,5,4,3]])
        for bad in ([[0,1,2,3]],[[0,3,1,5]],[[0,2,2,1]],[[0,5,4,6]]):
            with self.assertRaises(ValueError):
                corner_order(front,bad,list(range(10,16)))
        with self.assertRaises(ValueError):
            corner_order(front+front,reverse,np.arange(10,16))

    def test_add_outer_patch_keeps_original_lining_and_uv_split(self):
        from tools.geometry.outline_pair import combined
        t=np.array([[0,1,2],[7,2,3],[4,5,6],[3,8,9]])
        ids=np.array([0,1,2,3,6,7,8,0,4,5])
        joined=combined(t,ids,t[2:3],6,[0,1,2,3])
        np.testing.assert_array_equal(joined,t[:3])
        for cells in ([0,1,2,4],[0,1,2,0],[0,1,2,7]):
            with self.assertRaises(ValueError):
                combined(t,ids,t[2:3],6,cells)
        with self.assertRaises(ValueError):
            combined(t,ids,t[:0],6,[0,1,2,3])

    def test_rotation_translation_and_companion_flip(self):
        base=Surface()
        a=Shell(base.p,base.t,[[0,3,3]])
        moved=base.p*[1,-1,-1]+[1.,2.,3.]
        a.sample(moved,1)
        self.assertAlmostEqual(a.report["lowest_ratio"],1.)
        moved[3:,2]+=.0008
        a.sample(moved,2)
        self.assertAlmostEqual(a.report["lowest_ratio"],-.6)
        self.assertEqual(a.report["flipped_frames"],1)
        self.assertEqual(a.report["frame"],2)

    def test_permutation_and_single_branch_collapse(self):
        home,other=Surface(),Surface()
        ids=np.array([3,1,5,0,4,2])
        other.p=home.p[ids]
        other.t=np.argsort(ids)[home.t]
        monitor=Monitor({"C": [[0,3,3]]},home,other,{"C":ids})
        monitor.start()
        monitor.sample(1,lambda n:home.p,{"C":other.p})
        first=monitor.result(1)
        self.assertTrue(first["passed"])
        self.assertFalse(monitor.result(2)["passed"])
        collapsed=other.p.copy()
        collapsed[:,2]=0.
        monitor.sample(2,lambda n:home.p,{"C":collapsed})
        second=monitor.result(2)
        self.assertTrue(first["passed"])
        self.assertEqual(first["glb"]["C"]["frames"],1)
        self.assertFalse(second["passed"])
        self.assertEqual(second["native"]["C"]["flipped_peak"],0)
        self.assertEqual(second["glb"]["C"]["flipped_peak"],1)
        monitor.start()
        self.assertFalse(monitor.result(1)["passed"])

    def test_unmeasurable_and_missing_pairs(self):
        a=Surface()
        for strips in [[],[[0,1,3]],[[0,3,4]],[[0,3,3],[0,3,3]]]:
            with self.assertRaises(Problem):
                Shell(a.p,a.t,strips)
        with self.assertRaises(Problem):
            Shell(a.p,a.t,[[0,3,3]],np.array([0,0,2,3,4,5]))
        with self.assertRaises(Problem):
            Shell(a.p,a.t[:1],[[0,3,3]])
        with self.assertRaises(Problem):
            Shell(Surface(.00001).p,a.t,[[0,3,3]])

    def test_only_requested_part_at_fractional_frame(self):
        a=Surface()
        m=Monitor({"A":[[0,3,3]],"B":[[0,3,3]]},a,a,{"A":None,"B":None})
        m.pair("B",1.25,a.p,a.p)
        q=m.result({"B":1})
        self.assertTrue(q["passed"])
        self.assertEqual(set(q["native"]),{"B"})
        self.assertEqual(q["glb"]["B"]["frame"],1.25)
        self.assertFalse(m.result(1)["passed"])
        with self.assertRaises(Problem):
            m.result({"Other":1})


if __name__=="__main__":
    unittest.main()
