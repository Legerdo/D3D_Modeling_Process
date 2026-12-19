"""다른 프로젝트나 Blender를 읽지 않고 입력 경계와 계측 함수를 확인한다."""
from pathlib import Path
import sys,unittest
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.base import safe, title_name, token
from scripts.environment import use_library
use_library()
from scripts.plan import shown, coverage
from scripts.reference.inputs import isolate
from scripts.model_pipeline.joint_math import band_stats,compare_band,limits_for,signed_twist
from PIL import Image
import numpy as np


class Boundaries(unittest.TestCase):
    def test_paths(self):
        for k in ('..','../outside','a/../b','d:/file','a\\..\\b','COM1','x/CON.png','/root'):
            with self.subTest(k=k),self.assertRaises(ValueError):safe(ROOT,k)
        self.assertEqual(title_name("작업 사본-2"),"작업 사본-2")
        for n in ('/','NUL','aux','../a','view:x'):
            with self.subTest(n=n),self.assertRaises(ValueError):token(n)

    def test_background(self):
        a=Image.new('RGBA',(17,17),'white')
        for i in range(3,14):
            for point in [(i,3),(3,i),(13,i),(i,13)]:a.putpixel(point,(0,0,0,255))
        result=isolate(ROOT,"island",a,{"mode":"background","rgb":[255,255,255],"tolerance":4})
        # 둘레 안쪽의 흰 부분은 외부 배경과 구분해야 한다.
        self.assertEqual(result.getpixel((8,8)),255)
        self.assertEqual(result.getpixel((0,0)),0)
        with self.assertRaises(ValueError):isolate(ROOT,"island",a,{"mode":"alpha"})

    def test_missing_and_recovery(self):
        parts={"shell":{"group":"Skin"},"flap":{"group":"Cover"}}
        view=dict(show=[],hide=["Cover"],restore=["Cover"],landmarks=[],image=1,direction="top")
        self.assertEqual(shown(parts,view),["shell"])
        self.assertEqual(shown(parts,view,restored=True),["flap","shell"])
        self.assertEqual(coverage(dict(kind="character",views=[view]))["scope"],"limited")


class Rings(unittest.TestCase):
    def setUp(self):
        self.rows=np.array([[(0,0,z),(1,0,z),(1,2,z),(0,2,z)] for z in (0,1.,2.)])
        self.reference=band_stats(self.rows)
        self.rules=limits_for({},{})

    def check(self,a):
        return compare_band(self.reference,band_stats(a),self.rules)

    def test_rigid_motion(self):
        self.assertAlmostEqual(abs(self.reference[-1]),4.)
        self.assertTrue(np.allclose(self.reference[1],[1,1,1]))
        result=self.check(self.rows@np.array([[0,0,-1],[0,1,0],[1,0,0]])+np.array([[8,2,-11]]))
        self.assertEqual(result["flags"],[])

    def test_pinch_and_flip(self):
        v=self.rows.copy()
        v[1,:,0]*=.37
        res=self.check(v)
        self.assertEqual(res["area_worst_row"],1)
        self.assertEqual(set(res["flags"]),{"width","area","loss"})
        self.assertIn("inversion",self.check(self.rows[::-1])["flags"])
        self.assertIn("gain",self.check(self.rows*1.2)["flags"])
        with self.assertRaises(ValueError):band_stats(self.rows[:1])

    def test_axis(self):
        self.assertAlmostEqual(signed_twist((.5,0,0,np.sqrt(.75)),[0,0,-1]),-120.)
        self.assertIsNone(signed_twist((0,1,0,0),[0,0,1]))


if __name__=="__main__":unittest.main(verbosity=2)
