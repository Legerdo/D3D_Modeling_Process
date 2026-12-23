"""저장한 소체와 재수입한 GLB에 같은 공간 회전과 표정 값을 주어 실측한다."""
import sys
from math import degrees, radians
from pathlib import Path

import bpy
from mathutils import Vector, Quaternion
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.base import ROOT, need, safe, write
from scripts.bases.sections import correspondence, measure, topology, unit, track_band
from scripts.bases.tune import contacts
from scripts.bases.laterality import supports


STEPS = (("_025", .25), ("_050", .5), ("_075", .75), ("_100", 1.))
FRACTIONS = tuple(name for name, _ in STEPS)


def open_body(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if path.suffix == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    else:
        bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True, disable_bone_shape=True)
    scene = bpy.context.scene
    body, = [o for o in scene.objects if o.type == "MESH"]
    rig, = [o for o in scene.objects if o.type == "ARMATURE"]
    need(len(scene.objects) == 2 and not bpy.data.libraries and not bpy.data.texts and
         not bpy.data.actions and not body.animation_data and not rig.animation_data,
         "소체 외 연결·실행 자료가 포함돼 있습니다.")
    need(not body.hide_render and body.visible_get() and body.data.uv_layers.active and
         any(m.type == "ARMATURE" and m.object is rig for m in body.modifiers),
         "소체의 표시·UV·뼈대 연결 오류")
    return body, rig


def world(obj):
    bpy.context.view_layer.update()
    obj = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    points = np.zeros((len(obj.data.vertices), 3), np.float32)
    obj.data.vertices.foreach_get("co", points.ravel())
    matrix = np.array(obj.matrix_world)
    data = points @ matrix[:3, :3].T + matrix[:3, 3]
    need(np.isfinite(data).all(), "비정상 좌표")
    return data


def skeleton(rig):
    return {b.name: (b.parent.name if b.parent else "", np.array(rig.matrix_world @ b.head_local),
                     np.array(rig.matrix_world @ b.tail_local)) for b in rig.data.bones}


def exercises(bones):
    """각도는 제작 비교용이다. 휴식 시 이미 굽은 팔은 목표각까지 남은 양만 회전한다."""
    hands, limbs, wrists = {}, {}, {}
    for side, sign in (("_l", 1), ("_r", -1)):
        def head(key):
            return bones[key + side][1]

        upper = unit(head("lowerarm") - head("upperarm"))
        fore = unit(head("hand") - head("lowerarm"))
        bend = degrees(np.arccos(np.clip(upper @ fore, -1, 1)))
        limbs["lowerarm" + side] = (unit(np.cross(upper, [0, -1, 0])), 90 - bend)
        limbs["calf" + side] = (np.array([1, 0, 0]), 70)
        palm = (head("pinky_01") - head("index_01")) * sign
        wrists["hand" + side] = (unit(palm - (palm @ fore) * fore), 30)
        for finger in ("index", "middle", "ring", "pinky", "thumb"):
            for i, angle in enumerate((12, 24, 24) if finger == "thumb" else (30, 50, 30), 1):
                key = f"{finger}_0{i}" + side
                _, start, end = bones[key]
                tangent = unit(end - start)
                if finger == "thumb":
                    axis = np.cross(tangent, head("pinky_01") - start)
                    if i == 1:
                        direction = head("middle_02") - head("middle_01")
                        axis = np.cross(tangent, np.cross(palm, direction))
                        angle = 30
                else:
                    if finger == "index" and i == 1:
                        angle = 25
                    axis = palm - (palm @ tangent) * tangent
                hands[key] = (unit(axis), angle)
    return {"bend": limbs, "wrist": wrists, "curl": hands}


