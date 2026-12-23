"""hm08에서 형상 변위와 관절점 변위를 구분한다. Blender 이외에서도 자료 검증이 가능하다."""

from pathlib import Path
import numpy as np

from ..base import ROOT, safe, read, need, sha, digest, finite, vector, job

DIR = "bases/shape_profiles/"
ARCHIVE = DIR + "targets.npz"
INDEX = DIR + "catalog.json"
PRESETS = {
    "neutral": (None, 0.0),
    "anime": ("anime", 0.40),
    "semi_real": ("toon", 0.16),
    "realistic": (None, 0.0),
}


def catalog():
    data = read(ROOT, INDEX)
    need(data["version"] == 1 and sha(safe(ROOT, ARCHIVE, file=True)) == data["sha256"], "체형 자료 불일치")
    need(
        len(data["targets"]) == 42 and all(v["license"] == "CC0-1.0" for v in data["targets"].values()),
        "체형 자료의 출처나 개수가 다릅니다.",
    )
    return data


def defaults():
    return dict(head="auto", strength=None, measures={}, contours=[], normal_zones=[])


def active(cfg):
    return cfg["style"] != "neutral" or cfg["fit"] != defaults()


def validate(cfg):
    fit = cfg["fit"]
    need(
        isinstance(fit, dict)
        and set(fit) == set(defaults())
        and fit["head"] in ("auto", "anime", "toon", "stock"),
        "머리 변형 지정 오류",
    )
    amount = fit["strength"]
    need(amount is None or finite(amount) and 0 <= amount <= 1, "머리 강도는 0~1입니다.")
    if fit["head"] == "stock" or (fit["head"] == "auto" and not PRESETS[cfg["style"]][0]):
        need(amount in (None, 0), "원 소체를 그대로 쓸 때에는 머리 변형 강도를 생략하세요.")
    need(isinstance(fit["measures"], dict), "체형 변형은 항목과 강도입니다.")
    choices = read(ROOT, INDEX)["targets"] if fit["measures"] else {}
    for name, value in fit["measures"].items():
        need(
            name + "-incr" in choices and name + "-decr" in choices and finite(value) and -1 <= value <= 1,
            "체형 변형 ID 또는 강도 오류 " + name,
        )
    for key in ("contours", "normal_zones"):
        zones = fit[key]
        need(isinstance(zones, list), "국소 영역의 배열이 필요합니다.")
        for z in zones:
            required = {"center_m", "radius_m"} | (
                {"offset_mm"} if key == "contours" else {"mix", "iterations"}
            )
            need(isinstance(z, dict) and set(z) == required, "국소 영역의 항목을 확인하세요.")
            vector(z["center_m"], 3, "국소 중심")
            need(min(vector(z["radius_m"], 3, "국소 반경")) > 0, "국소 반경은 양수입니다.")
            if key == "contours":
                vector(z["offset_mm"], 3, "이동량")
            else:
                need(
                    finite(z["mix"])
                    and 0 < z["mix"] <= 1
                    and type(z["iterations"]) is int
                    and 1 <= z["iterations"] <= 30,
                    "법선 혼합률과 평활 횟수 오류",
                )


def weights(cfg):
    fit = cfg["fit"]
    variant, amount = PRESETS[cfg["style"]]
    if fit["head"] != "auto":
        variant = None if fit["head"] == "stock" else fit["head"]
        if variant and not amount:
            amount = 0.25
    if fit["strength"] is not None:
        amount = fit["strength"]
    selected = {variant: amount} if variant and amount else {}
    for key, v in fit["measures"].items():
        if v:
            selected[key + ("-decr" if v < 0 else "-incr")] = abs(v)
    return selected


def offsets(cfg, *, group=None):
    validate(cfg)
    info = catalog()
    body = np.zeros((13380, 3))
    rig = np.zeros((len(info["rig"]), 2, 3))
    with np.load(safe(ROOT, ARCHIVE, file=True), allow_pickle=False) as archive:
        for key, v in weights(cfg).items():
            if group is not None and (key in {"anime", "toon"}) != (group == "head"):
                continue
            body += v * archive[key]
            rig += v * archive[key + "_rig"]
    need(np.isfinite(body).all() and np.isfinite(rig).all(), "비정상 소체 좌표")
    return body, dict(zip(info["rig"], rig, strict=True))


