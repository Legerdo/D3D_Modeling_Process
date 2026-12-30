"""겉옷·모발의 제어 신호와 중복 형태 병합."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
from scripts.base import Problem
use_library()
import numpy as np
from tools.geometry import pose_drape as drape


class Drape(unittest.TestCase):
    def test_same_existing_channels_in_a_still_pose(self):
        from tools.geometry.pose_sample import evaluate
        keys={k:SimpleNamespace(value=0.) for k in ("FitMotion_0_l","LayerFollow_0_l","Other")}
        obj=SimpleNamespace(data=SimpleNamespace(shape_keys=SimpleNamespace(key_blocks=keys)))
        row=dict(parts=["Cloth"],driver="raise",activation=[.1,.9])
        signals={"l":{"raise":np.array([.5])},"r":{"raise":np.array([.8])}}
        evaluate({"Cloth":obj},signals,[row],[row])
        self.assertEqual(len(keys),3)
        self.assertAlmostEqual(keys["FitMotion_0_l"].value,.5)
        self.assertAlmostEqual(keys["LayerFollow_0_l"].value,.5)
        self.assertEqual(keys["Other"].value,0.)
        signals["l"]["raise"][:]=0.
        evaluate({"Cloth":obj},signals,[row],[row])
        self.assertEqual(keys["FitMotion_0_l"].value,0.)
        signals["r"]["raise"]=np.array([.2,.5])
        with self.assertRaises(Problem):
            evaluate({"Cloth":obj},signals,[row],[row])

    def test_axes(self):
        tet=np.radians(17.)
        c,s=np.cos(tet),np.sin(tet)
        sample=np.array([np.eye(3),[[1.,0.,0.],[0.,c,-s],[0.,s,c]],
                         [[c,0.,s],[0.,1.,0.],[-s,0.,c]],[[c,-s,0.],[s,c,0.],[0.,0.,1.]]])
        for sign in [1,-1]:
            parts=drape.components(sample,sign)
            np.testing.assert_allclose(parts["turn"],[0.,0.,0.,17.*sign],atol=1.e-7)
            np.testing.assert_allclose(parts["flex"],[0.,17.,0.,0.],atol=1.e-7)
            np.testing.assert_allclose(parts["bank"],[0.,0.,17.*sign,0.],atol=1.e-7)

    def test_same_turn_on_root_and_chest(self):
        mat=np.broadcast_to(np.asarray([[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]]),(2,7,3,3))
        bones={k+"_"+s:SimpleNamespace(head_local=[0.,0.,z])for k,z in
               (("upperarm",1.),("lowerarm",.5))for s in ("l","r")}
        rig=SimpleNamespace(data=SimpleNamespace(bones=bones))
        for axes in drape.signals(rig,mat).values():
            for value in axes.values():np.testing.assert_array_equal(value,[0.,0.])

    def test_not_additive(self):
        axes=dict(raise_arm=np.array([0.,.5,1.,.5]),turn=np.array([0.,0.,-5.,-7.]))
        data=drape.weight(dict(triggers={"turn":[0.,-5.],"raise_arm":[0.,1.]}),axes)
        np.testing.assert_array_equal(data,[0.,.5,1.,1.])

    def test_bad_inputs(self):
        for r in (np.diag([1.,1.,-1.]),np.diag([1.,1.,.8]),np.full((3,3),np.nan)):
            with self.assertRaises(Problem):drape.components(r[None],1)
        for spec in [dict(driver="turn",activation=[-1,1]),dict(driver="missing",activation=[0,1]),
                     dict(triggers={}),dict(driver="turn",activation=[0,1],triggers={"turn":[0,1]})]:
            with self.assertRaises(Problem):drape.weight(spec,dict(turn=np.array([0.,1.])))

    def test_merge_exact_across_every_clip(self):
        fields={n:np.array([i,0.,0.])for i,n in enumerate("abc",1)}
        packed=drape.regroup(fields,[dict(a=[0.,1.],b=[0.,1.],c=[0.,1.]),
                                   dict(a=[1.,0.],b=[1.,0.],c=[.99,0.])])
        self.assertEqual(set(packed),{"a","c"})
        np.testing.assert_array_equal(packed["a"],[3.,0.,0.])
        self.assertEqual(fields["a"][0],1.)


if __name__=="__main__":
    unittest.main()
