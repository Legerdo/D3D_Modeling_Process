"""별도 Blender에서 편집본 코너, 내보낸 GLB 배열, 재수입한 코너와 접합 상태를 대조한다."""

import sys
from pathlib import Path
from math import radians

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

from scripts.base import ROOT, safe, load, write, need, sha
from scripts.appearance.glb import GLB
from scripts.appearance.contract import pose_frames
from scripts.appearance.views import semantic
from scripts.appearance.split_map import match, normal_stats, discontinuity
from scripts.appearance.seam_map import Boundary, ring, missing_edges, chain, allowed_hits


def data(seq, field, n, kind=np.float32):
    a = np.empty((len(seq), n), kind)
    seq.foreach_get(field, a.ravel())
    return a


def convert(a):
    return a[:, [0, 2, 1]] * np.array([1.0, 1.0, -1.0])


def coords(ob, dep):
    e = ob.evaluated_get(dep)
    a = data(e.data.vertices, "co", 3)
    m = np.array(e.matrix_world)
    return a @ m[:3, :3].T + m[:3, 3]


def find(objects, key):
    if key in objects:
        return objects[key]
    rows = [o for o in objects.values() if o.get("d3d_part") == key or o.data.name == key]
    need(len(rows) == 1, "부품 이름 대조 실패 " + key)
    return rows[0]


def combine(glb, key):
    start = 0
    tri = []
    p = []
    n = []
    uv = []
    bones = []
    for piece in glb.parts[key]:
        p.append(piece.xyz)
        need(piece.normals is not None, key + " 기본 법선 없음")
        n.append(piece.normals)
        tri.append(piece.triangles + start)
        start += len(piece.xyz)
        ta = piece.primitive["attributes"]
        if "TEXCOORD_0" in ta:
            uv.append(glb.array(ta["TEXCOORD_0"]))
        if piece.skin is not None:
            ji, wt, labels = piece.skin
            bones.extend(
                {labels[int(j)]: float(w) for j, w in zip(ix, v, strict=True) if w > 0}
                for ix, v in zip(ji, wt, strict=True)
            )
    tris = np.vstack(tri)
    return np.vstack(p), tris, np.vstack(n), np.vstack(uv)[tris.ravel()] if len(uv) == len(p) else None, bones


def mapping(ob, combined, mode, aliases, generator):
    m = ob.data
    tris = data(m.loop_triangles, "vertices", 3, np.int32)
    loops = data(m.loop_triangles, "loops", 3, np.int32).ravel()
    p, gt, gn, guv, weights = combined
    source = convert(data(m.vertices, "co", 3))
    uv = None
    if m.uv_layers.active and guv is not None:
        uv = data(m.uv_layers.active.uv, "vector", 2)[loops]
        uv[:, 1] = 1 - uv[:, 1]
    mm = match(source, tris, p, gt, src_uv=uv, out_uv=guv, import_order=(mode == "glb"))
    info = dict(
        source=len(source),
        exported=len(p),
        extra=len(p) - len(source),
        corners=len(loops),
        max_mm=mm.worst_mm,
        custom=bool(m.has_custom_normals),
        passed=True,
    )
    if weights and mode == "native":
        labels = {group.index: aliases.get(group.name, group.name) for group in ob.vertex_groups}
        rigs = [m.object for m in ob.modifiers if m.type == "ARMATURE" and m.object]
        valid = {aliases.get(b.name, b.name) for r in rigs for b in r.data.bones if b.use_deform}
        need(valid, "스킨 원본의 변형 본 누락 " + ob.name)
        native = [
            {labels[g.group]: float(g.weight) for g in v.groups if labels[g.group] in valid and g.weight > 0}
            for v in m.vertices
        ]
        # Blender I/O 5.2.40의 __get_bone_data는 0.0001 이하를 제거한 뒤 정규화한다.
        # 원본의 작은 가중치와 차이도 기록하고 다른 내보내기 도구에 소급하지 않는다.
        if generator.endswith("glTF Blender I/O v5.2.40"):
            info["unfiltered_error"] = mm.check_weights(native, weights, tolerance=1.0)
            trimmed = []
            for row in native:
                kept = {k: w for k, w in row.items() if w > 0.0001}
                total = sum(kept.values())
                need(total > 0, "유효한 본이 없습니다.")
                trimmed.append({k: v / total for k, v in kept.items()})
            native = trimmed
        info["weight_error"] = mm.check_weights(native, weights)
    return mm, loops, info