def influence(pos, z):
    q = (pos - np.array(z["center_m"])) / np.array(z["radius_m"])
    # 0 경계에서 기울기까지 0인 국소 이동이다. 중심과 모든 변위는 Blender 축이다.
    return np.maximum(0.0, 1.0 - np.sum(q * q, axis=1)) ** 3


def local_shape(points, zones):
    p = np.asarray(points, float)
    out = p.copy()
    for z in zones:
        out += influence(p, z)[:, None] * np.array(z["offset_mm"]) * 0.001
    return out


def gradients(p, delta, faces):
    """원래 한 고리의 변화율을 정규화 최소제곱으로 구한다. 평평한 방향은 원 식별 변환을 유지한다."""
    i = faces.ravel()
    j = np.roll(faces, 1, axis=1).ravel()
    v = p[j] - p[i]
    d = delta[j] - delta[i]

    def cov(a, b):
        result = np.zeros((len(p), 3, 3))
        np.add.at(result, i, a[:, :, None] * b[:, None, :])
        return result

    c = cov(v, v)
    lam = np.trace(c, axis1=1, axis2=2) * 0.025 + 1.0e-12
    return np.eye(3) + cov(d, v) @ np.linalg.inv(c + np.eye(3) * lam[:, None, None])


def neck_falloff(points, delta, faces):
    """고정한 hm08 두 자료의 경계에서 네 고리까지 쇄골·등의 주가중 점이 섞여 있다."""
    active = np.any(delta != 0, axis=1)
    need(int(active.sum()) == 4410, "머리 전용 변위의 적용 범위가 바뀌었습니다.")
    a = faces.ravel()
    b = np.roll(faces, 1, axis=1).ravel()
    depth = np.zeros(len(delta), dtype=int)
    for _ in range(15):
        depth[active] += 1
        # 두 방향의 모서리를 모두 확인한다. 리그가 없는 작업도 같은 위상 규칙을 사용한다.
        outside = ~active
        active[a[outside[b]]] = False
        active[b[outside[a]]] = False
    t = np.clip((depth - 4) / 8.0, 0.0, 1.0)
    gain = (t * t * (3.0 - 2.0 * t))[:, None]
    # 위치 자체를 평활화하면 목이 가늘어진다. 두 경계를 고정한 채 변위만 고르게 배분한다.
    band = (depth > 4) & (depth <= 14)
    a, b = a[band[a]], b[band[a]]
    weight = 1.0 / np.maximum(np.linalg.norm(points[a] - points[b], axis=1), 1.0e-6)
    local = np.cumsum(band) - 1
    ix = local[a]
    total = np.bincount(ix, weights=weight)[:, None]

    def transfer(values):
        out = values * gain
        for _ in range(24):
            neighbor = np.zeros((len(total), 3))
            np.add.at(neighbor, ix, out[b] * weight[:, None])
            out[band] = 0.5 * (out[band] + neighbor / total)
        return out

    return band, transfer


def face_field(points, delta, sigma=0.003):
    """서로 가까운 입술·눈꺼풀의 양쪽에 같은 공간장을 쓴다. 입력은 축척 전 기준 소체(m)."""
    import math
    from mathutils.kdtree import KDTree

    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    ids = np.flatnonzero(np.linalg.norm(delta, axis=1) > 0)
    low = points[ids].min(axis=0) - sigma * 3.5
    high = points[ids].max(axis=0) + sigma * 3.5

    def sample(pos, rest=None):
        field = np.zeros_like(pos) if rest is None else rest.copy()
        active = np.all((pos >= low) & (pos <= high), axis=1)
        if rest is not None:
            active &= np.any(points != pos, axis=1)
        for j in np.flatnonzero(active):
            near = tree.find_range(pos[j], sigma * 3.5)
            if not near:
                field[j] = delta[tree.find(pos[j])[1]]
                continue
            ix = [i for _, i, d in near]
            w = np.asarray([math.exp(-0.5 * (d / sigma) ** 2) for _, i, d in near])
            field[j] = (w @ delta[ix]) / w.sum()
        return field

    return sample


