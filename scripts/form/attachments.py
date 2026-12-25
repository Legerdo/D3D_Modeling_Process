"""공통 초안에서 고정한 지지 삼각형을 따라 후보와 표정을 함께 옮긴다."""

import numpy as np

from ..base import need, digest
from ..candidates.geometry import signature, index_mask


def actions(plan, part, names):
    from ..appearance.views import semantic

    explicit = plan["form"]["expressions"]
    result = {}
    for k, mapping in explicit.items():
        if part in mapping:
            need(set(mapping[part]) <= set(names), part + "에 등록한 표정 키가 없습니다.")
            result.update({name: k for name in mapping[part]})
    for name in names:
        role = semantic(name)
        if role and part not in explicit.get(role, {}):
            result.setdefault(name, role)
    return result


def weights(tri, anchors):
    p = tri[:, 0]
    a, b, c = tri[:, 1] - p, tri[:, 2] - p, anchors - p

    def dot(u, v):
        return np.einsum("ij,ij->i", u, v)

    aa, ab, bb, ac, bc = dot(a, a), dot(a, b), dot(b, b), dot(a, c), dot(b, c)
    denom = aa * bb - ab * ab
    need(len(tri) and (denom > 1e-28).all(), "부속 지지면이 붕괴했습니다.")
    u, v = (bb * ac - ab * bc) / denom, (aa * bc - ab * ac) / denom
    w = np.column_stack((1. - u - v, u, v))
    need(np.isfinite(w).all() and w.min() >= -.005, "지지 삼각형을 벗어난 부속 대응점")
    w = np.maximum(w, 0)
    return w / w.sum(axis=1, keepdims=True)


def follow(delta, indices, barycentric):
    return np.einsum("ijk,ij->ik", delta[indices], barycentric)


def blocks(obj):
    mesh = obj.data
    keys = mesh.shape_keys
    return [mesh.vertices, *([b.data for b in keys.key_blocks] if keys else [])]


def key_names(obj):
    keys = obj.data.shape_keys
    return [b.name for b in keys.key_blocks[1:]] if keys else []


def anchor(points, surface, item):
    from mathutils.bvhtree import BVHTree

    if "surface" in item:
        selected = index_mask(len(surface.base), item["surface"], "부속 지지")
        need(surface.area.mask[selected].all(), "지지점이 대상 부위를 벗어났습니다.")
    else:
        selected = surface.area.mask
    triangles = surface.tri[selected[surface.tri].all(axis=1)]
    need(len(triangles), "지지할 삼각형을 찾을 수 없습니다.")
    xyz = surface.world(surface.base)
    tree = BVHTree.FromPolygons(xyz.tolist(), triangles.tolist(), all_triangles=True)
    nearest = [tree.find_nearest(tuple(p)) for p in points]
    need(nearest and all(r[2] is not None for r in nearest), "부속 최근접 대응 실패")
    gap = float(max(r[3] for r in nearest) * 1000)
    need(gap <= item["max_mm"] + 1e-5, item["part"] + f" 지지면 거리 {gap:.4f} mm 초과")
    ids = triangles[[r[2] for r in nearest]]
    return ids, weights(xyz[ids], np.array([r[0][:] for r in nearest])), gap


