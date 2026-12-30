"""전개도 · 가상 곡면 · 표정과 부위별 근거. 사용자 작업 폴더와 외부 가중치를 쓰지 않는다."""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from scripts import environment, plan
from scripts.base import Problem, ROOT, read, sha
environment.use_library()
import numpy as np

from scripts.appearance import views, display, contract as appearance
from scripts.form import anchors, contract, contours, movement, provenance, shape, comparison, states, finish, isolation
from scripts.candidates import geometry, registry
from tools.geometry import adjustments, curves
from tools.geometry.projection import Camera
from test_quality import design


def fresh():
    manifest, p = design()
    manifest.update(appearance=1, candidates=2, form=dict(version=2, sources=["illustration"]))
    p.update(appearance=1, candidates=dict(version=2, face=False, reason=""), form=contract.defaults(["illustration"]))
    return manifest, p


def view(name, angle, elevation=0, span=1., position=(0, 0, 0)):
    return dict(id=name, crop=[0, 0, 400, 300], pose="rest", image=1, landmarks=[],
                camera=dict(yaw=angle, elevation=elevation, distance_m=None, span_m=span, target_m=list(position)))


class Intake(unittest.TestCase):
    def test_new_registration_and_legacy(self):
        manifest, p = fresh()
        plan.validate(manifest, p)
        for where in ("form", "refinement"):
            q = deepcopy(p)
            if where == "form":
                q["form"] = contract.defaults(["illustration"], version=1)
            else:
                q["form"].pop("refinement")
            with self.assertRaises(Problem):
                plan.validate(manifest, q)
        manifest["form"]["version"] = 1
        p["form"] = contract.defaults(["illustration"], version=1)
        plan.validate(manifest, p)
        p["form"]["expressions"]["press"] = {"core": ["Press"]}
        with self.assertRaises(Problem):
            plan.validate(manifest, p)

    def test_single_anchor_different_centers_and_angles(self):
        _, p = fresh()
        target = np.array([.03, -.04, .12])
        p["views"] = [view("A", 0), view("B", -45, 10, .8, (.01, .02, .1)), view("C", 90), view("Tilt", 30)]
        for v in p["views"]:
            v["landmarks"] = [dict(id="eye", xy=Camera.from_view(v).project(target)[:2].tolist())]
        p["views"][2]["landmarks"][0]["xy"][0] += 30.
        p["views"][3]["pose"] = "other"
        cfg = p["form"]["refinement"]
        fit = anchors.common(p)["points"]["eye"]
        self.assertGreater(fit["residual_px"]["B"], 1.)
        self.assertAlmostEqual(fit["withheld_px"]["C"], 30.)
        cfg["anchors"].append(dict(view="C", point="eye", weight=0., note="가림"))
        value = anchors.common(p)
        np.testing.assert_allclose(value["points"]["eye"]["xyz_m"], target, atol=1.e-8)
        self.assertEqual([r["view"] for r in value["skipped"]], ["C", "Tilt"])
        p["views"][1]["camera"]["distance_m"] = 3
        self.assertIn("unavailable", anchors.common(p)["points"]["eye"])

    def test_common_ignores_parallel_views(self):
        _, p = fresh()
        p["views"] = [view("Front", 0), view("Back", 180)]
        for v in p["views"]:
            v["landmarks"] = [dict(id="lip", xy=[200, 150])]
        self.assertIn("unavailable", anchors.common(p)["points"]["lip"])

    def test_reject_entire_unreliable_proposal(self):
        p = dict(views=[view("test", 0)], form=contract.defaults(["measured"]))
        xy = {"L":[98, 100], "R":[200, 100], "tip":[146, 136]}
        row = dict(id="auto", view="test", controls=["L", "R"], source="정지 사진 별도 검증",
                   limit_px=4, predicted=deepcopy(xy), repeat=deepcopy(xy), sigma_px=dict.fromkeys(xy, .2))
        p["views"][0]["landmarks"] = [dict(id=k, xy=xy[k]) for k in ("L", "R")]
        p["form"]["refinement"]["proposals"] = [row]
        snapshot = deepcopy(p)
        self.assertEqual(anchors.proposals(p, "realistic")[0]["suggested"], {"tip":xy["tip"]})
        self.assertFalse(anchors.proposals(p, "anime")[0]["suggested"])
        self.assertEqual(p, snapshot)
        for table, key, bad, msg in [
            ("predicted", "R", [90, 100], "reversed"), ("predicted", "L", [70, 100], "scale"),
            ("repeat", "tip", [165, 112], "unstable"), ("predicted", "tip", [401, 10], "outside"),
            ("sigma_px", "tip", 200., "uncertain"),
        ]:
            with self.subTest(message=msg):
                q = deepcopy(p)
                q["form"]["refinement"]["proposals"][0][table][key] = bad
                report = anchors.proposals(q, "realistic")[0]
                self.assertIn(msg, report["reasons"])
                self.assertFalse(report["suggested"])
        row["repeat"].pop("L")
        self.assertIn("incomplete", anchors.proposals(p, "realistic")[0]["reasons"])

    def test_contract_rejects_unregistered_point(self):
        manifest, p = fresh()
        p["form"]["refinement"]["anchors"].append(dict(view="front", point="Unknown", weight=.5, note="가림"))
        with self.assertRaisesRegex(Problem, "기준점 가중치"):
            plan.validate(manifest, p)