def sample_poses(obj, rig, tests, keys):
    rest = world(obj)
    frames, motion = {"rest": rest}, {}
    poses = rig.pose.bones
    for label, group in tests.items():
        axes = {}
        for name, (axis, angle) in group.items():
            orientation = (rig.matrix_world @ rig.data.bones[name].matrix_local).to_quaternion()
            axes[name] = orientation.inverted() @ Vector(axis)
            b = poses[name]
            b.rotation_mode = "QUATERNION"
            b.rotation_quaternion = Quaternion(axes[name], radians(angle))
            mm = float(np.linalg.norm(world(obj) - rest, axis=1).max() * 1000)
            need(mm > .3, name + " 개별 변형 없음")
            motion[name] = round(mm, 3)
            b.rotation_quaternion = Quaternion()
        for step, amount in STEPS:
            for name, (_, angle) in group.items():
                poses[name].rotation_quaternion = Quaternion(axes[name], radians(angle * amount))
            frames[label + step] = world(obj)
        for name in group:
            poses[name].rotation_quaternion = Quaternion()
    for key in keys:
        shape = obj.data.shape_keys.key_blocks[key]
        for step, amount in STEPS:
            shape.value = amount
            frames[key + step] = world(obj)
        distance = np.linalg.norm(frames[key + "_100"] - rest, axis=1)
        need(distance.max() > .0005 and np.count_nonzero(distance > .0001) >= 10,
             key + " 표정 변형 없음")
        need(np.allclose(frames[key + "_050"] - rest, (frames[key + "_100"] - rest) * .5, atol=2e-6),
             key + " 표정 중간값 오류")
        motion[key] = round(float(distance.max() * 1000), 3)
        shape.value = 0
    frames["return"] = world(obj)
    need(np.allclose(rest, frames["return"], rtol=0, atol=2e-6), "휴식 자세 복귀 실패")
    return frames, motion


def isolated_motion(body, rig, tests, bones):
    """동일 자세에서 한쪽만 굽혀 반대쪽 지지 정점과 말단 전체의 잔류 운동을 확인한다."""
    start = world(body)
    groups = {g.index: g.name for g in body.vertex_groups}
    weights = [[(groups[g.group], g.weight) for g in v.groups] for v in body.data.vertices]
    output = {}
    for fixed, moving, far, mask, _ in supports(start, bones, weights):
        indices = np.flatnonzero(mask)
        need(indices.size > 0, "반대쪽 검사 정점 없음 " + fixed)
        maximum = max((w for i in indices for n, w in weights[i] if n in far), default=0.)
        axis, angle = tests["bend"][moving]
        b = rig.pose.bones[moving]
        ori = (rig.matrix_world @ rig.data.bones[moving].matrix_local).to_quaternion()
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = Quaternion(ori.inverted() @ Vector(axis), radians(angle))
        movement = np.linalg.norm(world(body) - start, axis=1) * 1000.
        b.rotation_quaternion = Quaternion()
        need(movement.max() > .3, moving + " 정지 상태의 분리 검사는 무효입니다.")
        shift = float(movement[indices].max())
        output[fixed] = dict(moving=moving, samples=len(indices), max_weight=maximum,
                             max_mm=round(shift, 7), passed=maximum <= 1e-6 and shift <= .01)
    need(len(output) == 4 and np.allclose(start, world(body), atol=2e-6, rtol=0), "소체 좌우 시험 누락 또는 복귀 실패")
    return output


def inventory(body, rig):
    data = body.data
    groups = {g.index for g in body.vertex_groups if g.name in rig.data.bones}
    maximum, error = 0, 0.
    for vertex in data.vertices:
        row = [g.weight for g in vertex.groups if g.group in groups and g.weight > 0]
        maximum = max(maximum, len(row))
        error = max(error, abs(sum(row) - 1))
    need(maximum <= 4 and error < 1e-5, "가중치가 4개 이내·합계 1 범위를 벗어났습니다.")
    need(min(t.area for t in data.loop_triangles) > 0, "면적이 없는 삼각형")
    keys = list(data.shape_keys.key_blocks.keys())[1:] if data.shape_keys else []
    need(all(data.shape_keys.key_blocks[k].value == 0 for k in keys), "기본 표정은 중립이어야 합니다.")
    return dict(vertices=len(data.vertices), faces=len(data.polygons), triangles=len(data.loop_triangles),
                bones=len(rig.data.bones), max_influences=maximum, keys=keys)


