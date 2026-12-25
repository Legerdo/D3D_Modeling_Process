"""Blender 조형 부위의 접합 경계와 표정, 위상을 초안과 선발본 사이에 보존한다."""

from collections import defaultdict
import bpy
import numpy as np

from ..appearance import shape
from ..base import need, digest, ROOT, safe
from ..bases.sections import topology
from ..bases.tune import contacts
from .geometry import Region, index_mask, signature, measure


def positions(items):
    data = np.empty((len(items), 3), np.float32)
    items.foreach_get("co", data.ravel())
    return data


def structure(obj, rig, *, bones=None, initial_groups=None, initial_keys=None):
    mesh = obj.data
    blocks = mesh.shape_keys.key_blocks if mesh.shape_keys else []
    # 이후 모발용 본과 독립 표정 키를 추가해도 원래 리그·가중치와 기본 키는 그대로여야 한다.
    groups = list(obj.vertex_groups)[:initial_groups]
    if bones is None:
        bones = [b.name for b in rig.data.bones] if rig else []
    need(not bones or (rig and all(k in rig.data.bones for k in bones)), "후보 리그의 본 누락")
    tracked = [rig.data.bones[k] for k in bones]
    keep = list(blocks)[:initial_keys]
    return digest(
        dict(
            mesh=[list(f.vertices) for f in mesh.polygons],
            matrix=[list(row) for row in obj.matrix_world],
            groups=[g.name for g in groups],
            skin=[[(g.group, g.weight) for g in v.groups if g.group < len(groups)] for v in mesh.vertices],
            rig=[
                (
                    b.name,
                    b.parent.name if b.parent else None,
                    list(b.head_local),
                    list(b.tail_local),
                    [list(v) for v in b.matrix_local],
                )
                for b in tracked
            ],
            keys=[(b.name, b.relative_key.name, b.vertex_group) for b in keep],
        )
    )


def area_mask(obj, points, edges, req):
    cfg, n = req["settings"], len(points)
    fixed = index_mask(n, cfg.get("fixed", []), "고정점")
    mask = np.ones(n, bool)
    restricted = False
    if "vertices" in cfg:
        mask &= index_mask(n, cfg["vertices"], "조형")
        restricted = True
    if "group" in cfg:
        group = obj.vertex_groups.get(cfg["group"])
        need(group is not None, "영역 정점 그룹 누락 " + cfg["group"])
        mask &= np.array(
            [any(g.group == group.index and g.weight > 0 for g in v.groups) for v in obj.data.vertices]
        )
        restricted = True
    if "bounds_m" in cfg:
        low, high = cfg["bounds_m"]
        mask &= ((points >= low) & (points <= high)).all(1)
        restricted = True
    if n == 13380 and all(len(p.vertices) == 4 for p in obj.data.polygons):
        faces = np.array([p.vertices[:] for p in obj.data.polygons])
        if topology(faces) == shape.catalog()["topology"]:
            if req["profile"] == "face":
                # 실제 hm08의 원본 인덱스 기준이다. 축척·머리 강도와 무관하게 목 경계를 남긴다.
                with np.load(safe(ROOT, shape.ARCHIVE, file=True), allow_pickle=False) as data:
                    head = np.any(data["anime"] != 0, axis=1)
                a, b = edges.T
                for _ in range(4):
                    outside = ~head
                    head[a[outside[b]]] = False
                    head[b[outside[a]]] = False
                mask &= head
                restricted = True
            else:
                need(restricted, "연결된 소체에서는 조형할 영역을 지정하세요.")
    if req["profile"] == "face" and not restricted:
        need(len(cfg.get("fixed", [])) >= 3, "전용 두상 메시의 목 고정점 또는 얼굴 영역을 지정하세요.")
    need(mask.any(), "조형 영역에 해당하는 정점이 없습니다.")
    return mask, fixed