def head():
    rows = [[-.08, .052, .055, .002, -.05, .35], [.0, .084, .071, .0, -.087, .54],
            [.07, .09, .08, .0, -.092, .62], [.145, .064, .053, 0, -.075, .48]]
    points = curves.loft_guides(rows, np.linspace(-.08, .145, 46), count=64).reshape(-1, 3)
    tri = []
    for i in range(len(points)-64):
        j = 64*(i//64)+(i+1)%64
        tri.extend([[i, j, j+64], [i, j+64, i+64]])
    tri = np.array(tri)
    edges = np.unique(np.sort(np.vstack([tri[:,[0,1]], tri[:,[1,2]], tri[:,[2,0]]]),axis=1),axis=0)
    guide = dict(iris_dx_m=.038, eye_z_m=.073, mouth_z_m=0., mid_x_m=0.)
    mask = np.ones(len(points), bool)
    fixed = points[:,2] < -.05
    return geometry.Region(points, edges, mask, fixed, {}, guide), tri


class Surfaces(unittest.TestCase):
    def test_detect_reversed_finish_even_if_all_points_moved(self):
        before = np.zeros((3, 3))
        selected = before + [0., .025, 0.]
        reverse = before + [.003, -.025, 0.]
        result = finish.alignment(before, selected, reverse)
        self.assertEqual(result, {"along":-1., "other_rms_mm":3.})
        self.assertIn("unavailable", finish.alignment(before, before, reverse))

    def test_custom_sections_on_rotated_part(self):
        a, _ = head()
        rotation = np.array([[0., 0., 1.],[1., 0., 0.],[0., 1., 0.]])
        base = dict(up=[0,1,0], front=[-1,0,0], sections=[[-.41,.6,0,0],[0,.75,.09,.04],[.46,.9,0,0]])
        b = geometry.Region(a.xyz@rotation, a.edges, a.mask, a.gain==0, base, a.guide)
        a.sections = base["sections"]
        steps = [geometry.recipe("cheek_curve",.6)]
        np.testing.assert_allclose(a.move(a.xyz, steps)@rotation,b.move(b.xyz, steps),atol=1.e-12)

    def test_interpolate_without_flat_spots_or_overshoot(self):
        x = [-1., 0., .35, 1.]
        y = [1., 2., .8, .1]
        z = np.linspace(-1., 1., 1001)
        q = curves.interpolate(x, y, z)
        self.assertTrue(np.all((q >= .1) & (q <= 2.)))
        np.testing.assert_allclose(curves.interpolate(x,y,x),y)
        # 좌우 구간에서 공통으로 쓰는 접선
        k = curves.interpolate(x, y, [.35-.00001,.35,.35+.00001])
        self.assertLess(abs(np.diff(k,2)[0])/.00001, .003)
        with self.assertRaises(Problem):
            curves.interpolate([0,1,1], [1,2,3], z)
        with self.assertRaises(Problem):
            curves.section_table([[0,.8,0,0],[.2,.8,.4,0],[.5,.8,0,0]])

    def test_default_four_and_pose_preservation(self):
        region, tri = head()
        req = shape.curve_request(shape.prepare(dict(form_version=2, profile="face", object="A", settings={})))
        self.assertEqual(len(req["recipes"]),4)
        poses, moved = {}, {}
        original = region.xyz
        key = original + [.004, .007, -.014]
        for name, steps in req["recipes"].items():
            q = region.move(original, steps)
            active = shape.focus_mask(region,req["settings"])
            poses[name] = q[active]
            moved[name] = contours.measure(q,tri,region.guide)
            self.assertTrue(np.array_equal(q[:,[0,2]], original[:,[0,2]]))
            protected = (original[:,2] <= -.04) | (original[:,2] >= .05) | (original[:,1] >= .0)
            self.assertTrue(np.array_equal(q[protected],original[protected]))
            np.testing.assert_allclose(region.move(key,steps)-q,key-original,atol=1.e-12)
        self.assertTrue(all(q["distinct"] for q in comparison.pairs(poses).values()))
        self.assertLess(moved["cand_02"]["roll"],moved["cand_01"]["roll"])
        self.assertLess(moved["cand_03"]["depth_drop_mm"],moved["cand_01"]["depth_drop_mm"])
        self.assertEqual(moved["cand_02"]["depth_drop_mm"],moved["cand_01"]["depth_drop_mm"])

    def test_side_distance_is_signed_and_symmetric(self):
        region,tri = head()
        line = np.array([[-.016,-.064,0],[0,-.070,0],[.016,-.064,0]])
        result = contours.measure(region.xyz,tri,region.guide,{"keys":line})
        m = result["margins"]["keys"]
        self.assertAlmostEqual(m["45"]["mm"], m["-45"]["mm"])
        self.assertGreater(m["45"]["mm"],0)
        line[:,1] -= .06
        self.assertLess(contours.margin(region.xyz,tri,line,0,.038)["45"]["mm"],0)
        self.assertIn("unavailable",contours.measure(region.xyz,tri,None))
        with self.assertRaises(Problem):
            shape.curve_request(dict(form_version=2, profile="finger",
                 recipes={"a":[dict(axis="lip_support")]},settings={}))

    def test_unknown_samples_stay_unknown(self):
        region,tri = head()
        beyond = dict(region.guide, mouth_z_m=.3, eye_z_m=.4)
        values = contours.measure(region.xyz,tri,beyond)
        self.assertTrue("unavailable" in values or values["roll"] is None)
        self.assertEqual(contours.cells(values), ["미확인"]*8)

    def test_projection_maps_indices_and_protects_neck(self):
        fields = np.zeros((2,5,3))
        fields[0,:,1] = [0,1,1,0,1]
        fields[1,:,2] = [1,1,0,1,1]
        source = .006*fields[0] - .002*fields[1]
        original = source.copy()
        cols = [3,2,1,0]
        pairs = [[p,i] for i,p in enumerate(cols)]
        disp, res = adjustments.project_delta(fields, source[cols], pairs, [1,1,1,1,0], 1.e-6)
        np.testing.assert_allclose(disp[:4],source[:4],atol=1.e-7)
        np.testing.assert_equal(disp[4],np.zeros(3))
        np.testing.assert_equal(source,original)
        self.assertLess(res["rms_mm"],.001)
        for bad in (pairs+[[9,1]], pairs+[[0,3]], [[0,1],[1,1],[2,3]]):
            with self.assertRaises(Problem):
                adjustments.project_delta(fields,source,bad,[1]*5,.2)

    def test_contact_only_when_marked_and_small(self):
        a = np.zeros((6,3))
        a[:,2] = [0.,.0009,.005,-.001,.0009,.0009]
        a[4,0] = .020
        b = np.zeros_like(a)
        x,y,ids = adjustments.close_strip(a,b,[0,0,1],[True]*5+[False],limit_mm=1.,lateral_mm=2.)
        self.assertEqual(ids,[1])
        self.assertAlmostEqual(x[1,2],y[1,2])
        np.testing.assert_allclose(x+y,a+b)
        self.assertEqual(a[1,2],.0009)

    def test_twist_uses_swing_and_cumulative_rotation(self):
        q = np.array([.5,.5,.5,.5])
        seq = adjustments.twist_samples(q,[0,0,1],[0,.5,1])
        np.testing.assert_allclose(seq[-1],q)
        self.assertAlmostEqual(seq[0,3],0.)
        np.testing.assert_allclose(seq,adjustments.twist_samples(-q,[0,0,1],[0,.5,1]))
        with self.assertRaises(Problem):
            adjustments.twist_samples([0,1,0,0],[0,0,1],[0,.25,1])


class FinalShape(unittest.TestCase):
    def test_isolation_both_sides_without_pixel_threshold_pass(self):
        a = np.zeros((8, 20, 3),dtype=np.uint8)
        a[:,5:11] = 180
        b = a.copy()
        b[:, 4] = 220
        b[0] = 0
        result = isolation.compare(a,b,np.zeros(3),45)
        self.assertEqual(result["peak_px"],1)
        self.assertEqual(result["lost_rows"],1)
        self.assertEqual(result,isolation.compare(a[:,::-1],b[:,::-1],np.zeros(3),315))
        self.assertNotIn("passed",result)
        self.assertIsNone(isolation.compare(a,np.zeros_like(b),np.zeros(3),45)["peak_px"])

    def test_unknown_pose_or_duplicate_mouth_layer(self):
        m,p=fresh()
        p["form"]["refinement"]["regions"] = [
            dict(id="Lip", part="core", action="press", vertices=[0,1], min_mm=0., max_mm=1.)]
        with self.assertRaisesRegex(Problem,"실제 표정"):
            plan.validate(m,p)
        p["form"]["expressions"]["press"] = {"core":["Squeeze"]}
        plan.validate(m,p)
        p["form"]["refinement"]["oral"] = dict(skin="core",rim=["cover"],inside=["core"])
        p["candidates"]["face"] = True
        with self.assertRaisesRegex(Problem,"서로 다른 입 주변 부품"):
            plan.validate(m,p)

    def test_rings_do_not_shrink_under_rotation(self):
        p = np.array([[x,y,z] for z in [0., .1] for x,y in [(1.,0.),(0.,.1),(-1.,0.),(0.,-.1)]])
        band = [dict(id="Wrist",part="Bar",rings=[list(range(4)),list(range(4,8))])]
        raw = movement.ring_shape(dict(Bar=p),band)
        rot = movement.ring_shape(dict(Bar=p[:,[2,0,1]] + [1,2,3]),band)
        np.testing.assert_allclose(raw["Wrist"]["radius_mm"],rot["Wrist"]["radius_mm"])
        np.testing.assert_allclose(raw["Wrist"]["axis_mm"],rot["Wrist"]["axis_mm"])
        movement.verify_rings(raw,band)
        raw["Wrist"]["radius_mm"][1] = float("nan")
        with self.assertRaises(Problem):
            movement.verify_rings(raw,band)

    def test_real_skin_pivots_and_wrong_part(self):
        g = SimpleNamespace(doc={"skins":[{"joints":[1]}]},nodes=[{"skin":0},{"name":"wrist"}],
                            matrices={0:np.eye(4),1:np.eye(4)})
        g.matrices[1][:3,3] = [.01,.2,.03]
        r = dict(bone="wrist",id="W",origin_m=[.01,-.03,.2],max_mm=.1)
        self.assertTrue(movement.pivots(g,[r])[0]["passed"])
        g.matrices[1][2,3] += .002
        self.assertFalse(movement.pivots(g,[r])[0]["passed"])
        g.doc["skins"][0]["joints"] = []
        with self.assertRaises(Problem):
            movement.pivots(g,[r])

    def test_role_samples_and_protected_split(self):
        f=contract.defaults(["illustration"])
        guard=dict(part="Top",id="Side",action="press",vertices=[0],min_mm=0,max_mm=.2)
        f["refinement"]["regions"]=[guard]
        frames=[dict(id=k,visible=[0],actual_weights={"0":[w]})
                for k,w in [("press_50_pbr",.5),("press_100_pbr",1.),("return",0.)]]
        g=SimpleNamespace(parts={"Top":[SimpleNamespace(node=0,targets={"Tense":{}})]})
        def posed(g,name,overrides):
            q=np.zeros((3,3))
            q[1,2]=overrides[name]["Tense"]*.001
            return q
        def check():
            return movement.evaluate(g,dict(form=f),dict(shots=frames),{"Top__vertex":np.array([0,0,1])},{},
                                     lambda name,mode:np.zeros((3,3)))
        with patch.object(states,"samples",posed):
            self.assertFalse(check()["passed"])
            guard.update(min_mm=.8,max_mm=1.2)
            self.assertTrue(check()["passed"])
            frames[-1]["actual_weights"]["0"]=[.5]
            self.assertFalse(check()["passed"])
            frames.pop()
            with self.assertRaises(Problem):
                check()

    def test_cameras_for_layer_isolation_and_explicit_keys(self):
        m,p=fresh()
        p["candidates"]["face"]=True
        p["kind"]="character"
        p["form"]["refinement"]["oral"]=dict(skin="Skin",rim=["Plate"],inside=["Inset"])
        p["form"]["expressions"]={"corner":{"Plate":["Bow"]},"cheek":{"Skin":["Rise"]}}
        settings=appearance.defaults()
        settings["face"]=dict(center_m=[0,0,1.4],span_m=.34)
        mesh={k:[SimpleNamespace(targets=dict.fromkeys(t),weights=[0.]*len(t),node=i)]
              for i,(k,t) in enumerate([("Skin",["Rise"]),("Plate",["Bow"]),("Inset",[])])}
        glb=SimpleNamespace(parts=mesh, by_node={a[0].node:k for k,a in mesh.items()},doc={})
        meta=dict(parts={k:dict(node=v[0].node)for k,v in mesh.items()},bounds_m=[[0,0,0],[1,2,1]],features=[])
        with patch.object(views,"selection",return_value=({"worn":list(mesh)},[])):
            _,shots=views.shots(p,settings,meta,glb)
        by_id={q["id"]:q for q in shots}
        self.assertEqual(sum(s["category"]=="oral"for s in shots),8)
        for k in ("center","yaw","span_m","ibl_rotation"):
            self.assertEqual(by_id["face_worn_045"][k],by_id["oral_skin_045"][k])
        self.assertEqual(by_id["oral_rim_060"]["nodes"],[0,1])
        self.assertEqual(by_id["oral_skin_060"]["nodes"],[0])
        self.assertEqual(by_id["corner_50_pbr"]["weights"],{"1":[.5]})
        self.assertIn("볼 올림", display.caption(by_id["cheek_100_pbr"],False))

    def test_contact_and_clearance(self):
        m,p=fresh()
        plan.validate(m,p)
        cfg=appearance.defaults()
        bounds=dict(id="Lip",points=[0],surface=[0,1,2],at=["rest"],min_mm=0.,max_mm=1.,purpose="touch")
        cfg["contacts"]=[dict(id="Mouth",parts=["core","cover"],reach=[bounds])]
        appearance.validate(cfg,p)
        bounds["purpose"]="thickness"
        with self.assertRaises(Problem):
            appearance.validate(cfg,p)
        bounds["min_mm"]=.01
        appearance.validate(cfg,p)

    def test_versions_reject_mixed_tools_and_downgrade(self):
        a=read(ROOT,"scripts/compatibility/candidates_1_5.json")
        self.assertTrue(registry.compatible(a["form_1_6"],registry.tools(),1))
        self.assertFalse(registry.compatible(a["before"],registry.tools(),1))
        self.assertFalse(registry.compatible(a["form_1_6"],registry.tools(),2))
        changes=read(ROOT,"scripts/compatibility/source_1_6.json")
        # 승인 당시 두 단계의 실재 서명으로 호환 경계를 검사한다. 새 투영 잠금은 별도 제작이다.
        later=read(ROOT,"scripts/compatibility/source_1_7.json")
        table={k:later.get(k,v)["current"]for k,v in changes.items()}
        new=dict(tools=table,job_files={"a":"original"})
        old=dict(tools={k:v["previous"]for k,v in changes.items()if v["previous"]},job_files={"a":"original"})
        self.assertTrue(provenance.same_source({"form":{"version":1}},old,new))
        self.assertFalse(provenance.same_source({"form":{"version":2}},old,new))
        exact_16=dict(new,tools={k:v["current"]for k,v in changes.items()})
        self.assertTrue(provenance.same_source({"form":{"version":1}},old,exact_16))
        # 공정 코드 한 파일만 바뀌어도 이전 승인을 물려받을 수 없다.
        live={k:sha(ROOT/k)for k in changes}
        for path in ("scripts/workflow.py","scripts/reference/inputs.py","scripts/appearance/display.py"):
            with self.subTest(path=path):
                mixed=dict(new,tools={**table,path:live[path]})
                self.assertFalse(provenance.same_source({"form":{"version":1}},old,mixed))
        self.assertFalse(provenance.same_source({"form":{"version":1}},old,dict(new,tools=live)))
        new["tools"]["tools/geometry/curves.py"]="0"*64
        self.assertFalse(provenance.same_source({"form":{"version":1}},old,new))


if __name__=="__main__":
    unittest.main()
