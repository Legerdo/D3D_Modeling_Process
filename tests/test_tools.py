"""모델과 로컬 연구 자료 없이 공용 도구의 수치 및 보존 규칙을 검증한다."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment
from scripts.base import ROOT, safe, sha

environment.use_library()
import numpy as np

from tools import preservation, toolchain
from tools.geometry import projection as pr, fitting
from tools.geometry.profile import sample, metrics
from tools.review.pose import series, pose, mesh


def camera(w=10, h=10):
    return pr.Camera.from_view(
        dict(
            crop=[0, 0, w, h],
            camera=dict(yaw=0, elevation=0, distance_m=None, span_m=max(w, h), target_m=[0, 0, 0]),
        )
    )


class Raster(unittest.TestCase):
    def setUp(self):
        self.p = np.array([[0, 0, 3], [6, 0, 3], [0, 6, 3], [0, 0, 1], [2, 0, 1], [0, 2, 1]], float)
        self.f = np.array([[0, 1, 2], [3, 4, 5]], int)

    def test_depth_and_weights(self):
        z, ids, uv = pr.raster(self.p, self.f, 7, 7, backend="numpy")
        self.assertEqual((z[0, 0], ids[0, 0]), (1.0, 1))
        self.assertEqual(z[0, 4], 3.0)
        self.assertTrue(np.isinf(z[6, 6]))
        self.assertEqual(ids[6, 6], -1)
        np.testing.assert_allclose(uv[0, 0], [0.25, 0.25])
        v = fitting.interpolate(self.p, self.f, ids, uv)
        np.testing.assert_allclose(v[0, 0], [0.5, 0.5, 1])
        np.testing.assert_array_equal(v[6, 6], [0, 0, 0])

    def test_winding_and_ties(self):
        a, b = self.f
        _, ids, _ = pr.raster(self.p, [a, a, b], 7, 6, cull=1, backend="numpy")
        self.assertTrue((ids == -1).all())
        _, ids, _ = pr.raster(self.p, [a, a], 7, 6, cull=-1, backend="numpy")
        self.assertEqual(ids[0, 0], 0)
        mask = pr.scanline_mask(self.p[:, :2], [a[::-1]], 7, 7)
        self.assertTrue(mask[0, 0] and mask[1, 4] and not mask[6, 6])
        self.assertFalse(pr.scanline_mask(self.p[:, :2], [a], 7, 7).any())

    def test_reject_invalid_geometry(self):
        for invalid in ([[0, 1, -1]], [[1, 2, 6]], [[0, 1, 2**33]], [[1.0, 2.0, 3.0]]):
            with self.assertRaises(ValueError):
                pr.raster(self.p, invalid, 4, 4)
        with self.assertRaises(ValueError):
            pr.raster(self.p, self.f, 0, 3)
        self.p[5, 2] = float("nan")
        with self.assertRaises(ValueError):
            pr.raster(self.p, self.f, 4, 4)

    def test_project_and_winding(self):
        q = camera(20, 10).project(np.array([[0, 0, 0], [1, 1, 1]]))
        np.testing.assert_allclose(q, [[10, 5, 0], [11, 4, 1]])
        with self.assertRaises(ValueError):
            pr.Camera.from_view(dict(camera=dict(distance_m=5)))
        np.testing.assert_allclose(pr.normals(self.p[:3], [[0, 1, 2]]), [[0, 0, 1]] * 3)

    def test_signed_profile(self):
        p = np.array([[-3, 0, 3], [3, 0, 3], [3, 0, -3], [-3, 0, -3]])
        m = np.zeros((10, 10), bool)
        m[2:8, 3:9] = True
        a = sample(p, [[0, 1, 2, 3]], camera(), m, 5, 1, "left")
        b = sample(p, [[0, 1, 2, 3]], camera(), m, 5, 1, "right")
        self.assertEqual(metrics(a)["median_outside_px"], 1.0)
        self.assertEqual(metrics(b)["median_outside_px"], -1.0)
        self.assertEqual(metrics(a + b)["mean_absolute_px"], 1.0)
        with self.assertRaises(ValueError):
            sample(p, [[0, 1, 2, 3]], camera(), m, 4, 4, "left")
        result = pr.score(m, np.roll(m, -1, axis=1))
        self.assertEqual(result["center_px"], [-1.0, 0.0])
        self.assertAlmostEqual(result["iou"], 5 / 7)

    def test_native_equivalence(self):
        binary = toolchain.selected("native")
        if not binary:
            self.skipTest("가속 컴파일러를 사용하지 않는 설치")
        pr.selfcheck(binary)
        rng = np.random.default_rng(152)
        p = rng.uniform([-4.0, -4.0, -3.0], [24.0, 24.0, 3.0], size=(75, 3))
        f = np.arange(75).reshape(-1, 3)
        for cull in (0, 1, -1):
            pure = pr.raster(p, f, 20, 20, cull, backend="numpy")
            fast = pr.raster(p, f, 20, 20, cull, backend="native")
            np.testing.assert_array_equal(pure[1], fast[1])
            for idx in (0, 2):
                np.testing.assert_allclose(pure[idx], fast[idx], atol=1e-6)

    def test_fit(self):
        if not toolchain.selected("fit"):
            self.skipTest("SciPy 미설치")
        d = pr.Depth(self.p, self.f, 8, 8)
        self.assertEqual(float(d(0.5, 0.5)), 1)
        self.assertEqual(float(d(7, 7)), 3)
        self.assertFalse(d.visible[-1, -1])
        np.testing.assert_allclose(fitting.curve([-0.1, 0.5, 2], [[0, 3], [1, 4]]), [3, 3.5, 4])
        self.assertEqual(fitting.band(np.arange(5), 0, 1, 3, 4).tolist(), [0, 1, 1, 1, 0])

    def test_fairing_preserves_support_and_back(self):
        if not toolchain.selected("fit"):
            self.skipTest("SciPy 미설치")
        q = np.array([[i, j, k] for j in [0.0, 2.0] for i in range(-3, 4) for k in range(-3, 4)], float)
        q[24, 1] = -0.25
        f = [[i, i + 1, i + 8, i + 7] for offset in [0, 49] for i in range(offset, offset + 42) if i % 7 != 6]
        gain = np.ones(len(q))
        gain[0] = 0
        c = pr.Camera.from_view(
            dict(
                crop=[0, 0, 56, 56],
                camera=dict(yaw=0, elevation=0, distance_m=None, span_m=7, target_m=[0, 0, 0]),
            )
        )
        result = fitting.fair_depth(q, f, c, gain, strength=4, step_px=2, max_shift_mm=25)
        self.assertTrue(-0.25 < result[24, 1] <= -0.225 + 1e-9)
        np.testing.assert_array_equal(q[49:], result[49:])
        np.testing.assert_array_equal(q[0], result[0])
        np.testing.assert_array_equal(q[:, [0, 2]], result[:, [0, 2]])
        self.assertEqual(q[24, 1], -0.25)


class Preservation(unittest.TestCase):
    def test_grid(self):
        spec = dict(
            turns=[dict(node="joint", axis=[1, 0, 0], degrees=[-6, 0, 6])],
            morphs=[dict(part="shell", key="move", weights=[0, 0.5, 1])],
        )
        table = series(spec)
        self.assertEqual(len(table), 9)
        self.assertEqual(table[4]["morphs"]["shell"]["move"], 0.5)
        self.assertEqual(table[4]["turns"][0]["degrees"], 0)
        spec["turns"][0]["degrees"] = [0, 0]
        with self.assertRaises(ValueError):
            series(spec)

    def test_state_and_rejection(self):
        ident = np.eye(4)
        child = ident.copy()
        child[0, 3] = 1.0
        values = {0: ident, 1: child}
        src = SimpleNamespace(
            nodes=[dict(name="pivot", children=[1]), dict(name="end")],
            matrices=values,
            parts={"shell": [SimpleNamespace(node=1, weights=[0.0], targets={"move": {}})]},
        )
        data = dict(
            id="turn", turns=[dict(node="pivot", axis=[0, 0, 1], degrees=90)], morphs={"shell": {"move": 0.25}}
        )
        matrices, weights = pose(src, data)
        np.testing.assert_allclose(matrices[1][:3, 3], [0.0, 1.0, 0.0], atol=1.0e-12)
        self.assertEqual(weights["1"], [0.25])
        np.testing.assert_array_equal(values[1], child)
        with self.assertRaises(ValueError):
            pose(src, dict(data, morphs={"shell": {"bad": 1}}))
        with self.assertRaises(ValueError):
            pose(src, dict(data, animation=0, seconds=0))
        with self.assertRaises(ValueError):
            mesh(src, "bad", (matrices, weights))

    def test_recoverable_bases(self):
        self.assertEqual(
            toolchain.sources(), dict(bases=5, shape_targets=42, source_files=31, raw_verified=False)
        )
        src = ROOT / "bases/human_female/base.glb"
        self.assertTrue(src.is_file())

    def test_scan_is_read_only(self):
        scratch = safe(ROOT, "runtime/transient")
        scratch.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=scratch) as tmp:
            root = Path(tmp)
            x = root / "experiment.py"
            x.write_text("print(1)", "utf8")
            record = dict(groups=[dict(id="unit", reviewed=[sha(x)])])
            self.assertTrue(preservation.scan([root], record)["passed"])
            x.write_text("print(2)", "utf8")
            report = preservation.scan([root], record)
            self.assertFalse(report["passed"])
            self.assertIn("experiment.py", report["needs_review"][0])
            self.assertEqual(x.read_text("utf8"), "print(2)")

    def test_place_rules(self):
        self.assertEqual(preservation.local_inputs('p=".work/throwaway/fitting.dll"'), ["throwaway"])
        self.assertEqual(preservation.local_inputs('f="C:/Users/demo/input"'), ["absolute"])
        self.assertFalse(preservation.local_inputs('p="references/poses.json"'))
        self.assertFalse(preservation.registered(Path("tools/unlisted.py"), {"tools/catalog.json"}))

    def test_catalog(self):
        self.assertIn("profile", preservation.catalog())
        registered = preservation.check()
        self.assertFalse(registered["changed_reference"])
        self.assertFalse(registered["unregistered"])
        self.assertFalse(registered["temporary_inputs"])


class OutlinePairs(unittest.TestCase):
    def test_orthogonal_translations(self):
        p = np.array([[6, 5, 0], [26, 5, 0], [26, 25, 0], [6, 25, 0]], float)
        base = p.copy()
        for dx, dy in ((2, 0), (0, -2)):
            mask = np.zeros((32, 32), bool)
            mask[5+dy:25+dy, 6+dx:26+dx] = True
            f, co, normals, amounts = fitting.outline_pairs(p, [[0, 1, 2, 3]], mask, max_distance_px=4)
            self.assertEqual(f.shape, co.shape)
            np.testing.assert_allclose(co.sum(1), 1., atol=1.e-6)
            self.assertGreater((normals @ [dx, dy] * amounts).mean(), 1.)
        np.testing.assert_array_equal(p, base)

    def test_missing_foreground_or_interior_boundary(self):
        p = [[-1, -1, 0], [15, -1, 0], [15, 15, 0], [-1, 15, 0]]
        for ref in (np.zeros((10, 10), bool), np.eye(10, dtype=bool)):
            with self.assertRaises(ValueError):
                fitting.outline_pairs(p, [[0, 1, 2, 3]], ref, max_distance_px=2)


    def test_common_control_respects_projected_axis_and_interpolation(self):
        sample = (np.array([[0, 1, 2], [0, 1, 2]]), np.array([[.5, 0, .5], [1, 0, 0]]),
                  np.array([[1., 0.], [0., 1.]]), np.array([4., -6.]))
        dx = np.array([[1., 0.], [0., 1.], [1., 2.]])
        dy = np.array([[0., 1.], [0., 0.], [0., 0.]])
        a, b = fitting.outline_system(sample, (dx, dy), [[-2., 0.], [0., 3.]])
        np.testing.assert_allclose(a.toarray(), [[-2., -2.], [0., 3.]])
        np.testing.assert_allclose(a @ [0., -2.], b)
        b[0] = 0.
        self.assertEqual(sample[3][0], 4.)
        with self.assertRaises(ValueError):
            fitting.outline_system(sample, (dx, dy[:2]), np.eye(2))
        with self.assertRaises(ValueError):
            fitting.outline_system(sample, (dx, dy), np.ones((2, 3)))


class Bands(unittest.TestCase):
    faces = [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]

    def test_ring_correspondence_survives_winding_and_order(self):
        for data in (self.faces, [v[::-1] for v in self.faces[::-1]]):
            band, = fitting.closed_quad_bands(data)
            np.testing.assert_array_equal(band, np.arange(8).reshape(2, 4))

    def test_incomplete_branch_and_twist_are_not_sections(self):
        for data in (self.faces[:-1], self.faces + [[2, 9, 8, 6]], self.faces[:-1] + [[3, 4, 0, 7]]):
            self.assertEqual(fitting.closed_quad_bands(data), [])

    def test_invalid_face_rejected(self):
        for data in ([[0, 1, 2]], [[0, 1, 2, 2]], [[0, -1, 2, 3]], [[0.1, 1, 2, 3]]):
            with self.assertRaises(ValueError):
                fitting.closed_quad_bands(data)


class RefineQuads(unittest.TestCase):
    def test_corner_weights_boundary_and_winding(self):
        x, y = np.meshgrid(np.arange(3.), np.arange(3.))
        z = np.eye(9)[4]
        p = np.column_stack((x.ravel(), y.ravel(), z, 1 - z))
        f = np.array([[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6], [4, 5, 8, 7]])
        out, child = fitting.refine_quads(p, f)
        self.assertEqual((out.shape, child.shape), ((25, 4), (16, 4)))
        np.testing.assert_array_equal(out[:9][z == 0], p[z == 0])
        np.testing.assert_allclose(out[:, 2:].sum(1), 1.)
        self.assertAlmostEqual(out[4, 2], 9. / 16.)
        np.testing.assert_array_equal(out[child[0, 1]], [.5, 0., 0., 1.])
        self.assertAlmostEqual(out[child[1, 1], 2], .375)
        xy = out[child, :2]
        self.assertTrue((np.linalg.det(xy[:, [1, 3]] - xy[:, :1]) > 0).all())
        simple, ids = fitting.refine_quads(p, f, 0.)
        np.testing.assert_array_equal(ids, child)
        np.testing.assert_array_equal(simple[:9], p)
        self.assertEqual(simple[child[1, 1], 2], .5)

    def test_reject_bad_edges_and_attributes(self):
        data = np.arange(18.).reshape(6, 3)
        for f in ([[0, 1, 2, 6]], [[0, 0, 2, 3]], [[0, 1, 2, 3], [0, 1, 4, 5]]):
            with self.assertRaises(ValueError):
                fitting.refine_quads(data, f)
        data[0, 0] = np.nan
        with self.assertRaises(ValueError):
            fitting.refine_quads(data, [[0, 1, 2, 3]])


if __name__ == "__main__":
    unittest.main()
