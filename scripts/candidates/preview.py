"""실측 카메라와 공통 부위 카메라를 분리해 촬영한다. 제작자 세션에서는 실행하지 않는다."""

import bpy
import numpy as np
from mathutils import Matrix

from ..base import need, read, write
from ..blender.assembly import object_in
from ..plan import shown, parts
from .surface import Surface
from .cli import CLAY, FLAT


def _framing(surface, recipes):
    """실제로 보이는 접합 이웃까지 합쳐 공통 창을 한 번 정한다. 안별 자동 확대는 하지 않는다."""
    region = surface.area
    first = np.r_[0, np.cumsum(surface.count)[:-1]]
    used = np.logical_or.reduceat(region.mask[surface.faces], first)
    ids = np.unique(surface.faces[np.repeat(used, surface.count)])
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    radius = 0.0
    for steps in recipes.values():
        points = region.move(region.xyz, steps)[ids] @ region.frame
        low = np.minimum(low, points.min(0))
        high = np.maximum(high, points.max(0))
        radius = max(radius, np.linalg.norm(points[:, :2] - region.center[:2], axis=1).max())
    center = region.center.copy()
    center[2] = (low[2] + high[2]) / 2
    return dict(
        center_m=(center @ region.frame.T).tolist(), span_m=float(max(2 * radius, high[2] - low[2]) * 1.22)
    )


def _camera(w, cam, surface, yaw):
    region = surface.area
    w.orient(cam, yaw, 0, (0, 0, 0), surface.framing["span_m"])
    bpy.context.view_layer.update()
    adjust = Matrix(region.frame.tolist()).to_4x4()
    adjust.translation = surface.framing["center_m"]
    cam.matrix_world = adjust @ cam.matrix_world
    bpy.context.view_layer.update()


def _isolated(w, ctx, surface, points, cam, d):
    # 단색판은 작업자가 바꾼 셰이딩 법선을 지우고 실제 위치로 만든 별도의 임시 평가면을 본다.
    mesh = bpy.data.meshes.new("CandidateClay")
    original = surface.obj.data
    mask = surface.area.mask
    polys = [f for f in original.polygons if mask[list(f.vertices)].any()]
    mesh.from_pydata(points.tolist(), [], [f.vertices[:] for f in polys])
    mesh.polygons.foreach_set("use_smooth", [f.use_smooth for f in polys])
    mesh.update()
    obj = object_in("CandidateClay", mesh, group="Inspection")
    scene = bpy.context.scene
    scene.camera = cam
    scene.render.resolution_x = scene.render.resolution_y = 384
    scene.display.render_aa = "8"
    sh = scene.display.shading
    sh.light, sh.color_type = "STUDIO", "SINGLE"
    sh.single_color = (0.68, 0.72, 0.78)
    sh.show_specular_highlight = False
    sh.show_backface_culling = False
    sh.show_cavity = False
    for yaw in CLAY:
        _camera(w, cam, surface, yaw)
        file = d / f"clay_{yaw}.png"
        scene.render.filepath = str(file)
        result = bpy.ops.render.render(write_still=True)
        need("FINISHED" in result and file.is_file(), "조형 단색판 촬영 실패")
    # 전신에 연결된 작은 부위도 같은 평가면으로 무조명 대조한다.
    # 몸통·다른 손가락이 카메라 앞을 덮지 않게 하고 원화 대조에서는 원래 가림을 유지한다.
    for mat in original.materials:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", [f.material_index for f in polys])
    attr = original.color_attributes.active_color
    if attr is not None:
        indices = None
        if attr.domain == "CORNER":
            indices = np.array([i for face in polys for i in face.loop_indices], dtype=int)
        rgba = np.empty((len(attr.data), 4), dtype="f4")
        attr.data.foreach_get("color", rgba.ravel())
        layer = mesh.color_attributes.new(name=attr.name, type=attr.data_type, domain=attr.domain)
        layer.data.foreach_set("color", (rgba if indices is None else rgba[indices]).ravel())
        mesh.color_attributes.active_color = layer
    mesh.update()
    w.shown_only(ctx.objects, surface.req["settings"].get("context", []))
    for yaw in FLAT:
        _camera(w, cam, surface, yaw)
        w.image(cam, d / f"flat_{yaw}.png", 384, 384, quality="8")
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)


def _references(w, ctx, req, d):
    lock = read(w.BASE, "review_lock.json")
    records = {}
    for k in req["views"]:
        view = w.VIEWS[k]
        scope = ctx.parts if k in ctx.stage["views"] else parts(ctx.plan)
        members = shown(scope, view)
        visible = sorted(set(members) & set(ctx.objects))
        need(req["object"] in visible and view["pose"] == "rest", k + " 중립 상태에 부위가 보이지 않습니다.")
        w.shown_only(ctx.objects, visible)
        cam = w.frame(k)
        ref = lock["cameras"]["views"][k]
        need(w.record(cam) == ref, "후보 원화 카메라 변경")
        w.image(cam, d / ("ref_" + k + ".png"), *ref["resolution"], quality="8")
        need(w.record(cam) == ref, "후보 촬영 중 카메라 변경")
        records[k] = dict(visible=visible, complete=visible == members)
    return records


