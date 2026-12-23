"""정면·측면 폭의 사각지대를 드러내는 단면과 얼굴 앞쪽 깊이. 결과는 수동 검토 신호다."""

from collections import defaultdict

import numpy as np
from ..base import need, Problem


def to_gl(p):
    return [p[0], p[2], -p[1]]


def contour(points, triangles, center):
    """기준점을 둘러싼 유일한 단면을 찾는다. 팔과 내강 고리를 외곽으로 오인하지 않는다."""
    x, y, z = center
    side = points[:, 1] > y
    faces = triangles[side[triangles].any(axis=1) & (~side[triangles]).any(axis=1)]
    need(len(faces), "기준 높이에 교선 없음")
    # 교선에서만 같은 좌표의 UV 경계를 이음. 원본을 용접하지 않는다.
    verts, ix = np.unique(points[faces.ravel()], axis=0, return_inverse=True)
    adjacency = defaultdict(set)
    samples = {}
    for f in ix.reshape(-1, 3):
        pair = []
        for i, j in zip(f, np.roll(f, -1), strict=True):
            a, b = verts[i], verts[j]
            if (a[1] > y) == (b[1] > y):
                continue
            code = tuple(sorted((int(i), int(j))))
            if a[1] == y:
                code = (int(i), int(i))
            if b[1] == y:
                code = (int(j), int(j))
            samples[code] = (a + (b - a) * (y - a[1]) / (b[1] - a[1]))[[0, 2]]
            pair.append(code)
        if len(pair) == 2 and pair[0] != pair[1]:
            a, b = pair
            adjacency[a].add(b)
            adjacency[b].add(a)
    need(adjacency and all(len(v) == 2 for v in adjacency.values()), "단면이 닫히지 않거나 갈라짐")
    found = []
    while adjacency:
        first = k = next(iter(adjacency))
        loop = []
        while True:
            loop.append(samples[k])
            near = adjacency.pop(k)
            rest = [v for v in near if v in adjacency]
            if not rest:
                need(first in near, "단면 고리 끊김")
                break
            k = min(rest)
        c = np.asarray(loop)
        a, b = c.T
        u, v = np.roll(a, 1), np.roll(b, 1)
        hits = (b > z) != (v > z)
        if np.sum(a[hits] + (z - b[hits]) * (u[hits] - a[hits]) / (v[hits] - b[hits]) > x) % 2:
            found.append(c)
    need(len(found) == 1, "단면 기준점이 외부이거나 둘러싼 고리가 여럿입니다.")
    c = found[0]
    spans = np.ptp(c @ np.array([[1.0, 0.0, 1.0, 1.0], [0.0, 1.0, 1.0, -1.0]]), axis=0)
    spans[2:] /= np.sqrt(2.0)
    ref = float(np.linalg.norm(spans[:2]) / np.sqrt(2))
    need(ref > 1.0e-9, "단면 폭 소실")
    return dict(
        samples=len(c),
        widths_mm=(spans * 1000).tolist(),
        ellipse_mm=ref * 1000,
        deviation_pct=((spans[2:] / ref - 1) * 100).tolist(),
        perimeter_mm=float(1000 * np.linalg.norm(c - np.roll(c, 1, axis=0), axis=1).sum()),
        center_mm=((c.max(0) + c.min(0)) * 500).tolist(),
    )


