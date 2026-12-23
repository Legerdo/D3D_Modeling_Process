"""조형 영역, 판독과 보존 규칙의 양성·음성 시험. 실제 작업 사본을 수정하지 않는다."""

import io
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment

environment.use_library()
import numpy as np
from scripts.base import ROOT, read, sha, write, safe
from scripts.candidates import geometry as g, registry, commands, policy, gates
from scripts.candidates.board import board, lower_cheek


def patch_mesh():
    pts = np.array([(x / 10, 0.02 * x * x + 0.03 * z * z, z / 10) for z in range(-4, 5) for x in range(-4, 5)])
    faces = np.array([[i, i + 1, i + 10, i + 9] for i in range(72) if i % 9 != 8])
    edges = np.unique(np.sort(np.c_[faces.ravel(), np.roll(faces, -1, axis=1).ravel()], axis=1), axis=0)
    tri = np.vstack([faces[:, [0, 1, 2]], faces[:, [0, 2, 3]]])
    return pts, faces, edges, tri


class Shape(unittest.TestCase):
    def test_signed_cheek_at_common_height(self):
        a = np.zeros((100, 100), bool)
        a[:, 30:70] = True
        b = np.zeros_like(a)
        b[:, 26:66] = True
        guide = dict(mouth_z_m=0.4, eye_z_m=0.6)
        view = dict(
            level="head",
            crop=[0, 0, 100, 100],
            camera=dict(target_m=[0, 0, 0.5], span_m=1.0, elevation=0, distance_m=None),
        )
        result = lower_cheek(a, b, view, 0, guide)
        self.assertEqual((result["left_px"], result["right_px"]), (4, -4))
        view["camera"]["elevation"] = 90
        self.assertIsNone(lower_cheek(a, b, view, 0, guide))

    def setUp(self):
        self.p, self.f, self.e, self.t = patch_mesh()
        self.mask = abs(self.p[:, 0]) < 0.4
        self.fixed = g.index_mask(len(self.p), [40, 41], "시험")
        self.region = g.Region(self.p, self.e, self.mask, self.fixed, {})

    def test_control_and_unique(self):
        choices = [self.region.move(self.p, r) for r in g.alternatives("ornament")]
        self.assertEqual(len(set(map(g.signature, choices))), 4)
        np.testing.assert_array_equal(choices[0], self.p)

    def test_protected_and_morph(self):
        active = self.region.gain > 0
        for p in (self.p, self.p + [0, 0.02, 0.04]):
            q = self.region.move(p, g.alternatives("surface")[-1])
            np.testing.assert_array_equal(q[~active], p[~active])
            self.assertTrue(np.any(q[active] != p[active]))
            self.assertFalse(np.any(active[self.fixed | ~self.mask]))
            self.assertFalse(np.any(active[np.isclose(abs(self.p[:, 0]), 0.3)]))

    def test_axes_and_symmetry(self):
        xyz = self.p - [0, 0.4, 0]
        # 눈·볼의 변형은 앞뒤 축에서만 발생하고 목 아래나 이마까지 이어지지 않는다.
        area = g.Region(xyz, self.e, np.ones(len(xyz), bool), self.fixed, {})
        q = area.move(xyz, g.alternatives("face")[1])
        np.testing.assert_array_equal(q[:, [0, 2]], xyz[:, [0, 2]])
        self.assertGreater(np.max(q[:, 1] - xyz[:, 1]), 0)
        self.assertTrue(np.all(q[:, 1] >= xyz[:, 1]))
        self.assertTrue(np.all(q[xyz[:, 2] > 0.05] == xyz[xyz[:, 2] > 0.05]))

    def test_axis_orientation(self):
        np.testing.assert_allclose(g.frame([0, 0, 1], [0, -1, 0]), np.eye(3))
        with self.assertRaises(ValueError):
            g.frame([1, 0, 0], [1, 0, 0])
        rot = g.frame([1, 1, 0], [0, 0, -1])
        self.assertAlmostEqual(np.linalg.det(rot), 1.0)

    def test_custom_field(self):
        recipe = g.recipe("field", 1, dict(center_m=[0, 0.1, 0], radius_m=[0.4, 0.4, 0.4], offset_mm=[0, 2, 0]))
        result = self.region.move(self.p, [recipe])
        self.assertLessEqual(np.max(result - self.p), 0.00201)
        self.assertGreater(np.max(result - self.p), 0.0)
        with self.assertRaises(ValueError):
            g.recipe("field", 1, dict(center_m=[0, 0, 0], radius_m=[0, 0.4, 1], offset_mm=[0, 2, 0]))

    def test_compression_flip_and_real_edges(self):
        def measure(q):
            return g.measure(self.region, q, self.t, self.f.ravel(), np.full(len(self.f), 4))

        baseline = measure(self.p)
        self.assertTrue(baseline["valid"])
        self.assertEqual(baseline["edges"], int((self.region.gain[self.e] > 0).any(1).sum()))
        self.assertLess(baseline["edges"], len(self.t) * 3)
        self.assertEqual(baseline["turn_change_deg"][-1], 0.0)
        q = self.p.copy()
        q[22] = q[23]
        self.assertFalse(measure(q)["valid"])
        self.assertGreater(measure(self.p * [1, -1, -1])["flipped"], 0)

    def test_bad_weights_and_indices(self):
        for ids in ([999], [-1], [True], [2, 2]):
            with self.assertRaises(ValueError):
                g.index_mask(3, ids, "범위")
        with self.assertRaises(ValueError):
            g.boundary_weights(self.e, self.mask, np.ones(len(self.p), bool))
        for amount in (0, -1.5, float("nan"), True):
            with self.assertRaises(ValueError):
                g.recipe("depth", amount)

    def test_finger_moves_centerline(self):
        bent = self.p.copy()
        bent[:, 1] = 0.12 * np.sin(self.p[:, 2] * 5.0) ** 2
        q = g.Region(bent, self.e, self.mask, self.fixed, {}).move(bent, g.alternatives("finger")[1])
        self.assertGreater(q[38, 1], bent[38, 1])
        self.assertTrue(np.array_equal(q[self.fixed], bent[self.fixed]))


