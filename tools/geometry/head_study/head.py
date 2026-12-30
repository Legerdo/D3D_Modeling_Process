"""독립 시편의 표면·표정 구성. 두상 밖 부품과 원화·카메라 처리는 제외했다."""

import math

import bpy
import numpy as np

from scripts.gaze import blender as gaze
from tools.geometry import brows, expressions

from .expression_art import base_neck, brow, eyelash, glint, iris, vocal
from .lattice import Sculpt, joint, walk
from .meridian import bell, coords, fade


def setup_tint(ob, c, gloss=0.035):
    mesh = ob.data
    mat = mesh.materials[0]
    mat.use_backface_culling = True
    mat.diffuse_color = (*np.mean(c, axis=0), 1.0)
    layer = mesh.color_attributes.new("Pigment", "BYTE_COLOR", "POINT")
    data = np.ascontiguousarray(np.column_stack([c, np.ones(len(c))]), dtype="f4")
    layer.data.foreach_set("color_srgb", data.ravel())
    mesh.color_attributes.active_color = layer
    mesh.color_attributes.render_color_index = mesh.color_attributes.find("Pigment")
    tree = mat.node_tree
    tree.nodes.clear()
    v = tree.nodes.new("ShaderNodeVertexColor")
    v.layer_name = "Pigment"
    v.location = (-320, 20)
    f = tree.nodes.new("ShaderNodeBsdfPrincipled")
    f.inputs["Roughness"].default_value = 0.80
    f.inputs["Specular IOR Level"].default_value = gloss
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    out.location = (360, 20)
    tree.links.new(v.outputs["Color"], f.inputs["Base Color"])
    tree.links.new(f.outputs["BSDF"], out.inputs["Surface"])


def paint_light(mesh):
    # 코·볼·눈 주변의 그림자 면이 홍채와 입선을 압도하지 않도록 두개골의 완만한 조명면을 쓴다.
    xyz = np.empty(len(mesh.vertices) * 3, dtype="f4")
    mesh.vertices.foreach_get("co", xyz)
    x, y, z = xyz.reshape(-1, 3).T * 1000
    old = np.empty(len(mesh.vertices) * 3, dtype="f4")
    mesh.vertices.foreach_get("normal", old)
    normal = old.reshape(-1, 3)
    face = np.stack([0.0078 * x, -1.0 + x * 0.0, (z - 15.0) * 0.0063], axis=1)
    face /= np.maximum(1.0e-9, np.linalg.norm(face, axis=1, keepdims=True))
    weight = 0.872 * fade(-y, 43.0, 82.0) * fade(z, -106.0, -68.0) * fade(z, 121.0, 64.0)
    target = normal * (1.0 - weight[:, None]) + face * weight[:, None]
    target /= np.maximum(1.0e-9, np.linalg.norm(target, axis=1, keepdims=True))
    mesh.normals_split_custom_set_from_vertices(target.tolist())
    mesh.update()


def emit(ctx, label, surface, *, bone="head", anim=True, normal=None):
    xyz, faces, c, keys = surface
    assert xyz.shape == c.shape and np.isfinite(xyz).all() and np.isfinite(c).all(), label
    ob = ctx.mesh(label, coords(xyz), faces, "#ffffff")
    setup_tint(ob, np.clip(c, 0.0, 1.0), 0.065 if label.startswith("Lagoon") else 0.024)
    if anim and keys:
        ob.shape_key_add(name="Basis", from_mix=False)
        for k, q in keys.items():
            block = ob.shape_key_add(name=k, from_mix=False)
            block.data.foreach_set("co", np.ascontiguousarray(coords(q), dtype="f4").ravel())
            block.value = 0.0
    if normal is not None:
        ob.data.normals_split_custom_set_from_vertices((normal * [1, -1, 1]).tolist())
    if label == "Porcelain":
        paint_light(ob.data)
    ctx.bind(label, bone)
    ob.parent = None
    return ob


def ears(ctx, data):
    """연구 원형에서 보존한 귓바퀴의 위치, 면, 선형색과 법선을 읽는다."""
    with np.load(data / "ears.npz", allow_pickle=False) as stored:
        for part in ("Helix_L", "Helix_R"):
            pts = stored[part + "_p"].copy()
            pts[:, 0] *= 0.992
            color = stored[part + "_c"]
            srgb = np.where(color < 0.0031308, 12.92 * color, 1.055 * color ** (1 / 2.4) - 0.055)
            emit(ctx, part, (pts, stored[part + "_f"], srgb, {}), normal=stored[part + "_n"])


