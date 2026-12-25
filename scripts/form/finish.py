"""선발 이유가 마감과 GLB에서 유지되는지 같은 원본 정점과 단면으로 추적한다."""

import numpy as np

from ..base import need, safe, read, token


def statistics(delta):
    distances = np.linalg.norm(delta, axis=1) * 1000
    return dict(median_mm=float(np.median(distances)), peak_mm=float(distances.max()),
                changed=int(np.count_nonzero(distances)))


def trace(base, chosen, actual):
    need(base.shape == chosen.shape == actual.shape and len(base) >= 3
         and np.isfinite(actual).all(), "선발 범위가 다르거나 중립 위치가 유효하지 않습니다.")
    tol = np.finfo("f4").eps * max(float(abs(base).max()), float(np.ptp(base, axis=0).max()))
    active = np.max(abs(chosen - base), axis=1) > tol
    left = np.max(abs(actual - base), axis=1) > tol
    kept = int((active & left).sum())
    need(kept >= min(2, int(active.sum())), "목표 부위의 선발 변형이 마감에서 사라졌습니다.")
    return dict(original_to_choice=statistics(chosen - base), choice_to_finish=statistics(actual - chosen),
                original_to_finish=statistics(actual - base), retained_points=kept)


def alignment(base, chosen, actual):
    """다른 방향으로 다시 움직인 점도 '움직임 유지'로 세는 오독을 막는다. 선택은 작업자가 한다."""
    wanted, final = chosen - base, actual - base
    norm = float(np.sum(wanted * wanted))
    if norm <= 1.e-20:
        return {"unavailable": "공통 초안을 선택해 비교할 변위가 없습니다."}
    scale = float(np.sum(wanted * final) / norm)
    orthogonal = final - scale * wanted
    return dict(along=round(scale, 6), other_rms_mm=round(float(np.sqrt(
        np.mean(np.sum(orthogonal**2, axis=1))) * 1000), 6))


def profiles(points, tri, edges, guide):
    """턱 폭과 입 주변 깊이는 서로 다른 단서다. 표본이 없는 줄은 메우지 않는다."""
    from ..appearance.sections import front
    from ..base import Problem

    w = guide["iris_dx_m"]
    h = guide["eye_z_m"] - guide["mouth_z_m"]
    xs = guide["mid_x_m"] + w * np.array([-1.1, -.9, -.45, 0., .45, .9, 1.1])
    rows = [-.7, -.52, -.38, -.24, -.12, -.03, .03, .07, .1, .13, .23, .4]
    levels = guide["mouth_z_m"] + h * np.asarray(rows)
    samples = np.array([(x, z) for z in levels for x in xs])
    try:
        depth = front(points[:, [0, 2, 1]] * [1, 1, -1], tri, samples).reshape(len(rows), -1)
    except Problem as error:
        return dict(unavailable=str(error))
    a, b = points[edges.T]
    results = []
    for level, row in zip(levels, depth, strict=True):
        ok = (a[:, 2] > level) != (b[:, 2] > level)
        ab = b[ok] - a[ok]
        x = a[ok, 0] + (level - a[ok, 2]) / ab[:, 2] * ab[:, 0]
        values = [round(float(v * 1000), 5) if np.isfinite(v) else None for v in row]
        results.append(dict(z_m=float(level), width_mm=float(np.ptp(x) * 1000) if len(x) >= 2 else None,
                            depth_mm=values))
    return dict(x_m=xs.tolist(), levels=results)


def native_evidence(w, ctx, checks):
    """승인용 장면을 저장한 뒤에만 같은 부위 카메라로 보조 사진을 만든다."""
    import bpy
    from ..blender.assembly import object_in
    from ..candidates.preview import _isolated
    from ..candidates.surface import positions

    arrays, info = {}, {}
    for key, surface, _, _ in checks:
        req = surface.req
        arrays[key] = positions(surface.obj.data.vertices)
        info[key] = req["object"]
        if req["stage"] != ctx.stage["id"]:
            continue
        path = w.OUT / "finish" / key
        path.mkdir(parents=True)
        where = f"candidates/{key}/{req['round']}/samples.json"
        surface.framing = read(w.BASE, where)["framing"]
        cam = object_in("QA_Finish", bpy.data.cameras.new("QA_Finish"), True, "Cameras")
        w.shown_only(ctx.objects, [])
        xyz = w.mesh_xyz(surface.obj, bpy.context.evaluated_depsgraph_get())
        need(len(xyz) == len(surface.base), "마감 평가면의 원래 정점 순서를 확인할 수 없습니다.")
        _isolated(w, ctx, surface, xyz, cam, path, clay=(-60, 60), flat=(-45, 45))
        bpy.data.objects.remove(cam, do_unlink=True)
    if arrays:
        with (w.OUT / "finish.npz").open("xb") as output:
            np.savez_compressed(output, **arrays)
    return info