def front(points, triangles, xy):
    """정면(+Z)에서 보이는 첫 표면의 삼각형 교점만 쓴다."""
    tri = points[triangles]
    good = (tri[:, :, :2].min(1) <= xy.max(0)).all(1) & (tri[:, :, :2].max(1) >= xy.min(0)).all(1)
    a, b, c = tri[good].transpose(1, 0, 2)
    e, f = b - a, c - a
    det = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
    ok = det > 1e-14
    need(ok.any(), "앞면 삼각형 없음")
    det, a, e, f = det[ok], a[ok], e[ok], f[ok]
    result = []
    step = max(1, min(256, 1000000 // len(a)))
    for i in range(0, len(xy), step):
        delta = xy[i : i + step, None] - a[None, :, :2]
        u = (delta[:, :, 0] * f[:, 1] - delta[:, :, 1] * f[:, 0]) / det
        v = (delta[:, :, 1] * e[:, 0] - delta[:, :, 0] * e[:, 1]) / det
        depth = a[:, 2] + u * e[:, 2] + v * f[:, 2]
        depth[(u < -1.0e-7) | (v < -1.0e-7) | (u + v > 1.0000001)] = -np.inf
        result.extend(depth.max(1))
    return np.array(result)


def cheek(points, triangles, guide):
    x0 = guide["mid_x_m"]
    dx = guide["iris_dx_m"]
    mouth = guide["mouth_z_m"]
    eye = guide["eye_z_m"]
    x = dx * np.linspace(0.8, 1.2, 51)
    x = x0 + np.r_[-x[::-1], x]
    y = mouth + np.linspace(0.1, 0.7, 61) * (eye - mouth)
    grid = np.array(np.meshgrid(x, y)).reshape(2, -1).T
    z = front(points, triangles, grid).reshape(len(y), len(x))
    ok = np.isfinite(z).all(0)
    need(ok.all(), f"볼 표면이 없거나 가려진 선 {int((~ok).sum())}개")
    side = z[30] - (z[0] + z[-1]) * 0.5
    region = (
        (abs(points[:, 0] - x0) < dx * 0.5)
        & (points[:, 1] > mouth + 0.3 * (eye - mouth))
        & (points[:, 1] < mouth + 0.7 * (eye - mouth))
    )
    need(region.any(), "코 기준 구간의 표본 없음")
    apex = points[region][np.argmax(points[region, 2])]
    offsets = apex[0] + np.array([-1, 1]) * dx * 0.25
    depth = front(points, triangles, np.column_stack([offsets, np.full(2, apex[1])]))
    need(np.isfinite(depth).all(), "코 양쪽 대응점 없음")
    slope = np.degrees(np.arctan(np.gradient(z, y, axis=0)))
    curves = {}
    # 홍채선에서 벗어나는 아래턱과 입꼬리는 중앙을 향해 좁힌 별도 세로선으로 본다.
    for key, (lower, upper, offset) in {
        "jaw": (-0.46, -0.12, 0.36),
        "mouth": (-0.14, 0.16, 0.67),
        "cheek": (0.1, 0.65, 1.0),
        "under_eye": (0.6, 0.8, 0.95),
    }.items():
        levels = mouth + np.linspace(lower, upper, 15) * (eye - mouth)
        step = float(levels[1] - levels[0])
        line = np.array([[x0 + sign * dx * offset, h] for sign in (-1, 1) for h in levels])
        sample = front(points, triangles, line).reshape(2, -1)
        if np.isfinite(sample).all():
            angles = np.degrees(np.arctan(np.gradient(sample, step, axis=1)))
            curves[key] = dict(
                depth_mm=(sample * 1000).tolist(),
                heights_m=levels.tolist(),
                max_turn_deg=np.max(abs(np.diff(angles, axis=1)), axis=1).tolist(),
            )
        else:
            curves[key] = dict(unavailable="양쪽 앞면 대응을 찾지 못했습니다.")
    return dict(
        lines=len(x),
        depth_median_mm=(np.median(z, axis=1) * 1000).tolist(),
        curves=curves,
        tangent_median_deg=np.median(slope, axis=1).tolist(),
        bulge_mm=float(np.median(side) * 1000),
        bulge_by_side_mm=[float(np.median(a) * 1000) for a in np.split(side, 2)],
        nose_drop_mm=((apex[2] - depth) * 1000).tolist(),
    )


def measure(asset, cfg):
    cache = {}

    def surface(name):
        if name not in cache:
            cache[name] = asset.surface(name)
        return cache[name]

    rows = {}
    for spec in cfg["slices"]:
        center = to_gl(spec["center_m"])
        try:
            path = rows[spec["id"]] = contour(*surface(spec["part"]), center)
            path["height_m"] = center[1]
            path["neighbors"] = []
            for direction in (-1, 1):
                nearby = list(center)
                nearby[1] += direction * spec.get("step_mm", 5) * 0.001
                try:
                    other = contour(*surface(spec["part"]), nearby)
                except Problem as e:
                    other = dict(unavailable=str(e))
                path["neighbors"].append(dict(height_m=nearby[1], **other))
        except Problem as e:
            rows[spec["id"]] = dict(unavailable=str(e))
    face = {}
    if cfg["cheek"]:
        try:
            face = cheek(*surface(cfg["cheek"]["part"]), cfg["cheek"])
        except Problem as e:
            face = dict(unavailable=str(e))
    return dict(slices=rows, face=face, diagnostic_only=True)