def _expression_keys(surface):
    keys = [k.name for k in surface.blocks[1:]]
    custom = surface.req["settings"].get("expressions")
    if custom is not None:
        need(all(set(v) <= set(keys) for v in custom.values()), "표정 검사에 없는 키를 지정했습니다.")
        return custom
    groups = {}
    for name, coords in zip(keys, surface.saved[1:], strict=True):
        active = surface.area.gain > 0
        if not np.any(abs(coords[active] - surface.base[active]) > 1e-8):
            continue
        short = name.lower().replace("_", "").replace(".", "")
        for key, prefix in (("blink", "blink"), ("smile", "smile"), ("open", "jawopen")):
            if short.startswith(prefix):
                groups.setdefault(key, []).append(name)
    return groups


def _points(w, surface):
    dg = bpy.context.evaluated_depsgraph_get()
    ob = surface.obj.evaluated_get(dg)
    mesh = ob.data
    need(
        len(mesh.vertices) == len(surface.base) and len(mesh.loops) == len(surface.faces),
        "후보 단계의 평가면 위상이 바뀌었습니다. 세분화와 복제는 finish에서 수행하세요.",
    )
    ids = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", ids)
    need(np.array_equal(ids, surface.faces), "초안 평가면 연결 변경")
    return w.mesh_xyz(surface.obj, dg)


def _morphs(w, ctx, surface, visible, rest, cam, d):
    poses = {"rest": surface.crossings(rest)}
    for label, keys in _expression_keys(surface).items():
        controls = [
            b
            for name in visible
            if ctx.objects[name].data.shape_keys
            for b in ctx.objects[name].data.shape_keys.key_blocks[1:]
            if b.name in keys
        ]
        saved = [c.value for c in controls]
        for v in (0.5, 1.0):
            for control in controls:
                control.value = v
            bpy.context.view_layer.update()
            q = _points(w, surface)
            tag = label + "_" + str(int(100 * v))
            poses[tag] = surface.crossings(q)
            _camera(w, cam, surface, 30)
            w.image(cam, d / ("pose_" + tag + ".png"), 352, 352, quality="8", studio=True)
        for control, value in zip(controls, saved, strict=True):
            control.value = value
        bpy.context.view_layer.update()
        need(np.allclose(rest, _points(w, surface), rtol=0, atol=1e-7), "표정의 중립 복귀 실패")
    return poses


def _overview(w, ctx, surface, cam):
    w.shown_only(ctx.objects, [surface.obj.name])
    lo = surface.area.xyz.min(0)
    hi = surface.area.xyz.max(0)
    center = (lo + hi) / 2
    for yaw in (0, 90):
        w.orient(cam, yaw, 0, center, np.max(hi - lo) * 1.1)
        w.image(cam, w.OUT / f"proxy_{yaw}.png", 432, 432, quality="8", studio=True)
    return dict(
        bounds_m=[lo.tolist(), hi.tolist()],
        focus_m=(surface.area.center @ surface.area.frame.T).tolist(),
        size_m=surface.area.span.tolist(),
        movable=int((surface.area.gain > 0).sum()),
        fixed=int((surface.area.gain == 0).sum()),
    )


def shoot(w, ctx, req, cfg):
    need(req["object"] in ctx.objects, "소유 단계의 build(ctx)에서 공통 초안을 먼저 생성하세요.")
    surface = Surface(ctx, req, cfg)
    surface.framing = _framing(surface, req["recipes"])
    cam = object_in("QA_Candidate", bpy.data.cameras.new("QA_Candidate"), True, "Cameras")
    overview = _overview(w, ctx, surface, cam)
    visible = [req["object"], *req["settings"].get("context", [])]
    need(set(visible) <= set(ctx.objects), "조형 전 함께 표시할 부품이 초안에 없습니다.")
    cards = {}
    archive = dict(
        matrix=surface.matrix,
        faces=surface.faces,
        counts=surface.count,
        mask=surface.area.mask,
        gain=surface.area.gain,
        edges=surface.edges,
    )
    if surface.blocks:
        archive.update(key_names=np.array([b.name for b in surface.blocks]), keys=np.stack(surface.saved))
    labels = {cid: k for k, cid in req["labels"].items()}
    for cid, steps in req["recipes"].items():
        arrays = surface.deformed(steps)
        item = surface.metrics(arrays)
        # 해시가 달라도 반올림 오차만큼만 움직인 중복 후보는 선발 대상에 넣지 않는다.
        tolerance = float(surface.area.span.max()) * np.finfo("f4").eps
        for prev in cards:
            difference = (arrays[0] - archive[prev]) @ surface.matrix[:3, :3].T
            need(
                np.max(np.abs(difference)) > tolerance,
                f"{prev}와 {cid}의 형상이 같습니다. 영역과 변형 축을 조정하세요.",
            )
        archive[cid] = arrays[0]
        surface.install(arrays)
        d = w.OUT / labels[cid]
        d.mkdir()
        item["references"] = _references(w, ctx, req, d)
        w.shown_only(ctx.objects, [])
        rest = _points(w, surface)
        _isolated(w, ctx, surface, rest, cam, d)
        w.shown_only(ctx.objects, visible)
        poses = _morphs(w, ctx, surface, visible, rest, cam, d)
        if not cards:
            baseline = poses
        item["crossings"] = {k: dict(total=len(v), added=len(v - baseline[k])) for k, v in poses.items()}
        item["valid"] &= not any(v["added"] for v in item["crossings"].values())
        cards[cid] = item
    with (w.OUT / "surfaces.npz").open("xb") as output:
        np.savez_compressed(output, **archive)
    write(w.OUT / "samples.json", dict(overview=overview, framing=surface.framing, cards=cards))
