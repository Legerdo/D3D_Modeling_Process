"""새 외관 계약. 제작 원본·브라우저 없이도 손상 원인을 구별해야 한다."""

import json
from pathlib import Path
import struct
import tempfile
import unittest

from scripts import environment, plan
from scripts.base import ROOT, Problem, digest, sha, write

environment.use_library()
import numpy as np
from scripts.appearance import (
    contract,
    glb,
    motion,
    split_map,
    seam_map,
    views,
    sections,
    display,
    shape,
    runtime,
    compare,
)


class Example:
    """교차 배치된 좌표와 희소 법선 변위를 가진 삼각형 두 개를 만든다."""

    def __init__(self):
        self.blob = bytearray()
        self.doc = dict(
            asset=dict(version="2.0"),
            nodes=[dict(name="Left", mesh=0), dict(name="Right", mesh=1)],
            scene=0,
            scenes=[dict(nodes=[0, 1])],
            materials=[dict(doubleSided=True)],
            meshes=[],
            bufferViews=[],
            accessors=[],
        )
        self.xyz = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype="<f4")
        self.normal = np.array([[0.0, 0.0, 1.0]] * 3, dtype="<f4")
        self.change = np.array([[0.0, 0.0, 0.0], [0.0, 1.0, -1.0], [0.0, 0.0, 0.0]], dtype="<f4")
        inter = self.view(np.column_stack([self.xyz, self.normal]), byteStride=24)
        self.pos = self.access("VEC3", inter, min=[0, 0, 0], max=[1, 1, 0])
        n = self.access("VEC3", inter, byteOffset=12)
        self.indices = self.access("SCALAR", self.view(np.array([0, 1, 2], "<u2")), 5123)
        self.sparse = self.access(
            "VEC3",
            None,
            sparse=dict(
                count=1,
                indices=dict(bufferView=self.view(bytes([1])), componentType=5121),
                values=dict(bufferView=self.view(self.change[1])),
            ),
        )
        self.baked = self.access("VEC3", self.view(self.change))
        for index in (self.sparse, self.baked):
            pr = dict(
                attributes=dict(POSITION=self.pos, NORMAL=n),
                indices=self.indices,
                material=0,
                targets=[dict(NORMAL=index)],
            )
            self.doc["meshes"].append(
                dict(primitives=[pr], weights=[0.0], extras=dict(targetNames=["Smile"]))
            )

    def view(self, data, **kw):
        value = bytes(data)
        self.blob.extend(bytes((-len(self.blob)) % 4))
        a = dict(buffer=0, byteOffset=len(self.blob), byteLength=len(value), **kw)
        self.blob.extend(value)
        self.doc["bufferViews"].append(a)
        return len(self.doc["bufferViews"]) - 1

    def access(self, kind, view, component=5126, count=3, **opts):
        acc = dict(type=kind, componentType=component, count=count, **opts)
        if view is not None:
            acc["bufferView"] = view
        self.doc["accessors"].append(acc)
        return len(self.doc["accessors"]) - 1

    def skin(self):
        self.doc["nodes"].append(dict(name="Arm", translation=[0.1, 0.2, 0.3], scale=[1.0, 2.0, 1.0]))
        self.doc["scenes"][0]["nodes"].append(2)
        self.doc["nodes"][1]["skin"] = 0
        bind = np.eye(4, dtype="<f4")
        bind[3, 0] = 0.25
        self.doc["skins"] = [
            dict(joints=[2], inverseBindMatrices=self.access("MAT4", self.view(bind), count=1))
        ]
        at = self.doc["meshes"][1]["primitives"][0]["attributes"]
        at.update(
            JOINTS_0=self.access("VEC4", self.view(bytes(12)), 5121),
            WEIGHTS_0=self.access("VEC4", self.view(bytes([255, 0, 0, 0] * 3)), 5121, normalized=True),
        )

    def save(self, folder):
        self.doc["buffers"] = [dict(byteLength=len(self.blob))]
        raw = json.dumps(self.doc).encode()
        raw += b" " * ((-len(raw)) % 4)
        data = self.blob + bytes((-len(self.blob)) % 4)
        path = folder / "test.glb"
        path.write_bytes(
            struct.pack("<4sIII4s", b"glTF", 2, len(raw) + len(data) + 28, len(raw), b"JSON")
            + raw
            + struct.pack("<I4s", len(data), b"BIN\0")
            + data
        )
        return path


