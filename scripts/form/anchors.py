"""여러 전개도에 표시된 한 물리점의 위치와 모순. 결과는 작업자용 초안이다."""

import numpy as np

from tools.geometry.projection import Camera


def _solve(rows):
    # 투영의 픽셀 척도를 미터로 통일한다. 큰 확대 컷이 작은 컷을 압도하지 않는다.
    matrix, target = [], []
    for _, cam, xy, weight in rows:
        axes = cam.axes[:2]
        rhs = axes @ cam.origin + (xy - [.5 * cam.width, .5 * cam.height]) / cam.scale
        matrix.extend(axes * np.sqrt(weight))
        target.extend(rhs * np.sqrt(weight))
    if len(rows) < 2:
        return None
    point, _, rank, s = np.linalg.lstsq(matrix, target, rcond=1.e-6)
    if rank != 3 or not np.isfinite(point).all():
        return None
    residual = {v: round(float(np.linalg.norm(cam.project(point)[:2] - xy)), 5)
                for v, cam, xy, _ in rows}
    return dict(xyz_m=point.round(9).tolist(), residual_px=residual, condition=round(float(s[0] / s[-1]), 3))


def common(plan):
    weights = {(row["view"], row["point"]): row["weight"] for row in plan["form"]["refinement"]["anchors"]}
    groups, skipped = {}, []
    for view in plan["views"]:
        key = view["id"]
        ok = view["pose"] == "rest" and view["camera"]["distance_m"] is None
        if ok:
            cam = Camera.from_view(view)
        for m in view["landmarks"]:
            point = m["id"]
            weight = weights.get((key, point), 1.)
            if not ok or not weight:
                skipped.append(dict(view=key, point=point, reason="not_rest_ortho" if not ok else "excluded"))
                continue
            groups.setdefault(point, []).append((key, cam, np.array(m["xy"]), weight))
    result = {}
    for key, rows in groups.items():
        solved = _solve(rows)
        if solved and len(rows) >= 3:
            # 자기 자신까지 맞춘 잔차와 나머지 각도만으로 예상한 위치를 구별한다.
            held = {}
            for i, (v, cam, xy, _) in enumerate(rows):
                other = _solve(rows[:i] + rows[i+1:])
                held[v] = (round(float(np.linalg.norm(cam.project(other["xyz_m"])[:2] - xy)), 5)
                           if other else None)
            solved["withheld_px"] = held
        result[key] = dict(views=[v for v, *_ in rows], weights=[w for *_, w in rows],
                           **(solved or {"unavailable": "독립적인 중립 직교 구도 부족"}))
    return dict(points=result, skipped=skipped)


def proposals(plan, style):
    """불확실한 묶음을 정규화하거나 일부만 채택하지 않는다. 등록점과 합격선을 바꾸지 않는다."""
    views = {v["id"]: v for v in plan["views"]}
    cfg = plan["form"]["refinement"]
    excluded = {(a["view"], a["point"]) for a in cfg["anchors"] if not a["weight"]}
    result = []
    for row in cfg["proposals"]:
        v = views[row["view"]]
        w, h = v["crop"][2:]
        limit = row["limit_px"]
        ids = row["controls"]
        manual = {m["id"]: m["xy"] for m in v["landmarks"]}
        first, other, sigma = (row[k] for k in ("predicted", "repeat", "sigma_px"))
        reasons = []
        if style != "realistic" or plan["form"]["sources"][v["image"]-1] != "measured":
            reasons.append("not_calibrated_photo")
        if v["pose"] != "rest" or any((v["id"], k) in excluded for k in ids):
            reasons.append("no_controls")
        if not (set(ids) <= set(first) == set(other) == set(sigma)):
            reasons.append("incomplete")
        else:
            if any(not (0 <= x < w and 0 <= y < h) for table in (first, other) for x, y in table.values()):
                reasons.append("outside")
            if max(sigma.values()) > limit:
                reasons.append("uncertain")
            if any(np.linalg.norm(np.subtract(first[k], other[k])) > limit for k in first):
                reasons.append("unstable")
            for table in (first, other):
                a, b = ids[0], ids[1]
                source = manual[b][0] - manual[a][0]
                span = table[b][0] - table[a][0]
                if source * span <= 0:
                    reasons.append("reversed")
                if abs(span - source) > limit:
                    reasons.append("scale")
                if any(np.linalg.norm(np.subtract(table[k], manual[k])) > limit for k in ids):
                    reasons.append("drift")
        result.append(dict(id=row["id"], view=v["id"], source=row["source"], reasons=sorted(set(reasons)),
                           suggested={} if reasons else {k: p for k, p in first.items()
                                                        if k not in manual and (v["id"], k) not in excluded}))
    return result