def protect_expression(target, movement, faces, key):
    """키의 충돌 국소에만 감쇠를 전파한다. 양 대각선 삼각화와 중간값을 함께 확인한다."""
    from ..bases.tune import contacts

    moved = np.any(abs(movement) > 1.0e-8, axis=1)
    if not moved.any():
        return movement, 1.0
    area = np.vstack((target[moved], (target + movement)[moved]))
    patch = faces[
        (
            (target[faces].max(axis=1) >= area.min(axis=0) - 0.002)
            & (target[faces].min(axis=1) <= area.max(axis=0) + 0.002)
        ).all(axis=1)
    ]
    variants = [
        patch,
        np.vstack((patch[:, [0, 1, 2]], patch[:, [0, 2, 3]])),
        np.vstack((patch[:, [0, 1, 3]], patch[:, [1, 2, 3]])),
    ]
    a = faces.ravel()
    b = np.roll(faces, -1, axis=1).ravel()
    degree = np.maximum(np.bincount(a, minlength=len(target)), 1)
    ratio = np.ones(len(target))
    for _ in range(24):
        trial = movement * ratio[:, None]
        touched = set()
        for value in (0.25, 0.5, 0.75, 1.0):
            pos = (target + value * trial).astype(np.float32)
            for tri in variants:
                hits = contacts(pos, tri)
                if hits:
                    touched.update(tri[np.asarray(hits)].ravel())
        if not touched:
            return trial, float(ratio.min())
        ratio[list(touched)] *= 0.96
        nearby = np.bincount(a, weights=ratio[b], minlength=len(target)) / degree
        ratio = np.minimum(ratio, 0.5 * (ratio + nearby))
    need(False, "기준 소체에서 표정 교차를 해결하지 못했습니다. 국소 재적합 필요 " + key)


def blend_normals(obj, zones):
    """원본 면 코너를 보존하며 평활 보조면의 방향을 지정 영역에만 섞는다."""
    if not zones:
        return
    mesh = obj.data
    p = np.array([v.co[:] for v in mesh.vertices])
    f = np.array([v.vertices[:] for v in mesh.polygons])
    loop = np.array([t.vertex_index for t in mesh.loops])
    src = np.array([v.vector[:] for v in mesh.corner_normals])
    i = f.ravel()
    j = np.roll(f, 1, axis=1).ravel()
    deg = np.bincount(i, minlength=len(p))[:, None]
    for spec in zones:
        w = influence(p, spec) * spec["mix"]
        need((w > 0).any(), "법선 영역과 겹치는 꼭짓점이 없습니다.")
        guide = p.copy()
        for _ in range(spec["iterations"]):
            avg = np.zeros_like(p)
            np.add.at(avg, i, guide[j])
            guide = 0.6 * guide + 0.4 * avg / np.maximum(deg, 1)
        normal = np.zeros_like(p)
        for k in range(f.shape[1]):
            a, b, c = f[:, k], f[:, (k + 1) % f.shape[1]], f[:, k - 1]
            np.add.at(normal, a, np.cross(guide[b] - guide[a], guide[c] - guide[a]))
        norm = np.linalg.norm(normal, axis=1, keepdims=True)
        need((norm[w > 0] > 1e-12).all(), "보조면 법선 붕괴")
        ref = (normal / np.maximum(norm, 1.0e-12))[loop]
        g = w[loop, None]
        need((np.sum(ref * src, axis=1)[g[:, 0] > 0] > 0).all(), "보조면이 반대 방향을 가리킵니다.")
        src = (1.0 - g) * src + g * ref
        src /= np.linalg.norm(src, axis=1, keepdims=True)
    mesh.normals_split_custom_set(src.tolist())
    mesh.update()