class Protocol(unittest.TestCase):
    def setUp(self):
        scratch = safe(ROOT, "runtime/transient/candidate-tests")
        scratch.mkdir(exist_ok=True, parents=True)
        tmp = TemporaryDirectory(dir=scratch)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.plan = dict(
            version=3,
            candidates=dict(version=1, face=True, reason=""),
            stages=[
                dict(id="head", parts=[dict(id="Skin", group="Anatomy")], views=["face"]),
                dict(id="body", parts=[], views=["body"]),
                dict(id="assembly", parts=[dict(id="Charm", group="Jewelry")], views=["face", "body"]),
            ],
            views=[
                dict(id=s, level=level, pose="rest", show=[], hide=[], restore=[])
                for s, level in (("face", "head"), ("body", "doll"))
            ],
        )
        self.manifest = dict(version=3, kind="character", appearance=1, candidates=1)
        write(self.folder / "reference_manifest.json", self.manifest)
        write(
            self.folder / "source_analysis/registration.json",
            dict(manifest=sha(self.folder / "reference_manifest.json")),
        )
        write(self.folder / "plan.json", self.plan)
        write(self.folder / "appearance.json", dict(face_parts=["Skin"]))

    def test_registration_and_opt_out(self):
        self.assertTrue(policy.enabled(self.folder))
        rule = self.plan["candidates"]
        rule["face"] = False
        write(self.folder / "plan.json", self.plan, replace=True)
        with self.assertRaisesRegex(ValueError, "이유"):
            policy.enabled(self.folder)
        rule["reason"] = "얼굴이 없는 장갑 외피"
        write(self.folder / "plan.json", self.plan, replace=True)
        self.assertTrue(policy.enabled(self.folder))

    def test_downgrade(self):
        self.plan.pop("candidates")
        write(self.folder / "plan.json", self.plan, replace=True)
        with self.assertRaisesRegex(ValueError, "계약"):
            policy.enabled(self.folder)
        self.manifest.pop("candidates")
        write(self.folder / "reference_manifest.json", self.manifest, replace=True)
        self.assertFalse(policy.enabled(self.folder))

    def test_ownership_and_reference(self):
        a = SimpleNamespace(part="head", object=None, profile=None, settings=None, reason=None)
        req = commands.request(self.folder, self.plan, a)
        self.assertEqual([req["stage"], req["object"], req["views"]], ["head", "Skin", ["face"]])
        self.assertEqual(len(req["recipes"]), 4)
        a.part, a.object, a.profile, a.reason = "digit", "Skin", "finger", "손가락 폭이 뭉개진다."
        req = commands.request(self.folder, self.plan, a)
        self.assertEqual((req["stage"], req["views"]), ("head", ["body"]))
        self.assertEqual(registry.owner(self.plan, "Charm"), "assembly")
        with self.assertRaises(ValueError):
            registry.owner(self.plan, "Unknown")

    def test_plan_target_and_soft_constraints(self):
        with self.assertRaisesRegex(ValueError, "두상|얼굴"):
            commands.request(
                self.folder, self.plan, SimpleNamespace(part="head", object="Charm", profile="face")
            )
        with self.assertRaises(ValueError):
            registry.home(self.folder, "../head")
        for cfg in (dict(views=[]), dict(rings=True), dict(forged=True), dict(bounds_m=[[0, 0, 1], [1, 1, 0]])):
            with self.assertRaises(ValueError):
                commands.validate_settings(cfg)
        accepted = dict(views=[], hidden_reason="장식 아래 완전히 가린 고정면")
        self.assertEqual(commands.validate_settings(accepted), accepted)

    def test_expand_keeps_originals(self):
        recipes = {f"cand_{i:02d}": r for i, r in enumerate(g.alternatives("face"), 1)}
        a = SimpleNamespace(
            axis="cheek", amount=1, count=2, directive="아래 볼의 돌출을 단계별로 완화", field=None
        )
        req = commands.expand(self.folder, dict(recipes=recipes), a)
        self.assertEqual((len(recipes), len(req["recipes"])), (4, 6))
        self.assertEqual(req["recipes"]["cand_01"], [])
        self.assertEqual(req["recipes"]["cand_06"][0]["amount"], 1)
        self.assertEqual(len({json.dumps(row) for row in req["recipes"].values()}), 6)

    def test_inspection_no_score_or_names(self):
        d = self.folder / "round"
        data = dict(overview={}, cards={"cand_04": dict(crossings={"rest": 0})})
        write(d / "samples.json", data)
        write(self.folder / "review_lock.json", dict(reference="ref"))
        req = dict(
            labels={"V01": "cand_04"},
            target="test",
            views=[],
            settings=dict(hidden_reason="<script>proof</script>"),
        )
        board(self.folder, d, req)
        page = (d / "inspection.html").read_text("utf8")
        self.assertNotIn("cand_04", page)
        self.assertNotIn("IoU", page)
        self.assertNotIn("<script>proof", page)
        self.assertIn("clay_-60", page)
        self.assertIn("동시 확대", page)

    def test_observation_and_hold(self):
        req = dict(labels={"V01": "cand_01"})
        row = dict(seal="abc", observed={}, decisions=[])
        form = dict(seal="abc", reviewer="검사자", baseline="원형의 폭과 경계를 확인했다.", notes={})
        with self.assertRaisesRegex(ValueError, "관찰표"):
            registry.validate_observation(form, req, row)
        form["notes"]["V01"] = "사선에서 손끝이 좁고 아래가 둥글다."
        registry.validate_observation(form, req, row)
        with self.assertRaisesRegex(ValueError, "최초 관찰"):
            registry.decide(self.folder, {}, row, self.folder, req, None, SimpleNamespace(command="select"))
        row["observed"] = {"first": "ok"}
        registry.decide(
            self.folder,
            {},
            row,
            self.folder,
            req,
            None,
            SimpleNamespace(command="hold", reason="모든 안에 기울어진 부분이 남음"),
        )
        self.assertIsNone(read(self.folder, "decision-0001.json")["id"])

    def test_old_approval_does_not_cross_new_selection(self):
        with self.assertRaisesRegex(ValueError, "두상 후보"):
            registry.selection(self.folder, self.plan, "head")
        choices = dict(stone=dict(request=dict(stage="assembly"), proof="new"))
        for stage in ("head", "body", "assembly"):
            d = self.folder / "validation/stages" / stage / "r0001"
            write(d / "capture.json", {})
            write(d / "measurements.json", dict(candidates=registry.binding({})))
        with (
            patch.object(registry, "selection", return_value=choices),
            patch.object(gates, "selection", return_value=choices),
        ):
            self.assertEqual(gates.check(self.folder, self.plan, "assembly"), "assembly")

    def test_missing_before_build(self):
        with (
            patch.object(gates.workflow, "locked", return_value=(self.plan, {})),
            redirect_stdout(io.StringIO()),
        ):
            write(self.folder / "review_lock.json", {})
            self.assertEqual(gates.dispatch(self.folder, SimpleNamespace(action="status")), 1)


if __name__ == "__main__":
    unittest.main()