def compare_keys(ob, glb, key, match_info, combined, source_mapping, setup):
    mm, loops, _ = match_info
    p, _, norm, _, _ = combined
    mesh = ob.data
    # 같은 GLB 정점이 인접한 여러 면에서 반복됐어도 한 번만 센다.
    # 재수입에서 이미 분리된 점을 묶을 기준은 최초 편집 정점 번호다.
    _, corner = np.unique(mm.target, return_index=True)
    source = source_mapping.origin[mm.target[corner]]
    before = norm[mm.target[corner]]
    result = {}
    orig = mesh.shape_keys
    source_keys = {k.name for k in orig.key_blocks[1:] if semantic(k.name)} if orig else set()
    stored_keys = {k for k in glb.parts[key][0].targets if semantic(k)}
    if "form" in setup:
        from scripts.form.attachments import actions
        source_keys = set(actions(setup, key, [k.name for k in orig.key_blocks[1:]] if orig else []))
        groups = actions(setup, key, glb.parts[key][0].targets)
        stored_keys = set(groups)
    need(stored_keys == source_keys, key + " 표정 키 유실 또는 이름 불일치")
    need(orig is not None or not glb.parts[key][0].targets, key + " 재수입할 모프 정보가 없습니다.")

    def compare(samples, label):
        coords0 = p.astype(float)
        ns = norm.astype(float)
        for name, val in samples.items():
            start = 0
            for piece in glb.parts[key]:
                sl = slice(start, start + len(piece.xyz))
                attrs = piece.targets[name]
                if "POSITION" in attrs:
                    coords0[sl] += val * glb.array(attrs["POSITION"])
                if "NORMAL" in attrs:
                    ns[sl] += val * glb.array(attrs["NORMAL"])
                start = sl.stop
        if orig:
            for name, v in samples.items():
                need(name in orig.key_blocks, key + " 표정 키 없음 " + name)
                orig.key_blocks[name].value = v
        bpy.context.view_layer.update()
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        need(
            len(ev.vertices) == len(mesh.vertices) and len(ev.loops) == len(mesh.loops),
            "표정 중 연결 변화 " + key,
        )
        pos = convert(data(ev.vertices, "co", 3))
        actual = convert(data(ev.corner_normals, "vector", 3))[loops]
        target = ns[mm.target]
        row = normal_stats(actual, target)
        row["exported_vertex"] = int(mm.target[row["worst_corner"]])
        row["worst_vertex"] = int(source_mapping.origin[row["exported_vertex"]])
        row.update(
            position_max_mm=float(1000 * np.linalg.norm(pos[mm.origin] - coords0, axis=1).max()),
            split_mm=source_mapping.spread(coords0),
            discontinuity=discontinuity(source, before, target[corner]),
            evaluated_split=discontinuity(source, before, actual[corner]),
        )
        if orig is not None and (not samples or len(samples) == 1 and next(iter(samples.values())) == 1.0):
            block = orig.key_blocks[next(iter(samples), 0)]
            raw = convert(np.asarray(block.normals_split_get(), float).reshape(-1, 3))[loops]
            row["key_normals"] = normal_stats(raw, target)
        result[label] = row
        for name in samples:
            orig.key_blocks[name].value = 0.0

    compare({}, "neutral")
    if orig:
        keys = list(glb.parts[key][0].targets)
        if "form" not in setup:
            groups = {k:semantic(k) for k in keys if semantic(k)}
        supported = set(groups.values())
        for name in keys:
            if name in groups or not name.startswith(("Drape_", "Cue_")):
                weights = (0.5, 1.0) if name in groups else (1.0,)
                if "form" in setup and groups.get(name) == "open":
                    weights = (.12, .5, 1.)
                for q in weights:
                    compare({name: q}, name + "@" + str(q))
        if "smile" in supported and "open" in supported:
            if "form" in setup:
                compare({k:.5 for k,g in groups.items() if g in ("smile", "open")}, "mixed")
            else:
                original = {g:k for k,g in groups.items()}
                compare({original["smile"]: .5, original["open"]: .5}, "mixed")
        compare({}, "return")
    return result