class TestData(unittest.TestCase):
    def setUp(self):
        (ROOT / "runtime/transient").mkdir(parents=True,exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=ROOT / "runtime/transient")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.ex = Example()
        self.g = self.ex.doc

    def asset(self):
        return glb.GLB(self.ex.save(self.home))

    def test_sparse_without_buffer_and_strides(self):
        g = self.asset()
        a, b = g.parts["Left"][0], g.parts["Right"][0]
        self.assertTrue(np.array_equal(a.xyz, self.ex.xyz))
        self.assertTrue(np.array_equal(b.normals, self.ex.normal))
        for f in (0.0, 0.5, 1.0):
            na, nb = [g.sample(t, {"Smile": f})[1] for t in (a, b)]
            np.testing.assert_array_equal(na, nb)
        np.testing.assert_array_equal(na[1], [0.0, 1.0, 0.0])

    def test_sparse_with_base_buffer(self):
        self.g["accessors"][self.ex.sparse].update(bufferView=self.ex.view(self.ex.normal))
        out = self.asset().array(self.ex.sparse)
        np.testing.assert_array_equal(out[[0, 2]], self.ex.normal[[0, 2]])
        np.testing.assert_array_equal(out[1], self.ex.change[1])

    def test_sparse_index_not_last_or_oversized(self):
        s = self.g["accessors"][self.ex.sparse]["sparse"]
        s.update(count=2)
        for ids in ((0, 3), (2, 0), (1, 1)):
            s["indices"].update(bufferView=self.ex.view(bytes(ids)))
            with self.assertRaisesRegex(Problem, "희소 인덱스"):
                self.asset()

    def test_only_second_part_invalid(self):
        pr = self.g["meshes"][1]["primitives"][0]
        pr["indices"] = self.ex.access("SCALAR", self.ex.view(bytes([0, 1, 8])), 5121)
        with self.assertRaisesRegex(Problem, "Right.*삼각형 인덱스"):
            self.asset()

    def test_absent_normal_delta(self):
        self.g["meshes"][1]["primitives"][0]["targets"] = [{"POSITION": self.ex.baked}]
        g = self.asset()
        p, n = g.sample(g.parts["Right"][0], dict(Smile=1))
        np.testing.assert_array_equal(n, self.ex.normal)
        np.testing.assert_array_equal(p, self.ex.xyz + self.ex.change)

    def test_outside_links_and_extensions(self):
        self.g.update(images=[dict(uri="external.png")])
        with self.assertRaisesRegex(Problem, "외부 의존"):
            self.asset()
        self.g.pop("images")
        self.g.update(extensionsUsed=["XYZ_unsupported"], extensionsRequired=["XYZ_unsupported"])
        with self.assertRaisesRegex(Problem, "미지원 필수 확장"):
            self.asset()
        self.g.pop("extensionsRequired")
        self.assertIn("XYZ_unsupported", self.asset().report(contract.defaults())["warnings"][0])

    def test_position_declared_bounds(self):
        self.g["accessors"][self.ex.pos]["max"] = [100, 1, 0]
        with self.assertRaisesRegex(Problem, "POSITION max"):
            self.asset()

    def test_stride_past_view(self):
        self.g["bufferViews"][0]["byteStride"] = 44
        with self.assertRaisesRegex(Problem, "경계"):
            self.asset()

    def test_transform_matrix_and_quantized_weights(self):
        self.ex.skin()
        g = self.asset()
        p, n = g.sample(g.parts["Right"][0], dict(Smile=0.5))
        np.testing.assert_allclose(p[0], [0.35, 0.2, 0.3])
        np.testing.assert_allclose(p[2], [0.35, 2.2, 0.3])
        np.testing.assert_allclose(n[1], glb.unit(np.array([0.0, 0.5, 1.0])))
        self.assertTrue(g.parts["Right"][0].skin[1][0, 0] == 1.0)

    def test_bad_joint_or_sum(self):
        self.ex.skin()
        at = self.g["meshes"][1]["primitives"][0]["attributes"]
        for key, expected in (("JOINTS_0", "스킨 인덱스"), ("WEIGHTS_0", "가중치 합")):
            idx = self.g["accessors"][at[key]]["bufferView"]
            off = self.g["bufferViews"][idx]["byteOffset"]
            orig = self.ex.blob[off]
            self.ex.blob[off] = 2
            with self.assertRaisesRegex(Problem, expected):
                self.asset()
            self.ex.blob[off] = orig

    def test_ground_material_intent(self):
        cfg = contract.defaults()
        cfg.update(
            grounding=dict(parts=["Right"], plane_m=0, tolerance_mm=0.2),
            materials=[dict(id="Metal", part="Right", double_sided=True, alpha="OPAQUE")],
        )
        self.assertTrue(self.asset().report(cfg)["passed"])
        self.g["nodes"][1]["translation"] = [0, 0.01, 0]
        self.g["materials"][0]["doubleSided"] = False
        out = self.asset().report(cfg)
        self.assertEqual([q["passed"] for q in out["checks"]], [False, False])
        self.assertAlmostEqual(out["checks"][1]["offset_mm"], 10)

    def test_unsupported_minimum_and_missing_inputs(self):
        cfg = contract.defaults()
        write(self.home / "appearance.json", cfg)
        with self.assertRaisesRegex(Problem, "잠금"):
            contract.frozen(self.home, example_plan(), {"appearance.json": "different"})
        for n in (True, 2):
            with self.assertRaisesRegex(Problem, "형식 오류"):
                contract.validate(dict(cfg, version=n), example_plan())

    def test_audit_target_evidence(self):
        summary = dict(asset="abc", target_viewer="User", face=True, expressions=True)
        write(self.home / "appearance/result.json", summary)
        draft = display.add_draft(self.home, dict(decision="pass"))
        with self.assertRaisesRegex(Problem, "입력"):
            display.check(self.home, draft)
        draft["appearance"] = dict.fromkeys(draft["appearance"], "방향별 실제 관찰 시험 문구")
        with self.assertRaisesRegex(Problem, "버전"):
            display.check(self.home, draft)
        proof = draft["target_proof"]
        proof["version"] = "1.0"
        with self.assertRaisesRegex(Problem, "실제 화면"):
            display.check(self.home, draft)
        img = self.home / "target/test.png"
        img.parent.mkdir()
        from PIL import Image

        screen = Image.new("RGB", (64, 64))
        screen.paste((175, 90, 90), (15, 15, 49, 49))
        screen.save(img)
        proof["images"] = {img.name: sha(img)}
        display.check(self.home, draft)
        img.write_bytes(b"replacement")
        with self.assertRaisesRegex(Problem, "화면 변경"):
            display.check(self.home, draft)

    def test_renderer_tampered_frames(self):
        g = self.asset()
        cfg = contract.defaults()
        cfg.update(size=320)
        p = example_plan()
        meta = g.report(cfg)
        states, frames = views.shots(p, cfg, meta, g)
        report = dict(
            states=states,
            shots=frames,
            asset=g.sha,
            size=320,
            environment=digest({}),
            decoded=meta["decoded"],
        )
        report["shots"] = [dict(frame, visible=frame["nodes"]) for frame in frames]
        with self.assertRaisesRegex(Problem, "촬영 환경"):
            views.validate(self.home, p, cfg, meta, g, {"driver": "changed"}, report)
        report["shots"][0]["yaw"] = 45
        with self.assertRaisesRegex(Problem, "카메라"):
            views.validate(self.home, p, cfg, meta, g, {}, report)
        report["shots"].pop()
        with self.assertRaisesRegex(Problem, "방향·상태 누락"):
            views.validate(self.home, p, cfg, meta, g, {}, report)

    def test_morph_readback(self):
        g = self.asset()
        shot = dict(weights={"0": [0.5]}, actual_weights={"0": [0.0], "1": [0.0]})
        self.assertFalse(motion.sample(g, shot)["matched"])
        shot["actual_weights"]["0"] = [0.5]
        self.assertTrue(motion.sample(g, shot)["matched"])