def files(d, meta):
    if not meta.get("form"):
        return []
    paths = [safe(d, "finish.npz", file=True)]
    for name in meta["form"]:
        token(name)
        path = safe(d, "finish/" + name)
        if path.is_dir():
            paths.extend(safe(path, k + ".png", file=True) for k in ("clay_-60", "clay_60", "flat_-45", "flat_45"))
    return paths


def exported(d, glb, name, actual, mask):
    with np.load(safe(d, "appearance/mapping.npz", file=True), allow_pickle=False) as data:
        ids = data[name + "__vertex"]
    need(ids.ndim == 1 and np.issubdtype(ids.dtype, np.integer)
         and np.array_equal(np.unique(ids), np.arange(len(actual))), name + " 편집본 대응점 누락")
    stored = np.vstack([piece.xyz for piece in glb.parts[name]])
    need(len(stored) == len(ids), name + " 분할점 수 변경")
    positions = actual[:, [0, 2, 1]] * [1, 1, -1]
    err = np.linalg.norm(stored - positions[ids], axis=1)
    need(np.isfinite(err).all() and np.max(err) <= 1.e-5, name + " 마감·인계 원래 위치 불일치")
    return dict(checked=int(mask.sum()), samples=int(mask[ids].sum()), peak_mm=float(np.max(err[mask[ids]]) * 1000))


def measure(folder, plan, d, stage):
    from ..candidates.registry import selection

    chosen = selection(folder, plan, stage)
    targets = read(d, "measurements.json")["form"]
    need({k: row["request"]["object"] for k, row in chosen.items()} == targets, "선발된 부위의 마감 기록이 없습니다.")
    if not targets:
        return {}
    if stage == "assembly":
        from ..appearance.glb import GLB
        asset = GLB(safe(d, "exchange/asset.glb", file=True))
    report = {}
    guide = read(folder, "appearance.json")["cheek"]
    with np.load(safe(d, "finish.npz", file=True), allow_pickle=False) as finished:
        need(set(finished.files) == set(targets), "마감 부위의 수가 달라졌습니다.")
        for target, row in chosen.items():
            req, cid = row["request"], row["choice"]
            name = req["object"]
            home = safe(folder, f"candidates/{target}/{req['round']}")
            if stage == req["stage"]:
                for img in ("flat_45", "flat_-45", "clay_60", "clay_-60"):
                    safe(d, f"finish/{target}/{img}.png", file=True)
            with np.load(safe(home, "surfaces.npz", file=True), allow_pickle=False) as data:
                matrix = data["matrix"]
                mask = data["focus"]
                actual = finished[target]
                coords = [data["cand_01"], data[cid], actual]
                world = [p @ matrix[:3, :3].T + matrix[:3, 3] for p in coords]
                result = trace(*(p[mask] for p in world))
                if req.get("form_version") == 2:
                    result["direction"] = alignment(*(p[mask] for p in world))
                result.update(part=name, choice=cid, round=req["round"], count=int(mask.sum()),
                              slot=next(v for v, k in req["labels"].items() if k == cid))
                if guide and guide["part"] == name and req["profile"] == "face":
                    tri, edges, head = data["tri"], data["edges"], data["mask"]
                    tri, edges = tri[head[tri].all(axis=1)], edges[head[edges].all(axis=1)]
                    result["profiles"] = {k: profiles(p, tri, edges, guide)
                                          for k, p in zip(("original", "selected", "finished"), world, strict=True)}
                    if req.get("form_version") == 2:
                        from .contours import measure as contours
                        result["contours"] = {k: contours(p, tri, req.get("guide"))
                                              for k, p in zip(("original", "selected", "finished"), world, strict=True)}
                if stage == "assembly":
                    result["exported"] = exported(d, asset, name, actual, mask)
                report[target] = result
    return report