def reset(mode, asset):
    if mode == "glb":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(
            filepath=str(asset),
            import_pack_images=True,
            disable_bone_shape=True,
            merge_vertices=False,
            import_shading="NORMALS",
        )
    else:
        bpy.ops.wm.open_mainfile(filepath=str(asset), load_ui=False, use_scripts=False)
    sc = bpy.context.scene
    objects = {o.name: o for o in sc.objects if o.type == "MESH"}
    rig = next((o for o in sc.objects if o.type == "ARMATURE"), None)
    if rig:
        rig.animation_data_clear()
        for b in rig.pose.bones:
            b.matrix_basis = Matrix.Identity(4)
        rig.data.pose_position = "REST"
    for o in objects.values():
        if o.data.shape_keys:
            keys = o.data.shape_keys
            keys.animation_data_clear()
            for k in keys.key_blocks[1:]:
                k.value = 0.0
    bpy.context.view_layer.update()
    return objects, rig


def sequence(cfg, profile, clothes):
    yield "rest", [], [], 1.0
    for item in clothes.get("poses", []):
        if item.get("rotations") or item.get("morphs"):
            yield "clothing/" + item["id"], item.get("rotations", []), item.get("morphs", []), 1.0
    for entry in cfg["poses"]:
        rots = []
        for r in entry.get("rotations", []):
            axis = next(a for a in profile["joints"][r["bone"]]["axes"] if a["id"] == r["axis"])
            rots.append(dict(bone=r["bone"], axis=axis["vector"], degrees=r["degrees"]))
        for i, x in enumerate(entry["samples"]):
            yield entry["id"] + "/" + str(i), rots, entry.get("morphs", []), x


def apply(rig, objects, rotations, morphs, weight, mode, aliases):
    if rig:
        for b in rig.pose.bones:
            b.matrix_basis = Matrix.Identity(4)
    for r in rotations:
        name = aliases.get(r["bone"], r["bone"])
        bone = rig.pose.bones[name]
        axis = (rig.matrix_world @ bone.bone.matrix_local).to_quaternion().inverted() @ Vector(
            r["axis"]
        ).normalized()
        bone.matrix_basis = (
            Quaternion(axis, radians(weight * r["degrees"])).to_matrix().to_4x4() @ bone.matrix_basis
        )
    for o in objects.values():
        if o.data.shape_keys:
            for k in o.data.shape_keys.key_blocks[1:]:
                k.value = 0.0
    for m in morphs:
        if mode in m.get("targets", ["glb", "native"]):
            ob = objects[m.get("mesh", m.get("part"))]
            ob.data.shape_keys.key_blocks[m["key"]].value = weight * m["value"]
    bpy.context.view_layer.update()


