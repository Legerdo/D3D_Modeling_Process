"""전신 옷과 모발에 적용하는 여유의 보호 범위."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
use_library()
import numpy as np
from tools.geometry.layer_motion import check,shapes


class TestLayerMotion(unittest.TestCase):
    def setUp(self):
        self.plan=dict(stages=[dict(id=title,parts=[dict(id=obj)]) for title,obj in
                               [('head','Face'),('body','Skin'),('clothes','Sleeve'),('hair','Plait')]])
        self.q=dict(parts=['Sleeve','Plait'],driver='raise',activation=[.35,.8],x_mm=[10,40],
                    y_mm=[60,20],z_mm=[80,100],offset_mm=[4.,0.,1.])

    def test_clothes_share(self):
        self.assertEqual(check(self.plan,[self.q]),['Sleeve','Plait'])
        pts=np.array([[-.1,0,.12],[0.,0.,.12],[.1,0,.12]])
        a,b=[shapes(pts,np.zeros(3),x,[self.q])for x in self.q['parts']]
        for key in a:np.testing.assert_array_equal(a[key],b[key])
        np.testing.assert_allclose(sum(a.values()),[[-.004,0,.001],[0,0,0],[.004,0,.001]])

    def test_boundaries(self):
        for wrong in (dict(parts=['Skin']),dict(parts=['Sleeve','Sleeve']),dict(parts=['Face']),
                      dict(activation=[-.1,.4]),dict(driver='manual')):
            with self.assertRaises(ValueError):check(self.plan,[dict(self.q,**wrong)])
        with self.assertRaises(ValueError):shapes(np.zeros((2,3)),np.zeros(3),'Sleeve',[self.q])

    def test_join_larger_and_smaller_edges(self):
        from tools.geometry.stitch_band import spread
        def ring(n,h):
            a=np.arange(n)*2*np.pi/n
            return np.c_[np.cos(a)*.03,np.sin(a)*.04,np.full(n,h)]
        top=ring(80,.312)
        sleeve=ring(48,.265)
        band=spread(top,sleeve,10,.07)
        self.assertEqual(band.shape,(10,48,3))
        np.testing.assert_allclose(band[-1],sleeve,atol=1.e-9)
        self.assertTrue((np.diff(band[:,:,2],axis=0)<0).all())
        with self.assertRaises(ValueError):
            spread(sleeve,top,10,.07)

    def test_space_time(self):
        from tools.geometry.action_space import stance, sine_angle
        a=stance(945,1,10.,18.)
        b=stance(945,-1,10.,18.)
        np.testing.assert_allclose(a[[0,424,464,944]],[0.,-10.,18.,0.])
        np.testing.assert_allclose(b[[0,424,464,944]],[0.,-18.,10.,0.])
        # 40프레임의 최소 교차 폭 0.29, 두 자세 차 28도. cubic smoothstep의 최대 기울기는 1.5다.
        limit=1.5*(10.+18.)/(40.*.29)
        for values in (a,b):
            self.assertGreaterEqual(float(values.min()),-18.)
            self.assertLessEqual(float(values.max()),18.)
            self.assertLessEqual(float(abs(np.diff(values)).max()),limit)
        val=sine_angle(np.array([np.eye(3),np.diag([-1.,-1.,1.])]))
        np.testing.assert_allclose(val,[0.,180.])

    def test_toes_finish_as_foot_plants(self):
        from tools.geometry.action_space import toe_progress
        from tools.geometry import yoga,dynamic_pose,strides
        for axis,name in enumerate(("l","r")):
            active=toe_progress(945,name)
            self.assertGreaterEqual(active.min(),0.)
            self.assertLessEqual(active.max(),1.)
            self.assertEqual(active[424],1.)
            self.assertEqual(active[464],1.)
            self.assertEqual(active[0]+active[-1],0.)
            for frame in range(395,490):
                pose=dynamic_pose.yoga_body(frame,strides.gesture("Yoga",frame),{})
                if yoga.posture(frame)[0].key.startswith("side_"):
                    self.assertAlmostEqual(active[frame]*37.,abs(pose.feet[axis].yaw))
                else:
                    self.assertEqual(active[frame],0.)

    def test_predictor_checks_both_legs(self):
        from tools.geometry.side_fit import choose
        goal=dict(knee_deg=45.,extended_deg=10.)
        def pair(w):
            return [[58.,7.],[54.,12. if w<.265 else 8.]]
        out=choose(pair,.255,goal)
        self.assertEqual(out['width'],.265)
        self.assertEqual(choose(pair,.27,goal)['width'],.27)
        with self.assertRaises(ValueError):
            choose(lambda _: [[44.,4.],[50.,7.]],.255,goal)
        with self.assertRaises(ValueError):
            choose(lambda _: [[52.,np.nan],[45.,6.]],.255,goal)

    def test_cloth_uses_the_same_gesture_once(self):
        from tools.geometry import action_fit, strides, dynamic_pose
        before=strides.gesture
        settings=dict(greeting='SeparateHop',armhole_parts=['Sleeve'],motion_style='active')
        with action_fit.programs(settings):
            self.assertEqual(strides.gesture("Walk",7),before("Walk",7))
            self.assertEqual(strides.gesture("SeparateHop",21),dynamic_pose.greeting(21,settings))
            self.assertEqual(strides.gesture("Yoga",424),
                             dynamic_pose.yoga_body(424,before('Yoga',424),settings))
        self.assertIs(strides.gesture,before)
        self.assertNotIn("SeparateHop",strides.LENGTHS)

    def test_failed_fit_restores_original(self):
        from tools.geometry import action_fit, strides
        origin=strides.gesture
        with self.assertRaisesRegex(RuntimeError,"fixture"):
            with action_fit.programs(dict(greeting='OtherHop',sash={'parts':['Ribbon']})):
                raise RuntimeError("fixture")
        self.assertIs(strides.gesture,origin)

if __name__=='__main__':unittest.main()