def sculpt(ctx, kind, data):
    sc = Sculpt(kind)
    e = sc.s
    ctx.skeleton(
        [("head", (0, 0, -0.11), (0, 0, 0.08), None)]
        + [
            (
                "Gaze_" + side,
                (s * e["cx"] * 0.001, -e["cd"] * 0.001, 0.0),
                (s * e["cx"] * 0.001, -e["cd"] * 0.001 - 0.017, 0.0),
                "head",
            )
            for s, side in ((1, "L"), (-1, "R"))
        ]
    )
    ctx.rig.show_in_front = False
    model = sc.anatomy()
    ob = emit(ctx, "Porcelain", model)
    pts = model[0]
    for tag, mask in [
        ("Vertex", np.argmax(pts[:, 2])),
        ("Chin", np.argmin(pts[:, 2])),
        ("NasalTip", np.argmax(pts[:, 1] * ((pts[:, 2] < -20) & (pts[:, 2] > -39)))),
    ]:
        ctx.pin(tag, "Porcelain", int(mask))
    emit(ctx, "Outline", sc.outline())
    emit(ctx, "NoseMark", glint(sc))
    lips, voc = vocal(sc)
    emit(ctx, "Lips", lips)
    emit(ctx, "Vocal", voc)
    ctx.pin("CenterLip", "Lips", 37)
    for s, side in ((1, "L"), (-1, "R")):
        ball = iris(sc, s)
        emit(ctx, "Lagoon_" + side, ball, bone="Gaze_" + side)
        ctx.pin("Iris" + side, "Lagoon_" + side, len(ball[0]) - 2)
        lash, line = eyelash(sc, s)
        emit(ctx, "Lash_" + side, lash)
        emit(ctx, "Line_" + side, line)
        arc = emit(ctx, "Brow_" + side, brow(sc, s))
        brows.attach(
            arc,
            ob,
            side,
            along=np.tile(np.linspace(0, 1, 52), 6),
            steps=2,
            up=(0.181, 0.153),
            down=(0.178, 0.143),
            arch=0.023,
            falling=0.86,
        )
    ears(ctx, data)
    gaze.check(ctx)
    return sc


def lip_return(ctx):
    """이 두상의 15단 구강에서 개구할 때 윗입술 뒤를 먼저 말고 외곽선을 물린다."""
    ink = ctx.objects["Outline"].data.shape_keys.key_blocks
    p = np.empty((len(ink[0].data), 3), dtype="f4")
    ink[0].data.foreach_get("co", p.ravel())
    x, d, z = p.T * np.array([[1000.0], [-1000.0], [1000.0]])
    room = bell(x, 0.0, 25.0) * bell(z, -68.8, 9.5) * fade(d, 54.0, 97.0)
    ink["JawOpen"].data.foreach_get("co", p.ravel())
    p[:, 1] += 0.0058 * room
    ink["JawOpen"].data.foreach_set("co", p.ravel())
    throat = ctx.objects["Vocal"].data.shape_keys.key_blocks
    rim = throat["JawOpen"]
    v = np.empty((len(rim.data), 3), dtype="f4")
    rim.data.foreach_get("co", v.ravel())
    assert len(v) == 75 + 73 * 14
    rest = np.empty_like(v)
    throat[0].data.foreach_get("co", rest.ravel())
    inner = v[75:].reshape(14, 73, 3)
    top = v[1:74]
    low = inner[-1]
    clear = rest[1:74, 2] - rest[-73:, 2]
    dz = top[:, 2] - low[:, 2] - clear
    L = np.arange(1, 15)[:, None] / 14.0
    u = np.linspace(-1.0, 1.0, 73)[None, :]
    # 입구의 윗단을 먼저 뒤로 넣고 나서 낮춘다. 가로 닫힘선과 양 끝점은 그대로 둔다.
    inner[..., 2] += L * (1.0 - fade(L, 0.0, 0.40)) * 0.975 * dz
    inner[..., 1] += 0.00112 * bell(L, 0.106, 0.092) * (1.0 - u**2)
    rim.data.foreach_set("co", v.ravel())
    # 입을 옆에서 봤을 때 드러나는 윗입술의 안쪽 두 단을 자연스럽게 어둡게 한다.
    band = ctx.objects["Vocal"].data.color_attributes["Pigment"].data
    for row in range(3):
        base = [0, 75, 148][row]
        count = [75, 73, 73][row]
        for i, u in enumerate(np.linspace(-1.0, 1.0, count)):
            tone = np.array([(0.86, 0.56, 0.503), (0.636, 0.316, 0.297), (0.428, 0.17, 0.215)][row])
            before = np.array(band[base + i].color_srgb)[:3]
            weight = fade(abs(u), 1.0, 0.55)
            band[base + i].color_srgb = (*((1 - weight) * before + weight * tone), 1.0)