def contacts(objects, dep, sites, rule, label):
    a, b = rule["parts"]
    trees = []
    faces = []
    for name in (a, b):
        obj = objects[name].evaluated_get(dep)
        tris = data(obj.data.loop_triangles, "vertices", 3, np.int32)
        mapped = sites[name][tris]
        faces.append(mapped)
        trees.append(
            BVHTree.FromPolygons(coords(objects[name], dep).tolist(), tris.tolist(), all_triangles=True)
        )
    hits = trees[0].overlap(trees[1])
    allowed = allowed_hits(hits, faces, rule, label, {k: int(sites[k].max()) + 1 for k in (a, b)})
    info = dict(pair=[a, b], count=len(hits), allowed=allowed, passed=len(hits) == allowed)
    for expected in rule.get("reach", []):
        if label not in expected["at"]:
            continue
        source = coords(objects[a], dep)
        target = coords(objects[b], dep)
        need(set(expected["points"]) <= set(sites[a]) and set(expected["surface"]) <= set(sites[b]),
             "접촉 원본 정점 누락")
        mask = np.isin(faces[1], expected["surface"]).all(axis=1)
        need(mask.any(), "접촉 상대 영역에서 온전한 면을 찾을 수 없습니다.")
        region = BVHTree.FromPolygons(target.tolist(), tris[mask].tolist(), all_triangles=True)
        gaps, minima = [], []
        for index in expected["points"]:
            # 분할된 모든 사본 중 최대 이격을 기록하고 최소 이격도 검사한다.
            distances = [float(region.find_nearest(tuple(q))[3]) * 1000 for q in source[sites[a] == index]]
            gaps.append(max(distances))
            minima.append(min(distances))
            info["passed"] &= all(expected["min_mm"] - 1e-5 <= d <= expected["max_mm"] + 1e-5 for d in distances)
        check = dict(id=expected["id"], gaps_mm=gaps)
        if "purpose" in expected:
            check.update(purpose=expected["purpose"], nearest_mm=minima)
        info.setdefault("reach", []).append(check)
    return info


def camera_for_motion():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x = sc.render.resolution_y = 512
    sc.render.resolution_percentage = 100
    sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1.0
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.dither_intensity = 0
    sc.display.render_aa = "5"
    shading = sc.display.shading
    shading.color_type = "SINGLE"
    shading.single_color = (0.5, 0.57, 0.65)
    shading.light = "STUDIO"
    shading.studio_light = "paint.sl"
    shading.show_object_outline = False
    shading.show_cavity = True
    shading.show_shadows = False
    shading.show_specular_highlight = False
    shading.show_backface_culling = True
    sc.world = bpy.data.worlds.new("PoseBG")
    sc.world.color = (0.92, 0.92, 0.92)
    camera = bpy.data.objects.new("POSE_REVIEW", bpy.data.cameras.new("POSE_REVIEW"))
    sc.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    sc.camera = camera
    return camera


def photograph(camera, ob, pose, default, out, label, mode):
    cam = pose.get("camera", default)
    center = Vector(cam["center_m"])
    span = cam["span_m"]
    selection = sorted(pose.get("parts", ob.keys()))
    for key, obj in ob.items():
        obj.hide_render = key not in selection
    camera.rotation_euler = (radians(90 - cam["elevation"]), 0, radians(cam["yaw"]))
    camera.location = center + camera.rotation_euler.to_matrix() @ Vector((0.0, 0.0, max(1.0, span * 4.0)))
    camera.data.ortho_scale = span
    camera.data.clip_start = 0.0001
    camera.data.clip_end = max(1000.0, span * 10.0)
    file = mode + "_" + label.replace("/", "_") + ".png"
    path = safe(out, "poses/" + file)
    path.parent.mkdir(exist_ok=True)
    need(not path.exists(), "동작 사진 중복 " + file)
    bpy.context.scene.render.filepath = str(path)
    bpy.context.view_layer.update()
    need("FINISHED" in bpy.ops.render.render(write_still=True) and path.is_file(), "동작 촬영 실패 " + file)
    return dict(file=file, sha256=sha(path), camera=cam, parts=selection)


