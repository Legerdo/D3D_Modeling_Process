"""표정 결합의 재현·누락·한계 검사. 실제 가동과 장착 교차는 gaze_smoke.py에서 검사한다."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import environment
environment.use_library()
import numpy as np

from scripts.base import Problem
from scripts.gaze import contract
from tools.geometry import brows, expressions, mouth
from tools.review import gaze_cross, face_detail, oral


def rig():
    g=contract.defaults()
    g["limits_deg"] = dict(left=16,right=12,up=9,down=7)
    g["lids"] = {"Skin":{side:dict(blink=["%s_%d"%(side,i)for i in range(4)],
                                             up=side+"Up",down=side+"Down") for side in "LR"}}
    table={}
    for side in "LR":
        keys=[["Aim"+str(i)+str(j)+side,i,j]for i in (-1,0,1) for j in (-1,0,1) if i or j]
        table[side]=dict(part="Curve"+side,mapping=keys,steps=1)
    roles=dict(smile={"Rim":["Curve"]},open={"Rim":["Gap"]})
    pack=expressions.prepare(dict(gaze=g),table,roles,dict(L=dict(Skin="HappyEnd")))
    return g,pack


class Controls(unittest.TestCase):
    def test_local_width_and_direction(self):
        p=np.array([[.02,-.07,.03],[.035,-.07,.036],[.05,-.07,.032]])
        a=brows.shape(p,"L",1,-1)
        self.assertGreater(a[0,2],p[0,2])
        self.assertLess(a[-1,2],p[-1,2])
        np.testing.assert_allclose(brows.shape(p*2.4,"L",1,-1),2.4*a)
        mirror=[-1,1,1]
        np.testing.assert_allclose(brows.shape(p*mirror,"R",1,-1),a*mirror)
        with self.assertRaises(ValueError):
            brows.shape(p,"L",0,0,along=[0,1,1.2])

    def test_falling_brow_preserves_thickness_and_unrelated_keys(self):
        axis=np.linspace(0.,1.,21)
        rail=.034-.011*axis+.005*np.sin(np.pi*axis)
        arched=np.vstack([np.column_stack([.018+.043*axis,-.06+axis*.003,rail+b])
                          for b in (-.001,.001)])
        t=np.tile(axis,2)
        softened=brows.soften_peak(arched,t,.5,-1.,.86)
        self.assertGreater(rail.argmax(),0)
        self.assertEqual(softened[:len(axis),2].argmax(),0)
        np.testing.assert_allclose(softened[:,:2],arched[:,:2])
        np.testing.assert_allclose(softened[len(axis):]-softened[:len(axis)],arched[len(axis):]-arched[:len(axis)])
        np.testing.assert_allclose(softened[t==1],arched[t==1])
        np.testing.assert_allclose(brows.soften_peak(3*arched,t,.5,-1.,.86),3*softened)
        for a,b in ((0,0),(1,1),(-1,.5),(0,-1),(1,0),(-1,-1)):
            np.testing.assert_array_equal(brows.soften_peak(arched,t,a,b,.86),arched)
        with self.assertRaises(ValueError):
            brows.shape(arched,"L",.5,-1,falling=.86)
        with self.assertRaises(ValueError):
            brows.soften_peak(arched,t,.5,-1.,1.3)

    def test_actual_surface_and_interpolation(self):
        class Plane:
            def ray_cast(self,origin,dir_):
                return [origin[0],0.,origin[2]],SimpleNamespace(y=-1.),0,1.
            def find_nearest(self,p):
                return [p[0],0.,p[2]],[0.,-1.,0.],0,abs(p[1])
        points=np.array([[.01,-.0005,.02],[.03,-.0006,.02],[.05,-.0009,.02]])
        s=brows.samples(Plane(),points,"L")
        self.assertEqual(len(s["mapping"]),24)
        for p in s["positions"].values():
            np.testing.assert_allclose(points[:,1],p[:,1])
        w=brows.weights(s["mapping"],-.65,.84,2)
        self.assertAlmostEqual(sum(w.values()),1.)
        self.assertLessEqual(sum(v>0 for v in w.values()),4)
        self.assertEqual(sum(brows.weights(s["mapping"],0,0,2).values()),0.)

    def test_unequal_axes_and_unavailable_shapes(self):
        g,pack=rig()
        preset=pack["presets"]["wink"]
        _,_,d=expressions.command(g,pack,preset["v"])
        self.assertEqual(d["Skin"]["R_3"],1.)
        self.assertEqual(d["Skin"]["L_3"],0.)
        self.assertGreater(d["Rim"]["Curve"],.5)
        self.assertIn("pucker",pack["presets"]["talkU"]["missing"])
        self.assertEqual(expressions.command(g,pack,pack["presets"]["glare"]["v"])[1],9)
        self.assertEqual(expressions.command(g,pack,pack["presets"]["sad"]["v"])[1],-7)
        _,_,d=expressions.command(g,pack,pack["presets"]["laugh"]["v"])
        self.assertEqual(d["Skin"]["HappyEnd"],1)
        self.assertEqual(d["Skin"]["L_3"],1)

    def test_brow_keys_not_guessed_from_object_names(self):
        single=lambda s:SimpleNamespace(targets={f"Brow_In{i}_Tail{t}_{s}":{} for i in ["Rest","Up1","Down1"]
                                                  for t in ["Rest","Up1","Down1"] if i!=t or i!="Rest"})
        parts={"Ribbon":[single("L")],"Rim":[single("R")]}
        model=SimpleNamespace(parts=parts)
        self.assertEqual(expressions.mapping(model)["L"]["part"],"Ribbon")
        parts["Ribbon"][0].targets.pop("Brow_InUp1_TailUp1_L")
        with self.assertRaises(Problem): expressions.mapping(model)

    def test_lip_changes_follow_same_support(self):
        points=[[.1,.3,.1,.2],[-.45,.05,-.05,.1]]
        v=expressions.coupled_clearance(points,.05,[[0,1,2]])
        np.testing.assert_allclose(v,[.5,.5,.5,0.])
        with self.assertRaises(Problem):
            expressions.coupled_clearance(points,.05,[[0,1],[1,2]])

    def test_mouth_gap_uses_depth_split_and_signed_height(self):
        rule = dict(id="Slot", upper=dict(part="Arc",vertices=[0,1,2]),
                    lower=dict(part="Arc",vertices=[3,4,5]), up=[0,0,1],
                    max_closed_mm=.12, min_open_mm=5.)
        xyz = np.array([[x,0.,z] for z in (.00004,-.00004) for x in (-.01,0,.01)])
        split = np.zeros(6)
        def test(key, role="pose"):
            return face_detail.measure_line(rule,{"Arc":xyz},{"Arc":split},dict(id=key,role=role))["passed"]
        self.assertTrue(test("rest","rest"))
        xyz[1,1]=.00055
        self.assertFalse(test("pose_talkEnd"))
        xyz[1,1]=0.
        split[2]=.08
        self.assertFalse(test("pose_laugh"))
        split[2]=0.
        xyz[4,2]-=.003
        self.assertFalse(test("open_up","open"))
        xyz[4,2]-=.003
        self.assertTrue(test("open_up","open"))
        xyz[2,2]-=.001
        self.assertFalse(test("between_glare_closed"))

    def test_distinct_and_hidden_brow_failures(self):
        ref={}
        points=np.zeros((8,3))
        info=dict(skin_hits=0,trim_hits=0,vertices=8,reversed_points=0)
        def error(x,label):
            peak,difference=face_detail.brow_motion(points+x,points,ref,label)
            return gaze_cross._brow_error(label,dict(info,moved_mm=peak,inner_tail_difference_mm=difference))
        self.assertTrue(error(0.,"pose_inner"))
        self.assertFalse(error(1.,"pose_inner"))
        self.assertTrue(error(1.,"pose_outer"))
        self.assertFalse(error(1.5,"pose_outer"))
        info["reversed_points"]=8
        self.assertTrue(error(2.,"pose_far"))

    def test_cycle_recomputes_weights_instead_of_combining_end_shapes(self):
        g,pack=rig()
        midpoint=dict(expressions.transitions(pack))["laugh_talkA"]
        _,_,actual=expressions.command(g,pack,midpoint)
        self.assertAlmostEqual(actual["Rim"]["Gap"],.865)
        self.assertAlmostEqual(actual["Skin"]["L_1"],.92)
        self.assertAlmostEqual(actual["Skin"]["L_3"],0.)
        self.assertEqual(actual["Skin"]["HappyEnd"],0.)
        names,limited=gaze_cross.coverage(dict(expressions={"smile":{}},face=pack))
        self.assertEqual(names,["open"])
        self.assertEqual(limited["talkU"],["pucker"])

    def test_surface_gap_is_covered_without_changing_the_neutral(self):
        w=np.array([[0,0,0],[1,0,0],[1,1,0],[.5,1,1],[1,1,1]])
        observed=np.array([[.3,.3,.3],[.2,.08,.3],[.1,.1,.25],[-.05,.15,.29],[-.21,-.14,.22]])
        correction=mouth.share_depth(w,observed,.08,preference=[.75,0.,1.])
        new=observed+w@correction
        np.testing.assert_allclose(new[0],observed[0])
        np.testing.assert_allclose(correction[1],0.)
        self.assertTrue((new>=.08-1.e-9).all())
        self.assertTrue((correction>=0).all())
        with self.assertRaises(Problem):
            mouth.share_depth(w,observed,.5)
        with self.assertRaises(Problem):
            mouth.share_depth(w,observed,.08,preference=[0,0,0])

    def test_surface_overlap_differs_from_an_internal_cavity(self):
        neutral=dict(vertices=5,projected=5,minimum_mm=.2,hidden=0,hits=0)
        behind=dict(neutral,minimum_mm=-.2,hidden=2,hits=6)
        self.assertEqual(oral.classify(neutral,behind),"cut")
        self.assertEqual(oral.classify(neutral,dict(neutral,hits=1)),"cut")
        self.assertEqual(oral.classify(neutral,dict(neutral,projected=3)),"inspect")
        self.assertEqual(oral.classify(behind,behind),"inspect")
        self.assertEqual(oral.classify(neutral,neutral),"clear")

    def test_morph_endpoint_coverage_and_partial_records(self):
        spec=dict(oral={"inside":["Ink"]},targets={k:{"1":[1.]} for k in expressions.MOUTH[:-1]})
        records=list(oral.samples(spec))
        self.assertEqual(len(records),67)
        self.assertTrue(all(r["open"]==r["thrust"]==1 for r in records[-3:]))
        self.assertEqual([r["corner"] for r in records[-3:]],[.25,.5,.75])
        self.assertEqual(len(list(mouth.levels(spec["targets"],(0,.5,1)))),729)
        neutral=dict(vertices=3,projected=3,minimum_mm=.18,hidden=0,hits=0)
        rows=[dict(input=q,parts={"Ink":neutral.copy()})for q in records]
        block=dict(rows=rows,**oral.verdict(rows))
        oral.validate(block,spec)
        rows[-1]["parts"]["Ink"]["hits"]=1
        with self.assertRaises(Problem):oral.validate(block,spec)
        rows.pop()
        with self.assertRaises(Problem):oral.validate(block,spec)

    def test_layer_sampler_has_four_distinct_lid_stages(self):
        from tools.geometry import eyefit
        u=np.linspace(.05,.95,21)
        cfg=dict(line=[0,0.,6.,6.,.7,.7,0.],r=20.)
        spans=[]
        for close in (0.,.25,.5,.75,1.):
            upper,lower=eyefit.aperture(u,cfg,close)
            spans.append(float(np.max(upper-lower)))
        self.assertTrue(all(a>b for a,b in zip(spans,spans[1:])))
        self.assertEqual(spans[-1],0.)

    def test_expression_grid(self):
        g,pack=rig()
        s=dict(eyes={},expressions={"smile":{},"open":{}},wear=["Braid"],face=pack)
        cases=gaze_cross.phases(g,s)
        ids={r["id"]for r in cases}
        self.assertTrue({"smile_shut","smile_ne","open_down","mixed_half","wear_up","pose_far"}<=ids)
        self.assertEqual(len(cases),len(ids))
        self.assertEqual(gaze_cross._warn(g)[1],[])
        g["lids"]["Skin"]["L"]["blink"]=["one"]
        self.assertTrue(gaze_cross._warn(g)[1])
        s.update(expressions={},wear=[],face=None)
        self.assertEqual(len(gaze_cross.phases(g,s)),1)

    def test_weights_use_neutral_deltas(self):
        model=SimpleNamespace(by_node={1:"mask"},parts={"mask":[SimpleNamespace(weights=[0.,.2,.1])]})
        spec=dict(expressions={"smile":{"1":[0.,1.,.1]},"open":{"1":[0.,.2,1.]}})
        pose=dict(role="mixed",input=[0.,0.,.5])
        with patch.object(gaze_cross,"controls",return_value={"weights":{"1":[.5,.2,.1]}}):
            values=gaze_cross.combined(model,{},spec,pose,None)
        np.testing.assert_allclose(values["weights"]["1"],[.5,.6,.55])
        spec["expressions"]["smile"]["1"][0]=1.
        with patch.object(gaze_cross,"controls",return_value={"weights":{"1":[.5,.2,.1]}}):
            with self.assertRaises(Problem):
                gaze_cross.combined(model,{},spec,pose,None)


if __name__=="__main__":
    unittest.main()