def audit(folder, capture=None):
    body, rig = open_body(folder / "base.blend")
    native = inventory(body, rig)
    bones = skeleton(rig)
    faces = np.array([p.vertices[:] for p in body.data.polygons])
    native["topology"] = topology(faces)
    tests = exercises(bones)
    native["isolation"] = isolated_motion(body, rig, tests, bones)
    first, native["travel_mm"] = sample_poses(body, rig, tests, native["keys"])
    xyz = first["rest"]
    native["height_m"] = round(float(np.ptp(xyz[:, 2])), 6)
    if capture:
        labels = np.array([p.material_index for p in body.data.polygons])
        points = {k: v[1] for k, v in bones.items()}
        limb = {g.index for g in body.vertex_groups if g.name in ("upperarm_l", "lowerarm_l")}
        coverage = np.array([sum(g.weight for g in v.groups if g.group in limb)
                             for v in body.data.vertices])
        np.savez_compressed(capture, faces=faces, materials=labels,
                            elbow_faces=coverage[faces].mean(axis=1) > .5, **points, **first)
    body, rig = open_body(folder / "base.glb")
    exchange = inventory(body, rig)
    exchange["isolation"] = isolated_motion(body, rig, tests, bones)
    need(set(bones) == set(rig.data.bones.keys()) and native["triangles"] == exchange["triangles"]
         and native["keys"] == exchange["keys"], "GLB 뼈·삼각형·표정 목록 변경")
    second, exchange["travel_mm"] = sample_poses(body, rig, tests, native["keys"])
    match = correspondence(xyz, second["rest"])
    error = max(float(np.linalg.norm(first[key][match] - value, axis=1).max())
                for key, value in second.items())
    need(error < .00005, f"GLB 최대 정점 오차 {error * 1000:.5f} mm")
    # 실제로 분리된 모든 정점의 일치를 먼저 확인한 다음 단면별 대표를 읽는다.
    reverse = np.unique(match, return_index=True)[1]
    triangles = match[np.array([p.vertices[:] for p in body.data.polygons])]
    for report, frames, mesh in ((native, first, faces),
                                 (exchange, {k: v[reverse] for k, v in second.items()}, triangles)):
        report["crossings"] = {k: len(contacts(v, mesh)) for k, v in frames.items() if k != "return"}
        report["bands"] = {}
        sections = {}
        for label, group in tests.items():
            for name in group:
                if "_01_" in name:
                    continue
                parent, center, tip = bones[name]
                data = measure(xyz, faces, center, bones[parent][1], tip,
                               [frames[label + i] for i in FRACTIONS], name.startswith("thumb_02"))
                sections[name] = data
                if label == "bend":
                    report["bands"][name] = track_band(xyz, faces, center, bones[parent][1], tip,
                                                        [frames["bend" + i] for i in FRACTIONS])
        report["sections"] = sections
    warnings = [k for k in native["sections"] if min(item["sections"][k][metric]
                for item in (native, exchange) for metric in ("width_min", "area_min")) < .8]
    for item in (native, exchange):
        for name, band in item["bands"].items():
            if (min(band["area_min"], band["width_min"]) < .8 or min(band["volume"]) < .85
                    or max(band["volume"]) > 1.2) and name not in warnings:
                warnings.append(name)
    for table in (native, exchange):
        warnings.extend(k + "-isolation" for k, r in table["isolation"].items() if not r["passed"])
    return {"id": folder.name, "blender": bpy.app.version_string, "native": native, "glb": exchange,
            "angles_deg": {k: round(a, 3) for row in tests.values() for k, (_, a) in row.items()},
            "max_drift_mm": round(error * 1000, 6), "section_warnings": warnings}


if __name__ == "__main__":
    folder, result, *ids = sys.argv[sys.argv.index("--") + 1:]
    target = safe(ROOT, result)
    target.mkdir(parents=True, exist_ok=True)
    for key in ids:
        report = audit(safe(ROOT, folder + "/" + key), safe(target, key + ".npz"))
        write(safe(target, key + ".json"), report)
        print(key, "GLB drift mm", report["max_drift_mm"], "sections", report["section_warnings"], flush=True)