def placement(glb, items, aliases):
    """검사 부위에 들지 않은 장비까지 각 부품의 기준 자세·축·실제 크기를 확인한다."""
    result = {}
    dep = bpy.context.evaluated_depsgraph_get()
    for name, pieces in glb.parts.items():
        obj = find(items, aliases.get(name, name))
        xyz = convert(coords(obj, dep))
        bounds = np.array([xyz.min(0), xyz.max(0)])
        limits = []
        for piece in pieces:
            v, _ = piece.transform(piece.xyz)
            limits.extend((v.min(0), v.max(0)))
        other = np.array([np.min(limits, axis=0), np.max(limits, axis=0)])
        error = abs(bounds - other)
        result[name] = dict(
            bounds_m=bounds.tolist(),
            max_error_mm=float(error.max() * 1000),
            axis="XYZ"[np.unravel_index(np.argmax(error), error.shape)[1]],
        )
    return result


def examine(glb, native, out, setup):
    cfg = setup["config"]
    cloth = setup["cloth"]
    joints = setup["joints"]
    selected = set(setup["tracked"])
    maps = {}
    prod = {}
    bounds = {}
    normal = {}
    source_idx = {}
    bindings = {}
    fixed = {}
    summary = {}
    world = {}
    frames = pose_frames(cfg)
    anchors = {}
    paired = {}
    for mode, path in [("native", native), ("glb", glb.path)]:
        items, rig = reset(mode, path)
        names = {**cloth.get("aliases", {}), **joints.get("aliases", {})}
        aliases = names if mode == "glb" else {}
        mesh_aliases = (
            {**joints.get("mesh_aliases", {}), **cloth.get("mesh_aliases", {})} if mode == "glb" else {}
        )
        objects = {k: find(items, mesh_aliases.get(k, k)) for k in selected}
        world[mode] = placement(glb, items, mesh_aliases)
        if frames:
            camera = camera_for_motion()
            subjects = {k: find(items, mesh_aliases.get(k, k)) for k in glb.parts}
            v = np.array([r["bounds_m"] for r in world["native"].values()]).reshape(-1, 3)
            low, high = v.min(0), v.max(0)
            x, y, z = (low + high) / 2
            full = dict(
                center_m=[float(x), float(-z), float(y)],
                span_m=float(np.linalg.norm(high - low) * 1.05),
                yaw=45,
                elevation=0,
            )
        positions = {}
        surface = {}
        report = {}
        normals = {}
        for k in sorted(selected):
            obj = objects[k]
            print("MAP", mode, k, flush=True)
            packet = combine(glb, k)
            mm, loops, row = mapping(obj, packet, mode, names, glb.doc["asset"].get("generator", ""))
            if mode == "native":
                maps[k] = mm
                prod[k + "__vertex"] = mm.origin
                prod[k + "__corner"] = mm.target
            # GLB 분할 정점별로 최초 편집 정점을 기록한다. 간격도 전 구간 같은 대응으로 잰다.
            idx = maps[k].origin[mm.first]
            source_idx[k] = idx
            # 편집본에서 사각면을 임시로 쪼갠 대각선을 실제 봉제선으로 세지 않는다.
            surface[k] = idx[data(obj.data.edges, "vertices", 2, np.int32)]
            report[k] = row
            if k in setup["normal_parts"]:
                normals[k] = compare_keys(obj, glb, k, (mm, loops, row), packet, maps[k], setup)
            positions[k] = mm
        summary[mode] = report
        normal[mode] = normals
        if rig:
            rig.data.pose_position = "POSE"
        coverage = []
        for s in cloth.get("seams", []):
            edges = ring(s)
            missing = missing_edges(edges, surface[s["mesh"]])
            coverage.append(dict(id=s["id"], edges=len(edges), missing=missing, passed=not missing))
        for seam in cfg["seams"]:
            for side in ("a", "b"):
                end = seam[side]
                edges = chain(end["vertices"], seam["closed"])
                missing = missing_edges(edges, surface[end["part"]])
                coverage.append(
                    dict(id=seam["id"] + "/" + side, edges=len(edges), missing=missing, passed=not missing)
                )
        rows = []
        for label, rots, morphs, q in sequence(cfg, joints, cloth):
            apply(rig, objects, rots, morphs, q, mode, aliases)
            dep = bpy.context.evaluated_depsgraph_get()
            points = {}
            spread = {}
            for k in selected:
                v = coords(objects[k], dep)
                mm = positions[k]
                exported = v[mm.origin]
                points[k] = exported[maps[k].first]
                spread[k] = maps[k].spread(exported)
            # 복합 자세의 원본 점 번호는 중립에서 한 번 고정한다. 전체 접촉·봉제 검사와 별도다.
            if label == "rest":
                for k, p in points.items():
                    pick = np.linspace(0, len(p) - 1, min(96, len(p)), dtype=int)
                    anchors[k] = pick
                    prod[k + "__witness"] = pick
            witness = np.vstack([points[k][anchors[k]] for k in sorted(points)])
            if mode == "native":
                paired[label] = witness
            checks = []
            if label == "rest":
                fixed = {k: v.copy() for k, v in points.items()}
            for seam in cfg["seams"]:
                for first, second in [("a", "b"), ("b", "a")]:
                    a = seam[first]
                    b = seam[second]
                    x, y = points[a["part"]], points[b["part"]]
                    key = seam["id"] + "/" + first
                    if key not in bindings:
                        bind = Boundary.bind(x, y, a["vertices"], b["vertices"], seam["closed"])
                        bindings[key] = bind
                        prod["edge__" + key.replace("/", "__")] = np.column_stack(
                            (bind.ids, bind.segments, bind.t, bind.rest)
                        )
                    check = bindings[key].check(x, y, seam.get("min_mm", 0.0), seam["max_mm"])
                    checks.append(dict(id=key, **check))
            for c in cfg["contacts"]:
                checks.append(dict(id=c["id"], **contacts(objects, dep, source_idx, c, label)))
            movement = (
                max((np.linalg.norm(v - fixed[k], axis=1).max() for k, v in points.items()), default=0.0)
                * 1000
            )
            sample = dict(
                id=label,
                mix=q,
                motion_mm=float(movement),
                split_mm=max(spread.values(), default=0.0),
                checks=checks,
                passed=bool(all(c["passed"] for c in checks) and (q != 0 or movement < 0.01)),
            )
            if "refinement" in setup.get("form", {}):
                from scripts.form.movement import ring_shape
                sample["shape"] = ring_shape(points, setup["form"]["bands"])
            if mode == "glb":
                sample["paired_mm"] = float(np.linalg.norm(paired[label] - witness, axis=1).max() * 1000)
            if label in frames:
                sample["photo"] = photograph(camera, subjects, frames[label], full, out, label, mode)
            rows.append(sample)
        bounds[mode] = dict(rings=coverage, samples=rows)
    if "gaze" in setup:
        from scripts.gaze.probe import measure
        from tools.review.gaze_cross import measure as combined
        eyes = measure(glb, setup["gaze"])
        eyes["combined"] = combined(glb, setup["gaze"], setup["gaze_cross"], eyes, native=prod)
        write(out / "gaze.json", eyes)
    write(out / "placement.json", world)
    write(out / "split.json", summary)
    write(out / "normals.json", normal)
    write(out / "seams.json", bounds)
    with (out / "mapping.npz").open("xb") as f:
        np.savez_compressed(f, **prod)


if __name__ == "__main__":
    need(bpy.app.background and not bpy.data.filepath, "검사용 빈 Blender가 필요합니다.")
    native, asset, folder = sys.argv[sys.argv.index("--") + 1 :]
    out = safe(ROOT, Path(folder).relative_to(ROOT))
    setup = load(out / "probe.json")
    need(sha(native) == setup["native"] and sha(asset) == setup["asset"], "표본 파일 해시 불일치")
    examine(GLB(asset), Path(native), out, setup)