class Bindings:
    def __init__(self, ctx, surface):
        from ..candidates.surface import positions

        self.surface = surface
        self.entries = []
        control_keys = key_names(surface.obj)
        roles = actions(ctx.plan, surface.req["object"], control_keys)
        cfg = surface.req["settings"]
        specs = {r["part"]: r for r in cfg.get("attachments", [])}
        oral = {"open", "smile", "corner", "pucker", "press", "thrust", "cheek"}
        if surface.req["profile"] == "face":
            from ..plan import shown
            included = {surface.req["object"], *cfg.get("context", [])}
            for v in ctx.plan["views"]:
                if v["id"] not in surface.req["views"]:
                    continue
                for name in set(shown(ctx.parts, v)) & set(ctx.objects) - included:
                    roles_in_view = actions(ctx.plan, name, key_names(ctx.objects[name]))
                    need(not set(roles_in_view.values()) & oral,
                         name + " 표정 부속을 context와 attachments에 등록하세요.")
        for name in cfg.get("context", []):
            ob = ctx.objects[name]
            keys = key_names(ob)
            functions = actions(ctx.plan, name, keys)
            if surface.req["profile"] == "face" and set(functions.values()) & oral:
                need(name in specs, name + " 입 주변 표정 부속은 attachments에서 연동 또는 고정 이유를 지정하세요.")
            if name not in specs:
                continue
            item = specs[name]
            matrix = np.array(ob.matrix_world)
            need(abs(np.linalg.det(matrix[:3, :3])) > 1e-14 and ob.data.users == 1,
                 name + " 부속 변환 또는 공유 메시 오류")
            if ob.data.shape_keys:
                need(ob.data.shape_keys.use_relative and all(
                    abs(k.value) < 1e-7 for k in ob.data.shape_keys.key_blocks[1:]), "부속은 상대 표정의 중립으로 준비하세요.")
            arrays = [positions(x) for x in blocks(ob)]
            need(len(arrays) == 1 or np.array_equal(arrays[0], arrays[1]), name + " 부속의 기본 표정 불일치")
            pins = None
            mode = item.get("mode", "follow")
            if mode == "line":
                from .lips import line_binding
                line = cfg["contact_line"]
                need(max(line) < len(surface.base) and surface.area.mask[line].all(),
                     "공통 입선이 조형 영역을 벗어났습니다.")
                pins = line_binding(arrays[0] @ matrix[:3, :3].T + matrix[:3, 3],
                                    surface.world(surface.base), line, item["max_mm"])
            elif mode == "follow":
                pins = anchor(arrays[0] @ matrix[:3, :3].T + matrix[:3, 3], surface, item)
            # 목표 키의 이름이 다를 때 같은 용도의 유일한 키로 대응한다.
            src = [0, 0] if len(arrays) > 1 else [0]
            for key in keys:
                group = functions.get(key)
                candidates = [k for k in control_keys if group and roles.get(k) == group]
                match = key if key in control_keys and roles.get(key) == group else None
                if not match and candidates:
                    need(len(candidates) == 1, name + " 표정 키 연동이 모호합니다. 같은 키 이름을 사용하세요.")
                    match = candidates[0]
                src.append(2 + control_keys.index(match) if match else 0)
            self.entries.append((ob, matrix, arrays, src, pins, name, mode))

    def apply(self, deformed):
        import bpy

        rest = [self.surface.base, *self.surface.saved]
        summary = {}
        for ob, matrix, arrays, src, pins, name, mode in self.entries:
            need(np.array_equal(np.asarray(ob.matrix_world), matrix), "비교 도중 부속의 기본 변환이 바뀌었습니다.")
            values, peak = [], 0.
            for original, slot in zip(arrays, src, strict=True):
                target = original
                if pins is not None:
                    ids, w, _ = pins
                    delta = (deformed[slot].astype(float) - rest[slot]) @ self.surface.matrix[:3, :3].T
                    shift = follow(delta, ids, w)
                    peak = max(peak, float(np.linalg.norm(shift, axis=1).max() * 1000))
                    target = (original + shift @ np.linalg.inv(matrix[:3, :3]).T).astype("f4")
                need(np.isfinite(target).all(), "부속 보정값 오류")
                values.append(target)
            self._set(ob, values)
            summary[name] = dict(
                mode=mode,
                rest_gap_mm=None if pins is None else pins[2], peak_mm=peak,
                signature=digest([matrix.tolist(), key_names(ob), src, *map(signature, values)]),
            )
        bpy.context.view_layer.update()
        return summary

    @staticmethod
    def _set(obj, arrays):
        for group, xyz in zip(blocks(obj), arrays, strict=True):
            group.foreach_set("co", xyz.ravel())
        obj.data.update()
        obj.update_tag()

    def reset(self):
        for ob, _, arrays, _, _, _, _ in self.entries:
            self._set(ob, arrays)
