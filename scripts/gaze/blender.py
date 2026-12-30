"""Blender 조형 중 쓰는 본과 표면 보조. 기존 소체의 본과 면을 삭제하지 않는다."""

import math
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

from ..base import need
from .contract import drive, SIDES
from tools.geometry import eyes


def propose(body, centers, rim_xz, iris_xz, *, mid_x=0., margin=0.):
    """작업자가 지정한 두상 안쪽 점에서 피부와 정면 눈구멍 조건을 비교한다."""
    mesh = body.data
    points = [body.matrix_world @ v.co for v in mesh.vertices]
    tree = BVHTree.FromPolygons(points, [p.vertices[:] for p in mesh.polygons])
    options, bounds = [], []
    for point in centers:
        pos, n, face, dist = tree.find_nearest(point)
        if face is not None and (Vector(point)-pos).dot(n) < 0:
            options.append(point)
            bounds.append(dist)
    if not options:
        return []
    return eyes.fit(options, bounds, rim_xz, iris_xz, mid_x=mid_x, margin=margin)


def attach(ctx, side, radius_m, half_size_m, paint, **options):
    """기존 시선 본의 중심에 구를 한 부품으로 만든다. paint(uv, points)는 선형 RGB다."""
    g = ctx.plan["gaze"]
    eye = g["eyes"][side]
    rig = ctx.rig
    center = rig.matrix_world @ rig.data.bones[eye["bone"]].head_local
    need(not options.get("drop_m") or eye["shape"] == "profile", "앞 돔 변형에는 profile을 등록하세요.")
    data = eyes.globe(center, radius_m, eye["iris_xz_m"], half_size_m, **options)
    points = data["points"]
    colors = np.asarray(paint(data["iris_uv"], points.copy()), dtype=float)
    need(colors.shape == points.shape and (colors >= 0).all() and (colors <= 1).all(),
         "안구의 정점별 선형 RGB를 확인하세요.")
    obj = ctx.mesh(eye["part"], points, data["triangles"], "#ffffff")
    mesh = obj.data
    mat = mesh.materials[0]
    attr = mesh.color_attributes.new("EyeColor", "BYTE_COLOR", "POINT")
    attr.data.foreach_set("color", np.column_stack((colors, np.ones(len(colors)))).astype("f4").ravel())
    mesh.color_attributes.active_color = attr
    mesh.color_attributes.render_color_index = mesh.color_attributes.active_color_index
    tree = mat.node_tree
    tree.nodes.clear()
    node = tree.nodes.new("ShaderNodeVertexColor")
    node.layer_name = attr.name
    node.location = (-400, 120)
    shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
    shader.inputs["Roughness"].default_value = .5
    shader.inputs["Specular IOR Level"].default_value = .08
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    out.location = (350, 0)
    tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    tree.links.new(shader.outputs["BSDF"], out.inputs["Surface"])
    ctx.bind(eye["part"], eye["bone"])
    return obj, data["iris_center"]


def add_lids(ctx, part, positions):
    """부품 로컬 좌표의 절대 표본을 새 키로만 추가한다. 바탕의 기존 키는 그대로 둔다."""
    obj = ctx.objects[part]
    routes = ctx.plan["gaze"]["lids"][part]
    needed = {key for row in routes.values() for key in row["blink"]}
    needed.update(v for row in routes.values() for k, v in row.items() if k != "blink")
    existing = obj.data.shape_keys
    need(set(positions) == needed and (not existing or not needed.intersection(existing.key_blocks.keys())),
         part+"의 감기·추종 키가 누락되거나 기존 이름과 겹칩니다.")
    values = {key: np.asarray(data, dtype=np.float32) for key,data in positions.items()}
    need(all(v.shape == (len(obj.data.vertices),3) and np.isfinite(v).all() for v in values.values()),
         part+" 눈꺼풀 표본은 부품 로컬 미터 좌표가 필요합니다.")
    if not existing:
        obj.shape_key_add(name="Basis", from_mix=False)
    for key, data in values.items():
        block = obj.shape_key_add(name=key, from_mix=False)
        need(block.name == key, "눈꺼풀 키 이름이 잘리거나 중복됐습니다.")
        block.data.foreach_set("co", data.ravel())
        block.value = 0.


def apply(ctx, x=0., y=0., blink=0.):
    """pose(ctx, key) 또는 애니메이션 구성에서 호출한다. 평소 머리 축을 기준으로 한다."""
    g = ctx.plan["gaze"]
    x, y, keys = drive(g, x, y, blink)
    rotation = Quaternion((1,0,0), math.radians(-y)) @ Quaternion((0,0,1), math.radians(x))
    for eye in g["eyes"].values():
        bone = ctx.rig.pose.bones[eye["bone"]]
        rest = (ctx.rig.matrix_world @ bone.bone.matrix_local).to_quaternion()
        bone.matrix_basis = (rest.inverted() @ rotation @ rest).to_matrix().to_4x4()
    for part, values in keys.items():
        blocks = ctx.objects[part].data.shape_keys.key_blocks
        for name, value in values.items():
            blocks[name].value = value
    ctx.rig.update_tag()


def check(ctx):
    """두상 마감 직후 검사한다. 시선 본에 이름만 있고 실제 연결이 없는 안구를 걸러낸다."""
    g = ctx.plan["gaze"]
    rig = ctx.rig
    need(rig and g["head"] in rig.data.bones, "분리한 안구의 머리 본이 없습니다.")
    for side in SIDES:
        eye = g["eyes"][side]
        name = eye["bone"]
        bone = rig.data.bones.get(name)
        obj = ctx.objects.get(eye["part"])
        need(bone and bone.parent == rig.data.bones[g["head"]] and bone.use_deform and obj,
             side+" 시선 본은 머리 직계 자식이어야 합니다.")
        group = obj.vertex_groups.get(name)
        need(group and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers)
             and all(any(q.group == group.index and abs(q.weight-1.) < 1.e-5 for q in v.groups)
                     for v in obj.data.vertices), eye["part"]+"의 시선 본 가중치를 확인하세요.")
    for part, routes in g["lids"].items():
        keys = ctx.objects[part].data.shape_keys
        for row in routes.values():
            required = row["blink"] + [v for k,v in row.items() if k != "blink"]
            need(keys and all(k in keys.key_blocks and keys.key_blocks[k].value == 0 for k in required),
                 part+"의 눈꺼풀 키 또는 중립값이 없습니다.")
