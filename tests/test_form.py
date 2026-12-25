"""1.6의 원화 분류와 형상 근거 검사. 인계본과 실제 작업지는 수정하지 않는다."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment, plan
environment.use_library()
from scripts.base import ROOT, Problem, safe, read, write
from scripts.form import contract, intake

import numpy as np
from scripts.validation.metrics import box_mask
from test_quality import design
from scripts.form import comparison, shape, finish, attachments, states, provenance, lips
from scripts.candidates import geometry
from test_candidates import patch_mesh


def study():
    m, p = design()
    m.update(appearance=1, candidates=2, form=dict(version=1, sources=["illustration"]))
    p.update(appearance=1, candidates=dict(version=2, face=False, reason=""),
             form=contract.defaults(["illustration"], version=1))
    return m, p


class Intake(unittest.TestCase):
    def test_types(self):
        self.assertEqual(contract.source_types("character", 2), ["illustration"] * 2)
        self.assertEqual(contract.source_types("prop", 1), ["measured"])
        self.assertEqual(contract.source_types("character", 2, ["measured"]), ["measured"] * 2)
        with self.assertRaises(Problem):
            contract.source_types("character", 3, ["illustration", "measured"])
        m, p = study()
        self.assertEqual(plan.coverage(plan.validate(m, p))["form"]["dimensions"], "not_measured")
        p["form"]["sources"][0] = "measured"
        with self.assertRaises(Problem):
            plan.validate(m, p)
        m, p = study()
        for group, key in ((m, "form"), (p, "form"), (p, "candidates")):
            keep = group.pop(key)
            with self.assertRaises(Problem):
                plan.validate(m, p)
            group[key] = keep
        m["candidates"] = 1
        with self.assertRaises(Problem):
            plan.validate(m, p)

    def test_mixed_reference_measurement(self):
        _, p = study()
        v = p["views"][0]
        p["form"]["sources"].append("measured")
        p["views"].append(dict(v, image=2, id="side"))
        a = np.zeros((120, 160), dtype=bool)
        a[40:80, 20:81] = True
        error = box_mask(a, np.roll(a, 30, axis=1), v, p)
        self.assertFalse(error["passed"])
        good = box_mask(a, a, v, p)
        row = dict(views=dict(front=error, side=good), landmarks={"front/tip": {"passed": False}},
                   details={"mark": {"passed": False}}, motion=True, clearance=True, functional={})
        stage = dict(views=["front", "side"])
        intake.adjudicate(p, stage, row)
        self.assertTrue(row["passed"])
        self.assertFalse(row["views"]["front"]["passed"])
        self.assertEqual(row["reference"]["differences"], ["outline/front", "pin/front/tip", "detail/mark"])
        row["views"]["side"] = dict(error)
        intake.adjudicate(p, stage, row)
        self.assertFalse(row["passed"])
        row["views"]["side"] = good
        row["functional"] = {"rig": False}
        intake.adjudicate(p, stage, row)
        self.assertFalse(row["passed"])
        with self.assertRaises((ValueError, AssertionError)):
            box_mask(a, np.zeros_like(a), v, p)

    def test_projection_is_advisory(self):
        m, p = study()
        r = dict(id="iris", kind="line", view="front", note="홍채 색의 가로 간격", xy=[20, 45],
                 end=[100, 45], feature="iris")
        p["form"]["observations"] = [r]
        plan.validate(m, p)
        for name, yaw in [("left", 45), ("right", -45)]:
            base = p["views"][0]
            p["views"].append(dict(base, id=name, camera=dict(base["camera"], yaw=yaw)))
            p["form"]["observations"].append(dict(r, id=name, view=name, end=[90, 45]))
        row = intake.paired_features(p)["iris"]
        self.assertAlmostEqual(row["same_points"], 2 ** -.5)
        self.assertAlmostEqual(row["observed"], .875)
        p["views"][1]["camera"]["distance_m"] = 2
        self.assertEqual(intake.paired_features(p), {})
        self.assertIsNone(intake.envelope({45: .1, 90: .1}))
        bounds = intake.envelope({0: .1, 45: .1, 90: .1, 135: .1})
        self.assertLess(bounds["min_mm"], 100)
        self.assertGreater(bounds["max_mm"], 100)
        self.assertTrue(intake.envelope({0: .001, 45: .1, 90: .001})["conflict"])

    def test_body_and_keys(self):
        m, p = study()
        f = p["form"]
        f["expressions"] = {"open": {"cover": ["Jaw"]}}
        plan.validate(m, p)
        f["expressions"]["smile"] = {"cover": ["Jaw"]}
        with self.assertRaises(Problem):
            plan.validate(m, p)
        f["expressions"].pop("smile")
        f["body"].update(mode="morph", reason="구두용 변형 해제", weights={"core": {"Feet": 1}})
        with self.assertRaises(Problem):
            plan.validate(m, p)
        p["wardrobe"] = True
        p["stages"][-1]["checks"].append("garment")
        plan.validate(m, p)
        f["protected"].append(dict(id="face", part="core", vertices=[1, 1], max_mm=.01))
        with self.assertRaises(Problem):
            plan.validate(m, p)


class Candidates(unittest.TestCase):
    def setUp(self):
        self.p, _, self.e, _ = patch_mesh()
        self.region = geometry.Region(self.p, self.e, np.ones(len(self.p), bool), np.zeros(len(self.p),bool), {})
        self.req = shape.prepare(dict(profile="face", settings={}, object="Skin", recipes={}))

    def test_profiles_and_fields(self):
        recipes = self.req["recipes"]
        self.assertEqual(len(recipes), 4)
        self.assertEqual(recipes["cand_01"], [])
        lead = dict(profile="finger", settings=dict(focus=[1, 3, 5]), object="Stem",
                    recipes={str(i): v for i, v in enumerate(geometry.alternatives("finger"))})
        request = shape.prepare(lead)
        self.assertEqual(request["settings"]["focus"], [1,3,5])
        new = shape.append(request, [("구조축과 굵기를 조합", [dict(axis="depth", amount=.4),
                                                      dict(axis="straighten", amount=-.15)])])
        self.assertEqual(len(new["recipes"]), 5)
        self.assertEqual(len(request["recipes"]), 4)
        with self.assertRaises(Problem):
            shape.append(new, [("다른 이름만", new["recipes"]["cand_05"])])
        x = self.region.move(self.p, new["recipes"]["cand_05"])
        self.assertGreater(float(abs(x - self.p).max()), 0)
        with self.assertRaises(Problem):
            shape.focus_mask(self.region, {"focus":[5,5,6]})

    def test_legacy_axis_pair_does_not_reset_face_focus(self):
        steps = geometry.alternatives("face")
        def prepared(**values):
            return shape.prepare(dict(profile="face", object="Skin", settings=dict(axes=steps[-1], **values),
                                      recipes={str(i):row for i,row in enumerate(steps)}))
        self.assertEqual(prepared()["settings"]["focus"], "lower_face")
        self.assertEqual(prepared(focus="region")["settings"]["focus"], "region")

    def test_support_binding(self):
        tri = np.array([[[0.,0,0],[1.,0,0],[0.,1,0]]])
        weights = attachments.weights(tri, np.array([[.4,.1,0]]))
        np.testing.assert_allclose(weights, [[.5,.4,.1]])
        move = np.array([[0,0,1.],[1.,0,0],[0,0,0]])
        np.testing.assert_allclose(attachments.follow(move, np.array([[0,1,2]]), weights), [[.4,0,.5]])
        with self.assertRaises(Problem):
            attachments.weights(tri, np.array([[2.,.1,0]]))
        with self.assertRaises(Problem):
            attachments.weights(tri*0, np.zeros((1,3)))

    def test_focus_identity_and_signed_zero(self):
        a = np.array([[0.,0,0],[1.,0,0],[0.,1,0],[0,0,4]], dtype="f4")
        b = a.copy()
        b[3,0] = 1.
        b[0,1] = -0.
        self.assertNotEqual(geometry.signature(a[:3]), geometry.signature(b[:3]))
        self.assertFalse(comparison.pairs(dict(a=a[:3], b=b[:3]))["a/b"]["distinct"])
        self.assertTrue(comparison.pairs(dict(a=a, b=b))["a/b"]["distinct"])
        # 20개 표본의 실제 19번째 거리. 서로 다른 NumPy 보간을 사용하지 않는다.
        u = np.arange(60, dtype="f4").reshape(-1,3)
        v = u.copy()
        v[:,1] += np.arange(20)
        self.assertEqual(comparison.pairs(dict(u=u,v=v))["u/v"]["p95_mm"], 18000.)

    def test_finalize_does_not_accept_one_changed_point(self):
        start = self.p.copy()
        after = start + .01
        unrelated = start.copy()
        unrelated[1,0] -= .01
        with self.assertRaises(Problem):
            finish.trace(start, after, unrelated)
        summary = finish.trace(start, after, after.copy())
        self.assertEqual(summary["choice_to_finish"]["peak_mm"], 0)
        self.assertEqual(finish.trace(start, start, after)["retained_points"], 0)

    def test_quartet_and_swap(self):
        root = safe(ROOT, "runtime/transient")
        root.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=root) as cache:
            d = Path(cache)
            req = dict(labels={f"V{i}": f"c{i}" for i in range(1,6)})
            obs = dict(eligible={v:v!="V5" for v in req["labels"]})
            row = dict(seal="round1", observed={"observation.json":"observed1"})
            evidence = comparison.draft(req, row, obs)
            evidence["pairs"] = {key: "시험 두 안의 표면 차이 " + key for key in evidence["pairs"]}
            write(d/"observation.json", obs)
            cards = {k:dict(valid=True) for k in req["labels"].values()}
            write(d/"samples.json",dict(cards=cards))
            pairs = comparison.pairs({f"c{i}": self.p + i*.1 for i in range(1,6)})
            write(d/"pairs.json",dict(pairs=pairs))
            def check(choice="c1"):
                comparison.qualify(d,req,row,evidence,choice)
            check()
            check("c4")
            with self.assertRaises(Problem):
                check("c5")
            evidence["observation"] = "observed0"
            with self.assertRaises(Problem):
                check()
            evidence["observation"] = "observed1"
            pairs["c2/c3"]["distinct"] = False
            write(d/"pairs.json",dict(pairs=pairs),replace=True)
            with self.assertRaisesRegex(Problem,"같은 선택지"):
                check()
            cards["c3"]["valid"] = False
            write(d/"samples.json",dict(cards=cards),replace=True)
            with self.assertRaisesRegex(Problem,"기술 검사"):
                check()


class MouthAndState(unittest.TestCase):
    def setUp(self):
        self.xyz = np.array([[-.02,0,0],[0,0,0],[.02,0,0]],float)
        self.rule = dict(id="Lips", upper={"part":"Top","vertices":[0,1,2]},
                         lower={"part":"Bottom","vertices":[0,1,2]}, up=[0,0,1],
                         max_closed_mm=.5, min_open_mm=5.)

    def test_common_path_is_shared(self):
        data = self.xyz + [0,-.003,.002]
        a = lips.line_binding(data, self.xyz, [0,1,2], 5.)
        b = lips.line_binding(data - [0,0,.004], self.xyz, [0,1,2], 5.)
        delta = np.array([[1.,2,3],[2.,3,4],[3.,4,5]])
        np.testing.assert_allclose(attachments.follow(delta,*a[:2]), attachments.follow(delta,*b[:2]))
        np.testing.assert_allclose(attachments.follow(delta,*a[:2]),delta)
        with self.assertRaises(Problem):
            lips.line_binding(data,self.xyz,[0,1,2],1.)
        with self.assertRaises(Problem):
            lips.line_binding(data,self.xyz*0,[0,1,2],5.)

    def test_closed_open_and_inverted(self):
        lips.validate([self.rule], {"Top","Bottom"})
        pos = dict(Top=self.xyz, Bottom=self.xyz.copy())
        self.assertTrue(lips.gaps(self.rule, pos, "rest")["passed"])
        self.assertFalse(lips.gaps(self.rule, pos, "open_100")["passed"])
        pos["Bottom"][1,2] -= .01
        self.assertTrue(lips.gaps(self.rule, pos, "open_100")["passed"])
        self.assertFalse(lips.gaps(self.rule, pos, "return")["passed"])
        pos["Bottom"][0,2] = .005
        self.assertFalse(lips.gaps(self.rule, pos, "open_12")["passed"])

    def test_roles_and_explicit_weight_map(self):
        from types import SimpleNamespace
        form = contract.defaults(["illustration"])
        form["expressions"]["open"] = {"Top":["LiftLip"], "Bottom":["DropLip"]}
        p = dict(form=form)
        def part(key,name):
            return [SimpleNamespace(node=key, targets={name:{}, "Adjust":{}}, weights=[0.,0.])]
        g = SimpleNamespace(parts={"Top":part(1,"LiftLip"),"Bottom":part(2,"DropLip")})
        self.assertEqual(states.expressions(g,p)["open"], {"1":[1.,0.], "2":[1.,0.]})
        body = dict(weights={"Bottom":{"Adjust":1}},supports=[])
        self.assertEqual(states.body_weights(g, body, ["Bottom"]), {"2":[0.,1.]})
        self.assertEqual(g.parts["Bottom"][0].weights,[0.,0.])
        with self.assertRaises(Problem):
            states.body_weights(g, body, ["Top"])
        g.parts["Top"]=part(1,"Other")
        with self.assertRaises(Problem):
            states.expressions(g,p)

    def test_sheets(self):
        from tools.geometry.sheets import partitions
        a = np.full((200, 300, 4),255,dtype=np.uint8)
        a[20:130,13:157,:3]=0
        a[20:130,168:260,:3]=10
        result=partitions(a,[2,2],[.7],[.54])
        self.assertEqual(len(result),4)
        self.assertTrue(157 <= result[0]["crop"][2] <= 168)
        self.assertFalse(result[1]["empty"])
        self.assertTrue(result[2]["empty"])
        with self.assertRaises(Problem):
            partitions(a,[2,2],[.5],[.3,.7])


class Versions(unittest.TestCase):
    def test_body_can_have_inert_auxiliary_but_needs_real_transition(self):
        from unittest.mock import patch
        root = safe(ROOT,"runtime/transient")
        root.mkdir(parents=True,exist_ok=True)
        f = contract.defaults(["illustration"])
        f["body"].update(mode="morph", reason="접지 복원", weights={"Stand":{"Bare":1.}, "Marker":{"Bare":1.}})
        params = dict(form=f)
        data = dict(states=dict(body=["Stand","Marker"]))
        def positions(_, name, overrides):
            return np.full((4,3), .01 if name=="Stand" and name in overrides else 0.)
        with TemporaryDirectory(dir=root) as cache, patch.object(states,"samples", positions):
            d = Path(cache)
            np.savez(d/"mapping.npz")
            values = states.evaluate(d, None, params, data)
            self.assertEqual([r["effective"] for r in values["keys"]],[True,False])
            self.assertTrue(values["passed"])
            del f["body"]["weights"]["Stand"]
            with self.assertRaisesRegex(Problem,"몸체 변화"):
                states.evaluate(d, None, params, data)

    def test_explicit_transition_names(self):
        from tools.review.variants import weights
        self.assertEqual(weights(["Foot=1", "Relax=.5"], ["Foot", "Relax"]), {"Foot":1., "Relax":.5})
        for case in (["Bare=1"], ["Relax=nan"], ["Relax=1", "Relax=0"], ["Relax=1.2"]):
            with self.assertRaises(Problem):
                weights(case, ["Foot", "Relax"])

    def test_only_exact_old_tool_set(self):
        revisions = read(ROOT,"scripts/compatibility/source_1_5.json")
        current = dict(job_files={"source/head.py":"a"},tools={k:v["current"] for k,v in revisions.items()})
        old = dict(job_files=dict(current["job_files"]),tools={k:v["previous"] for k,v in revisions.items()})
        self.assertTrue(provenance.same_source({},old,current))
        self.assertFalse(provenance.same_source({"form":{}},old,current))
        modified = deepcopy(old)
        modified["job_files"]["source/head.py"] = "b"
        self.assertFalse(provenance.same_source({},modified,current))
        old["tools"]["scripts/plan.py"] = current["tools"]["scripts/plan.py"]
        self.assertFalse(provenance.same_source({},old,current))

    def test_body_protection_and_ring(self):
        p = np.array([[0,0,0],[1,0,0],[1,0,1],[0,0,1],[0,0,0]],float)
        ids = np.array([0,1,2,3,0])
        changed = p.copy()
        changed[-1,1] += .02
        spec = dict(id="jaw",part="Post",vertices=[0,1],max_mm=.1)
        self.assertFalse(states.protect(p, changed, ids, spec)["passed"])
        bands = dict(id="hip",axis=[0,0,1],front=[0,-1,0],rings=[[0,1,2,3]])
        with self.assertRaisesRegex(Problem,"분할점"):
            states.bands(changed, ids, bands)
        self.assertEqual(states.bands(p, ids, bands)[0]["widths_mm"],[1000.,1000.])


if __name__ == "__main__":
    unittest.main()