def apply(obj, rig, cfg):
    import bpy
    from mathutils import Vector
    from ..bases.sections import topology

    mesh = obj.data
    f = np.array([p.vertices[:] for p in mesh.polygons])
    need(
        topology(f) == catalog()["topology"] and len(mesh.vertices) == 13380,
        "hm08 사각망만 적용할 수 있습니다.",
    )
    need(not obj.get("d3d_shape"), "체형을 중복 적용할 수 없습니다.")
    before = np.array([v.co[:] for v in mesh.vertices])
    _, shift = offsets(cfg)
    head, _ = offsets(cfg, group="head")
    body, _ = offsets(cfg, group="body")
    gradient = gradients(before, body, f)
    field = face_field(before, head) if np.any(head) else None
    if field:
        _, transfer = neck_falloff(before, head, f)
        raw = field(before)
        neutral = transfer(raw)
    else:
        neutral = head
    target = before + body + neutral
    ratios = {}
    if mesh.shape_keys:
        for k in mesh.shape_keys.key_blocks:
            q = np.array([v.co[:] for v in k.data])
            movement = np.einsum("nij,nj->ni", gradient, q - before)
            if field:
                movement += transfer(field(q, raw) - raw)
            if k != mesh.shape_keys.key_blocks[0] and (field or np.any(body)):
                movement, ratios[k.name] = protect_expression(target, movement, f, k.name)
            pos = target + movement
            k.data.foreach_set("co", pos.astype("f4").ravel())
    mesh.vertices.foreach_set("co", target.astype("f4").ravel())
    mesh.update()
    if rig:
        need(
            all(np.allclose(b.matrix_basis, np.eye(4), atol=1e-6) for b in rig.pose.bones),
            "휴식 자세에서 적용하세요.",
        )
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            saved = {b.name: (b.head.copy(), b.tail.copy(), b.z_axis.copy()) for b in rig.data.edit_bones}
            need(set(saved) == set(shift), "관절 보조점과 기준 리그 불일치")
            for b in rig.data.edit_bones:
                h, t, up = saved[b.name]
                d = shift[b.name]
                b.head = h + Vector(d[0])
                b.tail = t + Vector(d[1])
                need(b.length > 1e-6, "체형 적용 중 관절 붕괴")
                b.align_roll(up)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
    obj["d3d_shape"] = digest([cfg["style"], cfg["fit"]])
    obj["d3d_style"] = cfg["style"]
    if ratios:
        obj["d3d_expression_retained"] = ratios
    return dict(
        max_displacement_mm=float(np.linalg.norm(target - before, axis=1).max() * 1000),
        targets=weights(cfg),
        expression_retained=ratios,
        joint_points=int(sum(np.linalg.norm(v, axis=1).max() > 1.0e-8 for v in shift.values())),
    )


def attach(
    ctx, stage_file, *, height_m=None, sections=((0.0, 0.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0)), deform=None
):
    """잠근 MPFB 사본에서 체형 → 공간 배율과 작업별 보정 → 국소 법선 순서로 처리한다."""
    from ..bases import fit
    from ..bases.library import SELECTED
    from .contract import FILE

    folder = job(Path(stage_file).resolve().parents[1])
    cfg = read(folder, FILE)
    need(sha(folder / FILE) == read(folder, "review_lock.json")["inputs"][FILE], "외관 설정 변경")
    obj = fit.attach(ctx, stage_file)
    if active(cfg):
        apply(obj, ctx.rig, cfg)

    def local(p):
        return local_shape(deform(p) if deform else p, cfg["fit"]["contours"])

    fit.refit(obj, ctx.rig, height_m=height_m, sections=sections, deform=local)
    for zone in cfg["fit"]["contours"]:
        pts = np.asarray([v.co[:] for v in obj.data.vertices])
        need((influence(pts, zone) > 0).any(), "곡면 조정 영역에 소체 정점이 없습니다.")
    blend_normals(obj, cfg["fit"]["normal_zones"])
    if active(cfg):
        obj["d3d_fitted"] = obj["d3d_shape"]
    fit.check(obj, read(folder, SELECTED), ctx.rig)
    return obj
