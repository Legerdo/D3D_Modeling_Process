"""단면별 변환의 양안 구면과 입선·절단점의 연속성을 확인한다."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
use_library()
import numpy as np
from tools.geometry.portrait_field import field, paint_eye
from tools.geometry.lid_arc import bend


class PortraitField(unittest.TestCase):
    def setUp(self):
        self.cfg=dict(control=[.91,.9,.93,.92,.91,37.,52.,3.,1.5,.5,.94,.95],basis=[38.,39.35,61.66],
                      mouth_depth=2.,forehead=1.,occiput=-2.,iris=[41.7,13.,16.],
                      colors=["322026","792235","bd4b47","ffabb2","fff8ec","2f1423"])

    def test_round_and_lids(self):
        for side in (1,-1):
            eye=np.array([side*39.35,-61.66,0.])
            p=np.vstack([eye+np.array([0.,-38.,0.]),eye+[0.,0.,38.],eye+[38.,0.,0.]])*.001
            v=field(p,self.cfg,side)
            d=np.linalg.norm(v-[side*.037,-.052,0],axis=1)
            np.testing.assert_allclose(d,.03458,atol=1.e-9)
            np.testing.assert_allclose(field(p[:1],self.cfg),v[:1])
            self.assertTrue(np.isfinite(paint_eye(v,side,self.cfg)).all())

    def test_smile_on_closed_not_neutral(self):
        from tools.geometry.portrait_field import smile_delta
        initial=np.array([[.016,-.087,.014],[.016,-.087,-.016]])
        shut=np.tile([.016,-.09,-.004],(2,1))
        add=initial+np.array([0.,.001,.006])
        self.assertGreater(np.ptp((field(add,self.cfg)-field(initial,self.cfg))[:,2]),1.e-6)
        moved=field(shut,self.cfg)+smile_delta(initial,shut,add,self.cfg)
        np.testing.assert_allclose(moved,field(shut+[0.,.001,.006],self.cfg),atol=1.e-10)

    def test_separation(self):
        self.cfg["control"][5]=33.
        with self.assertRaises(ValueError):
            field(np.zeros((1,3)),self.cfg)

    def test_neck_release(self):
        from tools.geometry.body_source import split_profile
        p=np.array([[.01,0,1.32],[-.01,0.,1.32],[0.,.02,1.33],[.16,0.,1.31],[0.,0.,1.15]])
        q=p+.002
        y=split_profile(p,q,[0,1,2],[1.24,1.31],.08)
        np.testing.assert_allclose(y[:3],p[:3])
        np.testing.assert_allclose(y[3:],q[3:])
        with self.assertRaises(ValueError):
            split_profile(p,q,[0,1,3],[1.24,1.31],.08)

    def test_lid_arc(self):
        for sign in (1., -1.):
            center = np.array([sign*.038, -.043, 1.47])
            pts = np.array([[.012,-.031,.01],[.012,-.031,-.01],[.041,.021,.009]]) + center
            result = bend(pts, center[1:], [-.002,.002,0.], .012)
            np.testing.assert_array_equal(pts[:,0],result[:,0])
            np.testing.assert_array_equal(pts[2],result[2])
            np.testing.assert_allclose(np.linalg.norm(result-center,axis=1),
                                       np.linalg.norm(pts-center,axis=1),atol=1.e-12)
            self.assertLess(result[0,2], pts[0,2])
            self.assertGreater(result[1,2], pts[1,2])

    def test_wrong_lid_region(self):
        p = [[0.,-.09,1.47],[.023,0.,1.5]]
        for offset in ([.001,.001], [np.nan,0.], [.001]):
            with self.assertRaises(ValueError):
                bend(p,[-.05,1.47],offset,.01)

    def test_cut(self):
        t=np.linspace(0,2*np.pi,100)
        q=np.array([44*np.cos(t),-3-49*np.sin(t),np.full_like(t,-55.)]).T
        v=field(q*.001,self.cfg)
        np.testing.assert_allclose(v*1000,q*[.93,.91,.9]+[0.,2.,0.],atol=1.e-7)

if __name__=='__main__':unittest.main()
