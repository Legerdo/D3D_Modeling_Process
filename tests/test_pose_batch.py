"""서로 다른 자세, 스킨, 비스킨 노드와 착장 상태를 잘못 섞지 않는지 확인한다."""
import sys
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
use_library()
import numpy as np
from scripts.appearance.glb import GLB
from tools.review.pose_batch import Frame, ReviewAsset, bounds, disjoint
from tools.geometry import footwear


class Fixture:
    def __init__(self):
        self.nodes = [{"skin":0},{"skin":0},{"skin":1},{},{}]
        self.parts = {k:[SimpleNamespace(node=i,targets={"x":0})]for i,k in enumerate("ABCDE")}
        self.calls=[]

    def transform_for(self,idx,pose):
        self.calls.append(idx)
        return pose+self.nodes[idx].get("skin",idx)

    def sample(self,part,labels,matrices=None,normals=False):
        return np.array([[matrices,part.node,labels["x"]]]),None


class Batch(unittest.TestCase):
    def test_same_faces_only_and_discard_on_next_frame(self):
        from tools.review.pose_batch import SameFrame
        src=np.array([[0,1,2],[1,2,3]])
        clothes={"Sleeve":src.copy(),"Inside":src.copy(),"Outer":src.copy()}
        other={"Sleeve":src.copy(),"Inside":src[:1],"Outer":src[::-1]}
        calls=[]
        def once(points,*,shared):
            for name,faces in clothes.items():
                shared(name,faces,(name,points[name]))
            return {},{}
        def check(geo,points,*,reuse):
            calls.append(reuse)
            self.assertEqual(set(reuse),{("Sleeve",id(other["Sleeve"]))})
            self.assertEqual(reuse["Sleeve",id(other["Sleeve"])][1],points["Sleeve"])
            return [("test",0)]
        source=SimpleNamespace(cloth=clothes,sleeves={},run=once)
        guard=SimpleNamespace(faces=other,test=check)
        combined=SameFrame(source,guard)
        for i in (3,7):
            self.assertEqual(combined.run(dict.fromkeys(clothes,i))[0],{"test":0})
        self.assertIsNot(calls[0],calls[1])

    def test_same_frame_only(self):
        g=Fixture()
        v={str(i):[i*.5]for i in range(5)}
        one=Frame(g,(7,v))
        for i,k in enumerate("ABCDE"):
            result=one.surface(k)
            self.assertIs(result,one.surface(k))
            np.testing.assert_array_equal(result,[[7+[0,0,1,3,4][i],i,i*.5]])
        self.assertEqual(g.calls,[0,2,3,4])
        two=Frame(g,(9,v))
        self.assertEqual(float(two.surface("B")[0,0]),9.)
        self.assertEqual(float(one.surface("B")[0,0]),7.)
        self.assertEqual(g.calls,[0,2,3,4,1])

    def test_rest_copy(self):
        g=object.__new__(ReviewAsset)
        g._rest={}
        with patch.object(GLB,"surface",return_value=(np.ones((3,3)),np.array([[0,1,2]])))as f:
            p,t=g.surface("left")
            p[0,0]=-1.
            t[0,0]=2
            p,t=g.surface("left")
            self.assertEqual(p[0,0],1.)
            self.assertEqual(t[0,0],0)
            g.surface("right")
            self.assertEqual(f.call_count,2)

    def test_bounds_keep_contact(self):
        p=np.array([[0.,0.,0.],[.1,.1,.1]])
        for gap in [0.,.09999,.100001,.1]:
            self.assertFalse(disjoint(bounds(p),bounds(p+gap)))
        self.assertTrue(disjoint(bounds(p),bounds(p+[0.,0.,.11])))

    def test_sole_evaluates_only_effective_direction(self):
        home=np.array([[0.,.010,0.],[0.,.011,0.]])
        low,high=home-[0,.02,0],home+[0,.03,0]
        for height,expected in ((0.,[0]), (13.,[1]), (64.,[])):
            called=[]
            def lazy(i,mesh):
                called.append(i)
                return mesh
            result=footwear.solve(home,lambda:lazy(0,low),lambda:lazy(1,high),height,0.)
            self.assertEqual(result,footwear.solve(home,low,high,height,0.))
            self.assertEqual(called,expected)


if __name__=="__main__":unittest.main()
