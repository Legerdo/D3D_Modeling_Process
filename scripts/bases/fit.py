"""잠긴 소체의 정점·표정·뼈에 같은 공간 변형을 적용한다. Blender에서만 호출한다."""
from pathlib import Path
import bpy
from mathutils import Vector
import numpy as np

from scripts.base import job, need, read, safe, sha
from scripts.bases.library import SELECTED, SURFACE
from scripts.bases.sections import topology

IDENTITY = ((0., 0., 1., 1.), (1., 1., 1., 1.))


def mapping(bottom, original, height_m, sections, deform):
    """단면표의 행은 원래 높이 비율, 목표 높이 비율, 가로·깊이 배율이다."""
    rows = np.asarray(sections, dtype=float)
    need(rows.ndim == 2 and rows.shape[1] == 4 and len(rows) >= 2 and np.isfinite(rows).all(),
         "단면표는 4열의 유한한 숫자로 작성하세요.")
    need((rows[0, :2] == 0).all() and (rows[-1, :2] == 1).all()
         and (np.diff(rows[:, :2], axis=0) > 0).all() and (rows[:, 2:] > 0).all(),
         "높이는 0에서 1까지 순서대로, 폭·깊이는 양수여야 합니다.")
    height = original if height_m is None else height_m
    need(type(height) in (int, float) and np.isfinite(height) and height > 0, "높이는 미터 단위 양수입니다.")

    def transform(points):
        result = np.array(points, dtype=float)
        z = (result[:, 2] - bottom) / original
        for axis in range(2):
            result[:, axis] *= height / original * np.interp(z, rows[:, 0], rows[:, axis + 2])
        # 두상 밖의 보조 뼈도 길이를 잃지 않게 구간 밖은 같은 축척으로 연장한다.
        result[:, 2] = height * (np.interp(z, rows[:, 0], rows[:, 1]) + z - np.clip(z, 0, 1))
        if deform is not None:
            result = np.asarray(deform(result), dtype=float)
        need(result.shape == np.shape(points) and np.isfinite(result).all(), "공간 변형의 정점 수·좌표 오류")
        return result

    return transform


def refit(body, rig, *, height_m=None, sections=IDENTITY, deform=None):
    """중립 자세에 적용한다. 이미 추가한 다른 부품은 제작자가 다시 맞춘다."""
    mesh = body.data
    need(not rig or all(np.allclose(b.matrix_basis, np.eye(4), atol=1e-6) for b in rig.pose.bones),
         "휴식 자세에서 소체를 조정하세요.")
    coords = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", coords.ravel())
    transform = mapping(float(coords[:, 2].min()), float(np.ptp(coords[:, 2])), height_m, sections, deform)
    if mesh.shape_keys:
        for block in mesh.shape_keys.key_blocks:
            pos = np.empty_like(coords)
            block.data.foreach_get("co", pos.ravel())
            block.data.foreach_set("co", transform(pos).astype(np.float32).ravel())
    mesh.vertices.foreach_set("co", transform(coords).astype(np.float32).ravel())
    mesh.update()
    if rig:
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            bones = list(rig.data.edit_bones)
            points = [[b.head[:], b.tail[:], (b.head + b.z_axis * b.length)[:]] for b in bones]
            mapped = transform(np.reshape(points, (-1, 3))).reshape((-1, 3, 3))
            for bone, (head, tip, up) in zip(bones, mapped):
                need(np.linalg.norm(tip - head) > 1e-6, "뼈 길이 소실 " + bone.name)
                bone.head, bone.tail = head, tip
                bone.align_roll(Vector(up - head))
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


def check(body, selected, rig):
    model = selected["model"]
    need(body.get("base_id") == model["id"] and body.get("base_sha256") == model["sha256"],
         "선정한 소체와 다른 부품입니다.")
    mesh = body.data
    faces = np.array([face.vertices[:] for face in mesh.polygons])
    need(len(mesh.vertices) == model["vertices"] and topology(faces) == model["topology"],
         "소체의 정점 순서 또는 면 연결 변경")
    keys = mesh.shape_keys.key_blocks if mesh.shape_keys else {}
    need(set(model["keys"]).issubset(keys.keys()), "표정 키 누락")
    if rig:
        need(len(rig.data.bones) >= model["bones"] and
             any(m.type == "ARMATURE" and m.object == rig for m in body.modifiers), "기준 뼈대 연결 누락")


