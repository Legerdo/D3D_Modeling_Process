"""승인한 대리 원단의 월드 변위만 원래 메시의 로컬 보정 키로 전달한다."""
from pathlib import Path
import numpy as np

from scripts.base import need, job, safe, token
from scripts.cloth.bake import insert


def axes(a, b, c):
    """면이 회전할 때 겉면과 안감 사이의 거리를 유지한다."""
    def normalize(v):
        s = np.linalg.norm(v, axis=1)
        need(s.min() > 1e-12, "재생 중 대리 원단의 삼각형이 붕괴했습니다.")
        return v / s[:, None]
    tangent = normalize(b-a)
    normal = normalize(np.cross(tangent, c-a))
    return np.stack((tangent, np.cross(normal, tangent), normal), axis=1)


class Binding:
    def __init__(self, vertices, faces, points, distance):
        from mathutils.bvhtree import BVHTree
        need(distance > 0 and np.isfinite(distance), "표면 전달 거리가 필요합니다.")
        tree = BVHTree.FromPolygons(vertices.tolist(), faces.tolist(), all_triangles=True)
        hits = [tree.find_nearest(p, distance) for p in points]
        need(all(h[2] is not None for h in hits), "천과 부품 사이의 부착 거리 초과")
        self.gap = max(h[3] for h in hits)
        self.indices = faces[[h[2] for h in hits]]
        p = np.array([h[0][:] for h in hits])
        a, b, c = vertices[self.indices].transpose(1, 0, 2)
        frame = axes(a, b, c)
        n = np.cross(b-a, c-a)
        def coeff(r, s):
            return np.sum(np.cross(r, s)*n, axis=1)/np.sum(n*n, axis=1)
        u, v = coeff(b-p, c-p), coeff(c-p, a-p)
        self.weights = np.stack((u, v, 1-u-v), axis=1)
        self.offset = np.einsum("nij,nj->ni", frame, points-p)

    def surface(self, x):
        q = x[self.indices]
        frame = axes(*q.transpose(1, 0, 2))
        return np.einsum("ni,nij->nj", self.weights, q) + np.einsum("ni,nij->nj", self.offset, frame)


def skinning(obj):
    """제어용 그룹은 무시한다. 부피 보존이나 비선형 추가 수식어를 선형으로 역변환하지 않는다."""
    if not obj.modifiers:
        return None, None
    mod = obj.modifiers[0]
    need(len(obj.modifiers) == 1 and mod.type == "ARMATURE" and mod.object and mod.show_viewport
         and mod.show_render and not mod.use_deform_preserve_volume and not mod.use_bone_envelopes
         and mod.use_vertex_groups and not mod.vertex_group, "단일 선형 스키닝만 보정 키로 변환합니다.")
    rig = mod.object
    groups = {g.index:g.name for g in obj.vertex_groups
              if g.name in rig.data.bones and rig.data.bones[g.name].use_deform}
    rows = [(i, g.group, g.weight) for i, v in enumerate(obj.data.vertices) for g in v.groups
            if g.group in groups and g.weight > 0]
    need(rows, "스킨 미할당")
    ids, group, weights = np.asarray(rows).T
    ids, group = ids.astype(int), group.astype(int)
    sums = np.bincount(ids, weights, minlength=len(obj.data.vertices))
    need(np.max(abs(sums-1)) < 1e-4 and np.bincount(ids).max() <= 4, "정점당 1~4개 본과 합계 1이 필요합니다.")
    return rig, (groups, ids, group, weights/sums[ids])


def local_delta(obj, rig, weights, world):
    matrix = obj.matrix_world
    if not rig:
        return world @ np.linalg.inv(np.asarray(matrix)[:3,:3]).T
    groups, ids, group, amount = weights
    origin = rig.matrix_world.inverted() @ matrix
    maps = np.zeros((max(groups)+1,3,3))
    for i, name in groups.items():
        t = rig.matrix_world @ rig.pose.bones[name].matrix @ rig.data.bones[name].matrix_local.inverted() @ origin
        maps[i] = np.asarray(t)[:3,:3]
    linear = np.zeros((len(world), 3, 3))
    np.add.at(linear, ids, amount[:,None,None] * maps[group])
    need(np.linalg.svd(linear, compute_uv=False)[:, -1].min() > 1e-5, "스키닝 역변환 불안정")
    return np.linalg.solve(linear, world[:,:,None])[:,:,0]


def apply_cache(obj, stage_file, name, *, max_gap_m, action=None, start=1,
                tolerance_mm=.05, rank=32, prefix="Drape"):
    """기존 동작을 재생 중인 별도 Blender에서 호출한다. 첫 시점의 포즈와 fps를 미리 맞춘다."""
    import bpy
    from scripts.model_pipeline.joint_probe import vertices
    folder = job(Path(stage_file).resolve().parents[1])
    src = safe(folder, "source/" + token(name) + ".drape.npz", file=True)
    with np.load(src, allow_pickle=False) as archive:
        guide, solved = (archive[k].astype(float) for k in ("guide","positions"))
        faces, fps = archive["triangles"], int(archive["fps"])
    need(guide.shape == solved.shape and guide.ndim == 3 and guide.shape[-1] == 3 and len(guide) > 1 and
         np.isfinite(guide).all() and np.isfinite(solved).all() and
         np.allclose(guide[0], solved[0], rtol=0, atol=1e-6), "캐시 범위·초기 위치·좌표 오류")
    need(faces.dtype.kind in "iu" and faces.ndim == 2 and faces.shape[1] == 3 and
         0 <= faces.min() and faces.max() < guide.shape[1], "캐시 삼각형 오류")
    sc = bpy.context.scene
    need(bpy.app.background and abs(sc.render.fps/sc.render.fps_base - fps) < 1e-5,
         "별도 Blender에서 장면 속도를 계산본과 일치시키세요.")
    rig, weights = skinning(obj)
    need(not rig or (action and rig.animation_data and rig.animation_data.action == action),
         "보정할 본 동작을 활성화하고 같은 action을 지정하세요.")
    initial = sc.frame_current
    expected, delta = [], []
    try:
        for k, (before, after) in enumerate(zip(guide, solved)):
            sc.frame_set(k + start)
            dep = bpy.context.evaluated_depsgraph_get()
            points = vertices(obj, dep)
            if not k:
                link = Binding(before, faces, points, max_gap_m)
            diff = link.surface(after) - link.surface(before)
            expected.append(points + diff)
            delta.append(local_delta(obj.evaluated_get(dep), rig.evaluated_get(dep) if rig else None,
                                     weights, diff))
        sc.frame_set(start)
        record = insert(obj, np.asarray(delta), start, tolerance_mm=tolerance_mm/2,
                        rank=rank, prefix=prefix, action=action)
        maximum = 0.
        for i, target in enumerate(expected, start):
            sc.frame_set(i)
            current = vertices(obj, bpy.context.evaluated_depsgraph_get())
            maximum = max(maximum, float(np.linalg.norm(current-target, axis=1).max() * 1000))
        need(maximum <= tolerance_mm, "옷감 전달 후 실제 가동 오차 초과")
        return dict(record, mesh=obj.name, gap_mm=link.gap*1000, max_error_mm=maximum, frames=len(guide))
    finally:
        sc.frame_set(initial)
