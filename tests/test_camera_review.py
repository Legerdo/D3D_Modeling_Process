"""렌즈, 투영행렬, 배율과 시점 간 혼동이 검사를 통과하지 않는지 확인한다."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.reference import projection as check
from scripts.base import ROOT


def example(distance=None):
    cam = dict(target_m=[0,0,1.25], span_m=.5, yaw=0., elevation=0., distance_m=distance)
    view = dict(id="head", level="head", pose="rest", camera=cam, crop=[0,0,160,240], image=1)
    plan = dict(views=[view], primary="head", limits={"front_size":.03})
    d = distance or 3.
    matrix = [[1.,0.,0.,0.],[0.,0.,-1.,-d],[0.,1.,0.,1.25],[0.,0.,0.,1.]]
    shot = dict(name="CAM_Compare_head",projection="ORTHO" if distance is None else "PERSP",
                sensor=[36.,36.,"AUTO"],lens=72.*distance if distance else 50.,locked=True,span=.5,
                shift=[0.,0.],pixel_aspect=[1.,1.],resolution=[160,240],factor=100,border=False,matrix=matrix)
    return plan, {"views":{"head":shot}}


class CameraReview(unittest.TestCase):
    def test_consistent_scale_is_not_identical_crop(self):
        plan, _ = example()
        new = copy.deepcopy(plan["views"][0])
        new.update(id="side",crop=[120,0,300,480])
        new["camera"].update(yaw=90.,span_m=1.)
        plan["views"].append(new)
        report = check.registration(plan)
        self.assertEqual(report["conflicts"],[])
        self.assertEqual(report["horizontal"][0]["spread"],0.)
        self.assertEqual(report["views"]["head"]["basis"],"추정")
        new["camera"]["target_m"][2] += .2
        self.assertTrue(check.registration(plan)["conflicts"])
        new["camera"]["target_m"][2] -= .2
        new["camera"]["distance_m"] = 2.
        self.assertTrue(check.registration(plan)["conflicts"])
        new["camera"].update(projection="orthographic",basis="도면")
        with self.assertRaisesRegex(ValueError,"투영과 등록"):
            check.registration(plan)

    def test_camera_position_sensor_scale_and_lens(self):
        for distance in (None,1.):
            plan, actual = example(distance)
            report = check.registration(plan)
            check.validate_lock(plan,actual,report)
            for field, value in (("sensor",[35.,36.,"AUTO"]),("shift",[.05,0.]),("span",.6),
                                 ("locked",False),("projection","PERSP" if distance is None else "ORTHO")):
                changed = copy.deepcopy(actual)
                changed["views"]["head"][field]=value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    check.validate_lock(plan, changed, report)
            for i,j in ((0,0),(1,3),(2,3),(2,1)):
                changed=copy.deepcopy(actual)
                changed["views"]["head"]["matrix"][i][j]+=.01
                with self.assertRaises(ValueError):
                    check.validate_lock(plan,changed,report)
            actual["views"]["head"]["lens"] += 1.
            if distance:
                with self.assertRaisesRegex(ValueError,"렌즈"):
                    check.validate_lock(plan,actual,report)
            else:
                check.validate_lock(plan,actual,report)

    def test_matrix_catches_perspective_swap_at_exact_same_scale(self):
        a=[4.,0.,0.,0.,0.,4.,0.,0.,0.,0.,-.01,0.,0.,0.,-.1,1.]
        b=list(a)
        b[11],b[15]=-1.,0.
        vfov=math.degrees(2.*math.atan(.25))
        check.matrix(a,None,.5,0.)
        check.matrix(b,1.,.5,vfov)
        for record in ((a,1.,.5,vfov),(b,None,.5,0.),(a,None,1.,35.),(b,1.,.5,35.)):
            with self.assertRaises(ValueError):
                check.matrix(*record)
        for index in (3,5,8,9,12,13,15):
            bad=list(a)
            bad[index]+=.02
            with self.assertRaises(ValueError):
                check.matrix(bad,None,.5,0.)

    def test_primary_and_optional_views(self):
        from unittest.mock import patch
        plan, _ = example()
        a=[4.,0.,0.,0.,0.,4.,0.,0.,0.,0.,-.01,0.,0.,0.,-.1,1.]
        base=dict(id="face_base_000",category="face",projection=a,center=[0,1,0],distance_m=None,span_m=.5,vfov=35.)
        with patch.object(check,"read",return_value={"shots":[base,dict(base,center=[1,1,0])]}):
            with self.assertRaisesRegex(ValueError,"중심"):
                check.appearance(ROOT)
        with patch.object(check,"read",return_value={"shots":[dict(base,category="gaze")]}):
            with self.assertRaisesRegex(ValueError,"보조"):
                check.appearance(ROOT)


if __name__=="__main__":
    unittest.main()