def attach(ctx, stage_file, *, height_m=None, sections=IDENTITY, deform=None):
    """선정 사본만 로컬 객체로 추가한다. 원화·카메라·다른 장면은 가져오지 않는다."""
    folder = job(Path(stage_file).resolve().parents[1])
    need(ctx.stage["id"] == "head" and ctx.rig is None, "두상 단계에서 소체를 한 번만 등록하세요.")
    lock = read(folder, "review_lock.json")
    for name in (SELECTED, SURFACE):
        need(lock["inputs"].get(name) == sha(safe(folder, name, file=True)), "잠금에 없는 소체 " + name)
    chosen = read(folder, SELECTED)
    need(chosen["model"]["sha256"] == lock["inputs"][SURFACE], "선정 사본 해시 불일치")
    prior = {lib.as_pointer() for lib in bpy.data.libraries}
    path = str(safe(folder, SURFACE, file=True))
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        need(set(src.objects) == {"Base", "RIG"}, "기준 소체 객체 구성 오류")
        dst.objects = ["Base", "RIG"]
    obj, rig = dst.objects
    # Append 뒤 저장 전까지만 남는 빈 Library도 이번에 생성한 것에 한해 해제한다.
    for lib in list(bpy.data.libraries):
        if lib.as_pointer() not in prior and lib.filepath == path:
            need(not lib.users_id, "외부 라이브러리 연결을 허용하지 않습니다.")
            bpy.data.libraries.remove(lib)
    for ob in (obj, rig):
        bpy.context.scene.collection.objects.link(ob)
    obj["base_sha256"] = chosen["model"]["sha256"]
    if not ctx.plan["rig"]:
        obj.parent = None
        obj.modifiers.clear()
        obj.vertex_groups.clear()
        bpy.data.objects.remove(rig, do_unlink=True)
        rig = None
    ctx.rig = rig
    ctx.add(chosen["part"], obj)
    refit(obj, rig, height_m=height_m, sections=sections, deform=deform)
    check(obj, chosen, rig)
    return obj


def bind_layer(ctx, key, *, max_gap_m, body_key="BodyBase", allowed_bones=None):
    """붙는 외피의 정점마다 가장 가까운 중립 표면에서 네 개까지의 변형 가중치를 보간한다."""
    from mathutils.bvhtree import BVHTree

    rig = ctx.rig
    need(rig and key != body_key and body_key in ctx.objects and key in ctx.objects,
         "등록한 소체와 별도 외피, 뼈대가 필요합니다.")
    need(type(max_gap_m) in (float, int) and np.isfinite(max_gap_m) and max_gap_m > 0,
         "부착 거리는 미터 단위 양수입니다.")
    allowed = set(allowed_bones) if allowed_bones is not None else set(rig.data.bones.keys())
    need(allowed and allowed <= set(rig.data.bones.keys()), "허용 본 목록을 확인하세요.")
    body, layer = ctx.objects[body_key], ctx.objects[key]
    need(not layer.vertex_groups and not layer.modifiers, "외피의 기존 가중치·수정자를 덮어쓰지 않습니다.")
    need(all(np.allclose(b.matrix_basis, np.eye(4), atol=1e-6) for b in rig.pose.bones),
         "중립 자세에서 부착하세요.")
    bpy.context.view_layer.update()
    points = [body.matrix_world @ v.co for v in body.data.vertices]
    faces = [tuple(t.vertices) for t in body.data.loop_triangles]
    surface = BVHTree.FromPolygons(points, faces, all_triangles=True)
    mapped, gaps = [], []
    for v in layer.data.vertices:
        hit, _, index, gap = surface.find_nearest(layer.matrix_world @ v.co, max_gap_m)
        need(index is not None, f"{key}/{v.index} 부착 거리 초과")
        a, b, c = (points[i] for i in faces[index])
        normal = (b - a).cross(c - a)
        need(normal.length_squared > 0, "바탕 삼각형의 면적이 0입니다.")
        u = (b - hit).cross(c - hit).dot(normal) / normal.length_squared
        w = (c - hit).cross(a - hit).dot(normal) / normal.length_squared
        row = {}
        for idx, factor in zip(faces[index], (u, w, 1 - u - w)):
            for g in body.data.vertices[idx].groups:
                name = body.vertex_groups[g.group].name
                if name in rig.data.bones and rig.data.bones[name].use_deform:
                    row[name] = row.get(name, 0) + max(factor, 0.) * g.weight
        need(row and max(row, key=row.get) in allowed, f"{key}/{v.index} 다른 부위가 더 가깝습니다.")
        top = sorted(((n, x) for n, x in row.items() if n in allowed and x > 1e-6),
                     key=lambda pair: -pair[1])[:4]
        total = sum(x for _, x in top)
        need(total > 0, f"{key}/{v.index} 유효한 원본 가중치 없음")
        mapped.append({n: x / total for n, x in top})
        gaps.append(gap)
    # 전 정점이 통과한 후에만 외피를 변경한다. 본체와 같은 선형 스키닝을 사용한다.
    need(gaps, "빈 외피")
    ctx.bind(key, lambda co, i: mapped[i])
    next(m for m in layer.modifiers if m.type == "ARMATURE").use_deform_preserve_volume = False
    return {"vertices": len(mapped), "max_gap_m": max(gaps),
            "bones": sorted({name for weights in mapped for name in weights})}
