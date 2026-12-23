"""등록 원화에 대한 진단 전용 단면 오차. 전체 전경, 피부와 장식의 기여를 구분한다."""

import math
import numpy as np
from PIL import Image

from scripts.base import finite, need, read, safe, sha, token
from scripts.appearance.glb import GLB
from scripts.candidates import registry
from .projection import Camera, triangulate
from ..review.assets import delivery, model_points


def cross_section(vertices, triangles, row):
    """투영된 각 삼각형의 같은 높이를 자르고 x 좌표의 양 극값을 구한다."""
    higher = vertices[:, 1] > row
    mask = higher[triangles]
    cut = triangles[mask.any(1) & ~mask.all(1)]
    if not len(cut):
        return None
    i, j = cut.ravel(), np.roll(cut, -1, axis=1).ravel()
    side = higher[i] != higher[j]
    a, b = vertices[i[side]], vertices[j[side]]
    u = (row - a[:, 1]) / (b[:, 1] - a[:, 1])
    x = a[:, 0] + (b[:, 0] - a[:, 0]) * u
    return [float(x.min()), float(x.max())]


def sample(points, faces, camera, mask, center, radius, side):
    need(side in ("left", "right"), "left 또는 right를 지정하세요.")
    need(
        type(radius) is int
        and radius >= 0
        and type(center) is int
        and center - radius >= 0
        and center + radius < camera.height,
        "화면 안의 행과 반경을 지정하세요.",
    )
    need(mask.shape == (camera.height, camera.width), "카메라와 마스크 크기 불일치")
    triangles = triangulate(faces)
    projected = camera.project(points)
    need(
        np.isfinite(projected).all() and triangles.min() >= 0 and triangles.max() < len(points),
        "단면 좌표나 정점 번호 오류",
    )
    # 요청한 띠에 닿는 면만 남겨 전체 모델을 매 행에서 검색하지 않는다.
    y = projected[triangles, 1]
    triangles = triangles[(y.min(1) <= center + radius + 0.5) & (y.max(1) > center - radius + 0.5)]
    rows = []
    for row in range(center - radius, center + radius + 1):
        x = np.flatnonzero(mask[row])
        model = cross_section(projected, triangles, row + 0.5)
        need(len(x) and model is not None, f"{row}행에 원화 또는 부품 단면이 없습니다.")
        need(
            x[0] > 0 and x[-1] < camera.width - 1 and 0 < model[0] <= model[1] < camera.width,
            f"{row}행에서 원화 또는 모델이 잘립니다.",
        )
        error = x[0] - model[0] if side == "left" else model[1] - (x[-1] + 1)
        rows.append(dict(row=row, outside_px=float(error)))
    return rows


def metrics(rows):
    values = np.asarray([r["outside_px"] for r in rows])
    return dict(
        count=len(rows),
        median_outside_px=float(np.median(values)),
        mean_absolute_px=float(np.mean(abs(values))),
        peak_absolute_px=float(abs(values).max()),
    )


def surfaces(folder, plan, capture, file, part, target):
    g = GLB(file)
    yield "delivery", model_points(g, part)
    if not target:
        return
    reg = registry.registry(folder, plan, token(target))
    need(reg["object"] == part, "선발한 후보와 부품 불일치")
    d, req, decision = registry.record(folder, reg)
    stamp = read(capture, "measurements.json")["candidates"]["selections"][target]
    need(
        decision and decision["id"] and stamp == sha(d.parent / "registry.json"), "조립과 후보 선발 기록 불일치"
    )
    with np.load(safe(d, "surfaces.npz", file=True), allow_pickle=False) as data:
        counts = data["counts"]
        need(
            len(counts) and np.all(counts == counts[0]) and counts[0] in (3, 4),
            "후보 단면은 같은 크기의 삼각 또는 사각 면을 지원합니다.",
        )
        faces = data["faces"].reshape(len(counts), int(counts[0]))
        mat = data["matrix"]
        for key in req["recipes"]:
            xyz = data[key] @ mat[:3, :3].T + mat[:3, 3]
            yield key, (xyz, faces)


def profile(arg, part, edges, row, radius, *, target=None, height_m=None, baseline=None):
    folder, plan, capture, file = delivery(arg)
    lock = read(folder, "review_lock.json")
    specs = {}
    images = []
    for edge in edges:
        key, _, side = edge.rpartition(":")
        token(key, "구도")
        need(
            edge not in specs and side in ("left", "right"),
            "중복되지 않는 구도ID:left 또는 구도ID:right를 지정하세요.",
        )
        view = next((q for q in plan["views"] if q["id"] == key), None)
        need(view and view["pose"] == "rest", "등록한 중립 구도가 아닙니다. " + key)
        camera = Camera.from_view(view)
        rel = lock["reference"] + "/" + key + "_subject.png"
        image = safe(folder, rel, file=True)
        need(sha(image) == lock["inputs"][rel], "원화 마스크 변경")
        with Image.open(image) as ref:
            mask = np.asarray(ref.getchannel("A")) > 127
        center = row
        if height_m is not None:
            need(
                finite(height_m) and abs(view["camera"]["elevation"]) < 1e-8,
                "월드 높이는 수평 직교 카메라 전용입니다.",
            )
            center = math.floor(camera.project([0, 0, height_m])[1])
        specs[edge] = dict(
            view=key, side=side, row=center, mask=lock["inputs"][rel], camera=lock["cameras"]["views"][key]
        )
        images.append((edge, camera, mask, center, side))
    need(images and (row is None) != (height_m is None), "중심 행 또는 월드 높이 중 하나만 필요합니다.")
    record = dict(job=folder.name, part=part, asset=sha(file), edges=specs, radius_px=radius, results={})
    for label, (points, faces) in surfaces(folder, plan, capture, file, part, target):
        details = {}
        samples = []
        for edge, camera, mask, center, side in images:
            rows = sample(points, faces, camera, mask, center, radius, side)
            details[edge] = metrics(rows)
            samples.extend(rows)
        record["results"][label] = dict(edges=details, **metrics(samples))
    if target:
        _, _, decision = registry.record(folder, registry.registry(folder, plan, target))
        record["selected"] = decision["id"]
    if baseline:
        old = profile(baseline, part, edges, row, radius, height_m=height_m)
        need(specs == old["edges"], "같은 등록 카메라와 마스크에서만 비교할 수 있습니다.")
        record["baseline"] = dict(job=old["job"], asset=old["asset"], **old["results"]["delivery"])
    return record