class Surface:
    def __init__(self, ctx, req, appearance):
        self.obj = ob = ctx.objects[req["object"]]
        self.req = req
        mesh = ob.data
        self.rig = ctx.rig
        self.base = positions(mesh.vertices)
        self.matrix = np.array(ob.matrix_world)
        need(abs(np.linalg.det(self.matrix[:3, :3])) > 1e-14, "부품 축척이 소실됐습니다.")
        self.blocks = list(mesh.shape_keys.key_blocks) if mesh.shape_keys else []
        self.saved = [positions(b.data) for b in self.blocks]
        if self.blocks:
            need(
                mesh.shape_keys.use_relative
                and np.array_equal(self.base, self.saved[0])
                and all(abs(b.value) < 1e-7 for b in self.blocks[1:]),
                "상대 표정 키의 중립 초안을 사용하세요.",
            )
        self.edges = np.array([e.vertices[:] for e in mesh.edges], np.int32).reshape(-1, 2)
        self.tri = np.array([t.vertices[:] for t in mesh.loop_triangles], np.int32)
        self.faces = np.array([v.vertex_index for v in mesh.loops], np.int32)
        self.count = np.array([len(f.vertices) for f in mesh.polygons], np.int32)
        xyz = self.world(self.base)
        mask, fixed = area_mask(ob, xyz, self.edges, req)
        guide = appearance["cheek"]
        if not guide or guide["part"] != ob.name or set(req["settings"]) & {"up", "front"}:
            guide = None
        self.area = Region(xyz, self.edges, mask, fixed, req["settings"], guide)
        self.contract = dict(
            bones=[b.name for b in ctx.rig.data.bones] if ctx.rig else [],
            initial_groups=len(ob.vertex_groups),
            initial_keys=len(self.blocks),
        )
        self.structure = structure(ob, ctx.rig)
        self.proxy = digest(
            [self.structure, signature(self.area.gain), signature(self.base), *map(signature, self.saved)]
        )
        self.touched = (self.area.gain[self.tri] > 0).any(1)

    def world(self, xyz):
        return xyz @ self.matrix[:3, :3].T + self.matrix[:3, 3]

    def changed(self, raw, steps):
        if not steps:
            return raw.copy()
        xyz = self.world(raw)
        delta = self.area.move(xyz, steps) - xyz
        return (raw + delta @ np.linalg.inv(self.matrix[:3, :3]).T).astype("f4")

    def deformed(self, steps):
        return [self.changed(p, steps) for p in [self.base, *self.saved]]

    def install(self, arrays):
        self.obj.data.vertices.foreach_set("co", arrays[0].ravel())
        for block, arr in zip(self.blocks, arrays[1:], strict=True):
            block.data.foreach_set("co", arr.ravel())
        self.obj.data.update()
        self.obj.update_tag()
        bpy.context.view_layer.update()

    def crossings(self, points):
        return {(a, b) for a, b in contacts(points, self.tri) if self.touched[a] or self.touched[b]}

    def metrics(self, arrays):
        xyz = self.world(arrays[0])
        values = measure(self.area, xyz, self.tri, self.faces, self.count)
        values.update(
            proxy=self.proxy, geometry=signature(arrays[0]), shapes=digest(list(map(signature, arrays)))
        )
        return values


def adopt(ctx, selections, appearance):
    # 같은 부품의 서로 다른 부위를 같은 원좌표에서 계산한다. 인접한 변화는 한 대상으로 재설계한다.
    groups = defaultdict(list)
    for key, row in selections.items():
        req = row["request"]
        if req["stage"] == ctx.stage["id"]:
            groups[req["object"]].append((key, row))
    applied = []
    dependents = set()
    for name, chosen in groups.items():
        need(name in ctx.objects, "공통 초안에 없는 부품 " + name)
        merged, occupied = None, None
        for key, row in chosen:
            req, sample = row["request"], row["sample"]
            surface = Surface(ctx, req, appearance)
            need(
                surface.proxy == sample["proxy"],
                key + " 공통 초안·가중치·표정 또는 본 변경. generate --restart가 필요합니다.",
            )
            arrays = surface.deformed(req["recipes"][row["choice"]])
            need(digest(list(map(signature, arrays))) == sample["shapes"], "선발한 변위 재현 실패 " + key)
            if req.get("edition") == 2:
                from ..form.attachments import Bindings
                moved = {r["part"] for r in req["settings"].get("attachments", [])}
                need(not moved & (dependents | set(groups)), "같은 부속을 여러 조형 대상에서 움직일 수 없습니다.")
                dependents.update(moved)
                attached = Bindings(ctx, surface).apply(arrays)
                need(attached == sample["attachments"], key + " 부속 지지면·표정 재현 실패")
            region = surface.area.gain > 0
            if merged is None:
                merged, occupied = arrays, region.copy()
            else:
                need(not (occupied & region).any(), "한 메시의 조형 영역이 겹칩니다. 영역을 분리하세요.")
                for dst, src in zip(merged, arrays, strict=True):
                    dst[region] = src[region]
                occupied |= region
            applied.append((key, surface, region, arrays[0]))
        surface.install(merged)
    return applied


def verify_finish(ctx, applied):
    for key, surface, region, selected in applied:
        obj = surface.obj
        need(
            ctx.objects[obj.name] == obj and structure(obj, ctx.rig, **surface.contract) == surface.structure,
            key + " 세부 조형에서 부품·위상·본·가중치·표정 구성이 바뀌었습니다.",
        )
        protected = np.zeros(len(region), bool)
        edges = surface.edges
        rim = edges[region[edges].sum(1) == 1]
        protected[rim.ravel()] = True
        protected &= ~region
        protected |= index_mask(len(region), surface.req["settings"].get("fixed", []), "고정점")
        current = positions(obj.data.vertices)
        for now, before in zip(
            [current, *(positions(b.data) for b in surface.blocks)], [surface.base, *surface.saved], strict=True
        ):
            need(
                np.array_equal(now[protected], before[protected]),
                key + " 세부 조형에서 접합 경계가 이동했습니다.",
            )
        if not np.array_equal(selected[region], surface.base[region]):
            need(
                not np.array_equal(current[region], surface.base[region]),
                key + " 선발한 조형이 원래 초안으로 덮였습니다.",
            )
