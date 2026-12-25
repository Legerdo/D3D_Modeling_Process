"""눈 간격과 입 높이를 공유하는 정면 단면 및 좌우 투영 여유. 자동 미적 판정에는 사용하지 않는다."""

import numpy as np

from ..base import need, Problem
from ..appearance.sections import front


def outline(points, triangles, z):
    # 꼭짓점의 높이가 정확히 같은 경우에도 가로면을 중복해서 나누지 않는다.
    above = points[:, 2] > z
    tri = triangles[above[triangles].any(1) & ~above[triangles].all(1)]
    a, b = tri.ravel(), np.roll(tri, 1, axis=1).ravel()
    hits = above[a] != above[b]
    start = points[a[hits]]
    delta = points[b[hits]] - start
    return start + ((z - start[:, 2]) / delta[:, 2])[:, None] * delta


def margin(points, triangles, line, mid, width):
    """같은 높이의 메시 지지 거리. 음수여도 교차나 화면의 가림을 증명하지 않는다."""
    line = np.asarray(line, float)
    need(line.ndim == 2 and line.shape[1] == 3 and len(line) >= 3 and np.isfinite(line).all(),
         "입선 표본 오류")
    result = {}
    if not line[:, 0].min() < mid < line[:, 0].max():
        return {"unavailable": "좌우 입선 표본 부족"}
    for angle in (-60, -52.5, -45, 45, 52.5, 60):
        rad = np.radians(abs(angle))
        side = -np.sign(angle)
        direction = [side * np.cos(rad), -np.sin(rad), 0.]
        far = line[(line[:, 0] - mid) * side >= 0]
        edge = far[np.argmax(far @ direction)]
        row = outline(points, triangles, edge[2])
        if not len(row):
            result[str(angle)] = None
            continue
        gap = float(np.max((row - edge) @ direction))
        result[str(angle)] = dict(mm=round(gap * 1000, 5), eye_pct=round(50 * gap / width, 5))
    return result


def measure(points, triangles, guide, lines=None):
    """입 위와 아래 비탈은 같은 가로 위치, 입과 턱은 같은 세로 중심에서 비교한다."""
    if not guide or not len(triangles):
        return {"unavailable": "안면 기준 또는 온전한 표면 부족"}
    w, x0 = guide["iris_dx_m"], guide["mid_x_m"]
    z0, h = guide["mouth_z_m"], guide["eye_z_m"] - guide["mouth_z_m"]
    heights = [.07, .10, .13, -.08, -.12, -.16]
    samples = [[x0 + sign * w * x, z0 + k * h] for k in heights
               for sign in (-1, 1) for x in (.2, .45, .9)]
    samples.extend([x0, z0 + k * h] for k in (.084, -.16, -.40))
    try:
        depth = front(points[:, [0, 2, 1]] * [1., 1., -1.], triangles, np.array(samples))
    except Problem as error:
        return {"unavailable": str(error)}

    def number(v):
        return round(float(v), 5) if np.isfinite(v) else None

    def slope(a, b, dx):
        if not np.isfinite([a, b]).all():
            return None
        return number((a-b) / (dx*w))

    rows = []
    for z, points_at_height in zip(heights, depth[:-3].reshape(-1, 2, 3), strict=True):
        rows.append(dict(offset=z, sides=[
            dict(inner=slope(a, b, .25), outer=slope(b, c, .45)) for a, b, c in points_at_height
        ]))
    top = [side["outer"] for row in rows[:3] for side in row["sides"]]
    nose, lower, chin = depth[-3:]
    return dict(
        levels=rows,
        roll=number(np.mean(top)) if None not in top else None,
        profile_mm=[number(v * 1000) for v in (nose, lower, chin)],
        depth_drop_mm=number((nose-chin)*1000) if np.isfinite([nose, chin]).all() else None,
        margins={key: margin(points, triangles, line, x0, w) for key, line in (lines or {}).items()},
    )


def proposals(raw, req, samples):
    if req.get("form_version") != 2 or req["profile"] != "face":
        return None
    guide = req.get("guide")
    head, tri = raw["mask"], raw["tri"]
    tri = tri[head[tri].all(axis=1)]
    mat = raw["matrix"].astype(float)
    result = {}
    for key in req["recipes"]:
        pts = raw[key].astype(float) @ mat[:3,:3].T + mat[:3,3]
        lines = samples["cards"][key].get("rest_lines", {})
        if not lines and "contact_line" in req["settings"]:
            lines = {"contact_line": pts[req["settings"]["contact_line"]]}
        result[key] = measure(pts, tri, guide, lines)
    return result


def cells(info):
    def val(n):
        return "미확인" if n is None else str(round(n, 3))
    return [val(info.get("roll")), val(info.get("depth_drop_mm")),
            *[" / ".join(val((m.get(str(angle)) or {}).get("mm"))
                         for m in info.get("margins", {}).values()) or "미확인"
              for angle in (-45, 45, -52.5, 52.5, -60, 60)]]


HEADERS = ["옆볼 기울기", "입–턱 깊이차 mm", "−45°", "+45°", "−52.5°", "+52.5°", "−60°", "+60°"]