def upper_lip(ctx, sc, full_smile=True):
    """개구 때 윗입술 중간만 부드럽게 받치고 안쪽과 입 둘레에도 같은 변위를 준다."""
    u = 2 * walk(74) - 1.0
    keys = {n: ctx.objects[n].data.shape_keys.key_blocks for n in ["Lips", "Vocal", "Porcelain"]}

    def adjust(name, key, move):
        block = keys[name][key]
        v = np.empty((len(block.data), 3), "f4")
        block.data.foreach_get("co", v.ravel())
        if name == "Porcelain":
            v[sc.slices[0], 2] += 0.001 * move
        else:
            v[:, 2] += 0.001 * move
        block.data.foreach_set("co", v.ravel())

    def surface(key, upper, lower):
        both = joint(upper, lower)
        adjust("Porcelain", key, ((1.0 - fade(np.arange(16)[:, None], 0.25, 13.0)) * both).ravel())
        adjust("Lips", key, np.concatenate([np.tile(upper, 3), np.tile(lower, 3)]))
        t = np.linspace(0.0, 1.0, 15)[:, None]
        if key == "JawOpen":
            t -= t * (1.0 - fade(t, 0.0, 0.40)) * 0.975
        lining = upper * (1.0 - t) + lower * t
        adjust("Vocal", key, np.r_[upper, lining[1:, 1:-1].ravel()])

    surface("JawOpen", 0.39 * (1.0 - u * u) ** 4, np.zeros_like(u))
    if full_smile:
        # 닫힌 입의 양쪽 접촉점도 같이 바꿔 미소만으로 벌어지지 않게 한다.
        delta = -2.15 * u**2 + 1.27 * u**4
        surface("Smile", delta, delta)
        delta = -0.69 * u**2 + 0.41 * u**4
        surface("Pull", delta, delta)
    # 흰 조명점처럼 끊겨 보이던 중앙의 입선을 양쪽과 같은 채색 흐름에 가깝게 둔다.
    layer = ctx.objects["Lips"].data.color_attributes["Pigment"].data
    for i in range(6):
        mid = i * 75 + 37
        material = np.array(layer[mid + 5].color_srgb)[:3]
        for j in range(-5, 6):
            current = np.array(layer[mid + j].color_srgb)[:3]
            a = 0.86 * (1.0 - fade(abs(j), 2.0, 5.0))
            layer[mid + j].color_srgb = (*((1.0 - a) * current + a * material), 1.0)


def face_act(ctx, cues):
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.render.fps_base = 1
    scene.frame_start, scene.frame_end = 0, cues["frames"][-1][0]
    scene.frame_set(0)
    rig = ctx.rig
    for name in ("Gaze_L", "Gaze_R"):
        rig.pose.bones[name].rotation_mode = "QUATERNION"
    samples = cues["frames"]
    for number, label, _ in samples:
        scene.timeline_markers.new(label, frame=number)
    for num in range(scene.frame_end + 1):
        i = next(i for i, v in enumerate(samples[1:]) if num <= v[0])
        a, b = samples[i : i + 2]
        f = (num - a[0]) / (b[0] - a[0])
        t = 0.5 - 0.5 * math.cos(math.pi * f)
        values = [v * (1 - t) + w * t for v, w in zip(a[2], b[2], strict=True)]
        x, y, effects = expressions.command(ctx.plan["gaze"], cues["pack"], values)
        gaze.apply(ctx, x, y)
        for name in ("Gaze_L", "Gaze_R"):
            rig.pose.bones[name].keyframe_insert("rotation_quaternion", frame=num, group=name)
        for key, weights in effects.items():
            ob = ctx.objects[key]
            for shape, w in weights.items():
                block = ob.data.shape_keys.key_blocks[shape]
                block.value = w
                block.keyframe_insert("value", frame=num)
    for action in bpy.data.actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for p in curve.keyframe_points:
                            p.interpolation = "LINEAR"
    scene.frame_set(0)
    bpy.context.view_layer.update()


def reconstruct(data, recipe):
    """재현 당시 순서대로 입술을 먼저 잡고 보존한 아래 볼 변형을 확인한다."""
    from copy import deepcopy

    from scripts.blender.assembly import Assembly
    from scripts.candidates import surface

    ctx = Assembly(recipe["plan"], "assembly")
    ctx.stage = ctx.plan["stages"][0]
    sc = sculpt(ctx, recipe["kind"], data)
    lip_return(ctx)
    upper_lip(ctx, sc)
    cheek = deepcopy(recipe["cheek"])
    area = cheek["request"]["settings"]
    for key in ("focus", "fixed"):
        area[key] = [i for a, b in area.pop(key + "_ranges") for i in range(a, b + 1)]
    applied = surface.adopt(ctx, {"head": cheek}, {"cheek": None})
    surface.verify_finish(ctx, applied)
    ctx.stage = ctx.plan["stages"][1]
    emit(ctx, "Neck", base_neck())
    ctx.stage = ctx.plan["stages"][-1]
    face_act(ctx, recipe["performance"])
    return ctx