def example_plan():
    return dict(
        name="Trial",
        rig=False,
        views=[],
        kind="prop",
        wardrobe=False,
        stages=[dict(id="assembly", parts=[dict(id=n, group="Test") for n in ("Left", "Right")])],
    )


class TestGeometry(unittest.TestCase):
    def setUp(self):
        self.v = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
        self.tri = np.array([[0, 1, 2], [2, 3, 0]])
        self.split = self.v[[0, 1, 2, 3, 0, 2]]
        self.dst = np.array([[4, 5, 3], [2, 0, 1]])

    def test_same_point_split_moved(self):
        m = split_map.match(self.v, self.tri, self.split, self.dst)
        np.testing.assert_array_equal(m.origin, [0, 1, 2, 3, 0, 2])
        np.testing.assert_array_equal(m.remap(self.split), self.v)
        self.split[4, 0] = 0.005
        self.assertAlmostEqual(m.spread(self.split), 5)

    def test_split_changed_bone(self):
        m = split_map.match(self.v, self.tri, self.split, self.dst)
        ok = [dict(shoulder=1.0)] * 4
        dup = [dict(shoulder=1.0)] * 6
        self.assertEqual(m.check_weights(ok, dup), 0)
        dup[5] = dict(wrist=1.0)
        with self.assertRaisesRegex(Problem, "본·가중치"):
            m.check_weights(ok, dup)

    def test_ambiguous_overlap_and_uv_evidence(self):
        src = np.vstack((self.v[:3], self.v[:3]))
        idx = np.arange(6).reshape(2, 3)
        with self.assertRaisesRegex(Problem, "중복 면"):
            split_map.match(src, idx, src, idx)
        uv = np.array([[0, 0], [1, 0], [1, 1], [0.5, 0.5], [1, 0.5], [1, 1]])
        found = split_map.match(src, idx, src, idx[::-1], src_uv=uv, out_uv=uv[idx[::-1].ravel()])
        np.testing.assert_array_equal(found.origin, np.arange(6))

    def test_triangle_flip(self):
        with self.assertRaisesRegex(Problem, "방향"):
            split_map.match(self.v, self.tri, self.split, self.dst[:, ::-1])

    def test_unmerged_reimport_preserves_corner_ids(self):
        src = self.split.copy()
        src[:, 2] = 1.0e-7
        src[4, 2] += 1.0e-11
        with self.assertRaisesRegex(Problem, "모호"):
            split_map.match(src, self.dst, self.split, self.dst)
        m = split_map.match(src, self.dst, self.split, self.dst, import_order=True)
        np.testing.assert_array_equal(m.origin, np.arange(6))
        with self.assertRaisesRegex(Problem, "모호"):
            split_map.match(
                src,
                self.dst,
                self.split,
                self.dst,
                import_order=True,
                src_uv=np.zeros((6, 2)),
                out_uv=np.ones((6, 2)),
            )

    def test_neighbor_curve_is_not_split(self):
        n = np.array([[0.0, 0.0, 1.0]] * 4)
        a = n.copy()
        a[2] = [0.0, 1.0, 0.0]
        ids = np.array([0, 0, 1, 2])
        self.assertEqual(split_map.discontinuity(ids, n, a)["max_deg"], 0)
        a[1] = [0.0, 1.0, 0.0]
        self.assertAlmostEqual(split_map.discontinuity(ids, n, a)["max_deg"], 90)
        self.assertIsNone(split_map.discontinuity(ids, a, n)["max_deg"])
        a = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [-1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        self.assertEqual(split_map.discontinuity(np.array([0, 0, 0, 1]), n, a)["max_deg"], 180.0)

    def test_boundary_locked_in_motion(self):
        a = np.array([[0, 0, 0], [0.5, 0, 0], [1.0, 0, 0]])
        b = np.array([[0, 0, 0], [1.0, 0, 0]])
        m = seam_map.Boundary.bind(a, b, [0, 1, 2], [0, 1], False)
        self.assertTrue(m.check(a, b, 0, 0.01)["passed"])
        a[1, 0] = 0.95
        self.assertFalse(m.check(a, b, 0, 0.01)["passed"])
        self.assertAlmostEqual(m.check(a, b, 0, 0.01)["max_mm"], 450)
        moving = seam_map.Boundary.bind(a, b, [0, 1, 2], [0, 1], False)
        self.assertTrue(moving.check(a, b, 0, 0.01)["passed"])

    def test_ambiguous_boundary(self):
        a = np.array([[0.5, 0.5, 0]])
        with self.assertRaisesRegex(Problem, "모호"):
            seam_map.Boundary.bind(a, self.v, [0], [0, 1, 2, 3], True)

    def test_ring_uses_all_edges(self):
        ring = seam_map.ring(dict(rows=[0], count=4))
        self.assertEqual(seam_map.missing_edges(ring, self.tri), 0)
        self.assertEqual(seam_map.missing_edges(ring, self.tri[:1]), 2)
        self.assertEqual(seam_map.missing_edges(np.array([[0, 2]]), ring), 1)
        with self.assertRaises(Problem):
            seam_map.missing_edges(np.empty((0, 2)), self.tri)

    def test_limited_contact_and_second_hit(self):
        faces = [self.tri, self.tri]
        rule = dict(
            parts=["Left", "Right"],
            allow=dict(Left=[0, 1, 2], Right=[0, 1, 2], poses=["rest", "clothing/tilt"]),
        )
        counts = dict(Left=4, Right=4)
        for label, allowed in (("rest", 1), ("clothing/tilt", 1), ("clothing/sit", 0), ("run/1", 0)):
            self.assertEqual(
                seam_map.allowed_hits([(0, 0), (0, 1), (1, 1)], faces, rule, label, counts), allowed
            )
        rule["allow"].update(Left=[0, 1, 2, 3], Right=[0, 1, 2, 3])
        with self.assertRaisesRegex(Problem, "부품쌍 전체"):
            seam_map.allowed_hits([(0, 0)], faces, rule, "rest", counts)

    def test_contour_with_detached_arm_and_nested_surface(self):
        def ring(r, x=0):
            a = np.arange(48) * np.pi / 24
            p = np.array([[x + r * np.cos(t), y, 0.5 * r * np.sin(t)] for y in [-1, 1] for t in a])
            tri = np.array(
                [[k, (k + 1) % 48, k + 48] for k in range(48)]
                + [[k + 48, (k + 1) % 48, (k + 1) % 48 + 48] for k in range(48)]
            )
            return p, tri

        trunk, f = ring(1.0)
        arms, g = ring(0.3, 1.6)
        q = sections.contour(np.vstack([trunk, arms]), np.vstack([f, g + len(trunk)]), [0, 0, 0])
        np.testing.assert_allclose(q["widths_mm"][:2], [2000, 1000])
        self.assertLess(abs(q["deviation_pct"][0]), 0.3)
        with self.assertRaisesRegex(Problem, "고리"):
            sections.contour(
                np.vstack([trunk, arms * 0.2 - [0.32, 0, 0]]), np.vstack([f, g + len(trunk)]), [0, 0, 0]
            )
        with self.assertRaisesRegex(Problem, "갈라짐"):
            sections.contour(trunk, f[2:], [0, 0, 0])

    def test_face_depth_uses_near_surface(self):
        p = np.vstack((self.v, self.v + [0, 0, 1]))
        f = np.vstack((self.tri, self.tri + 4))
        z = sections.front(p, f, np.array([[0.25, 0.3], [0.6, 0.6], [1.1, 1.1]]))
        np.testing.assert_array_equal(z, [1.0, 1.0, -np.inf])

    def test_contour_scope(self):
        original = self.v.copy()
        out = shape.local_shape(self.v, [dict(center_m=[0, 0, 0], radius_m=[1, 1, 1], offset_mm=[0, 0, 3])])
        np.testing.assert_array_equal(self.v, original)
        self.assertAlmostEqual(out[0, 2], 0.003)
        np.testing.assert_array_equal(out[1:], self.v[1:])


class TestContract(unittest.TestCase):
    def test_registration_markers(self):
        template = dict(name="Object", kind="prop", version=3, rig=False)
        for m, p in ((1, None), (None, 1), (True, 1), (1, True), (1, 2)):
            a = dict(template) if m is None else dict(template, appearance=m)
            b = dict(template) if p is None else dict(template, appearance=p)
            with self.assertRaisesRegex(Problem, "외관 검사 버전"):
                plan.validate(a, b)

    def test_wardrobe_and_single_state(self):
        p = example_plan()
        cfg = contract.defaults()
        self.assertEqual(list(contract.selection(p, cfg)[0]), ["worn"])
        p["wardrobe"] = True
        cfg["base_parts"] = ["Left", "Right"]
        with self.assertRaisesRegex(Problem, "착장"):
            contract.validate(cfg, p)
        cfg["base_parts"] = ["Left"]
        self.assertEqual(contract.selection(p, cfg)[0], dict(base=["Left"], worn=["Left", "Right"]))

    def test_pose_rules(self):
        cfg = contract.defaults()
        p = example_plan()
        pose = dict(
            id="turn", rotations=[dict(bone="arm", axis="elbow", degrees=60)], samples=[0, 0.5, 1.0, 0]
        )
        cfg["poses"] = [pose]
        j = dict(joints={"arm": {"axes": [dict(id="elbow", limit=[0, 60])]}})
        contract.validate(cfg, p, j)
        pose["rotations"][0]["degrees"] = 90
        with self.assertRaisesRegex(Problem, "범위 초과"):
            contract.validate(cfg, p, j)
        pose["samples"] = [0, 1, 1, 0]
        with self.assertRaisesRegex(Problem, "중간"):
            contract.validate(cfg, p, j)

    def test_profile_library_and_offsets(self):
        cfg = contract.defaults()
        self.assertEqual(len(shape.catalog()["targets"]), 42)
        cfg["fit"]["measures"] = {"shoulder-dist": 0.25}
        pts, rig = shape.offsets(cfg)
        self.assertAlmostEqual(rig["upperarm_l"][0, 0], 0.006225, places=7)
        self.assertEqual(pts.shape, (13380, 3))
        self.assertFalse(np.allclose(pts, 0))
        cfg["fit"]["measures"] = {"wrong": 0.25}
        with self.assertRaisesRegex(Problem, "ID"):
            shape.offsets(cfg)

    def test_unsupported_profile(self):
        with self.assertRaisesRegex(Problem, "사람형"):
            contract.validate(dict(contract.defaults(), style="anime"), example_plan())
        with self.assertRaisesRegex(Problem, "부품 누락"):
            contract.validate(dict(contract.defaults(), face_parts=["Unknown"]), example_plan())

    def test_illumination_backend_and_scale(self):
        env = dict(hdri=digest(list(runtime.studio())), driver="d3d11")
        ref = dict(environment=digest(env), size=768)
        for variant in (dict(env, hdri="changed"), dict(env, driver="software")):
            self.assertTrue(compare.compatible(ref, dict(ref, environment=digest(variant))))
        self.assertTrue(compare.compatible(ref, dict(ref, size=1024)))
        self.assertFalse(compare.compatible(ref, dict(ref)))

    def test_clip_interpolation(self):
        t = np.array([1.0, 3.0])
        q = np.array([[0.0, 0.0, 0.0, 1.0], [0.0, 0.0, 1.0, 0.0]])
        np.testing.assert_allclose(motion.interpolate(t, q, 2, "LINEAR", True), [0, 0, 2**-0.5, 2**-0.5])
        np.testing.assert_array_equal(motion.interpolate(t, q, 2, "STEP"), q[0])
        np.testing.assert_array_equal(motion.interpolate(t, q, 3, "STEP"), q[1])
        data = np.array([0.0, 0.0, 2.0, 0.0, 1.0, 0.0])
        np.testing.assert_allclose(motion.interpolate(t, data, 2, "CUBICSPLINE"), [1.0])
        with self.assertRaisesRegex(Problem, "보간"):
            motion.interpolate([1, 1], q, 1, "LINEAR")

    def test_partial_comparison(self):
        row = dict(id="worn_000", category="orbit", empty=False, yaw=0, state="worn")
        self.assertEqual(compare.match(dict(shots=[row]), dict(shots=[dict(row)])), ["worn_000"])
        self.assertFalse(compare.match(dict(shots=[row]), dict(shots=[dict(row, yaw=45)])))
        self.assertFalse(compare.match(dict(shots=[row]), dict(shots=[dict(row, empty=True)])))
