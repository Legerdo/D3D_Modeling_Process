"""그림에서 측정한 흔적과 실제로 지켜야 하는 길이를 분리한다."""

from math import cos, radians, sin

import numpy as np
from PIL import Image

from ..base import need, read, safe
from .contract import illustration


def adjudicate(plan, stage, report):
    """원래 부위별 결과까지 보존하고 같은 사진에서 필수 판정을 재계산한다."""
    views = {v["id"]: v for v in plan["views"]}
    details = {r["id"]: r["view"] for r in plan["quality"]["details"]}
    warnings = []
    measured = []
    for topic, group in (("outline", "views"), ("pin", "landmarks"), ("detail", "details")):
        for key, row in report[group].items():
            view_id = details[key] if group == "details" else key.split("/")[0]
            is_ref = illustration(plan, views[view_id])
            row["use"] = "illustration" if is_ref else "measured"
            if not row["passed"]:
                (warnings if is_ref else measured).append(topic + "/" + key)
    report["reference"] = dict(
        differences=warnings,
        failed_measurements=measured,
        views=[k for k in stage["views"] if illustration(plan, views[k])],
    )
    # silhouette, locations, 각 passed에는 예전 기준과의 비교를 그대로 남긴다.
    report["passed"] = not measured and report["motion"] and report["clearance"] and all(report["functional"].values())


def projected_length(row, view):
    if not row.get("end") or view["camera"]["distance_m"] is not None:
        return None
    return abs(row["xy"][0] - row["end"][0]) * view["camera"]["span_m"] / max(view["crop"][2:])


def paired_features(plan):
    """같은 물리점이라고 가정했을 때의 비율과 실제 작화상의 차이. 각도를 역산하지 않는다."""
    by_id = {v["id"]: v for v in plan["views"]}
    groups = {}
    for row in plan["form"]["observations"]:
        if "feature" not in row:
            continue
        view = by_id[row["view"]]
        camera = view["camera"]
        length = projected_length(row, view)
        if not length or camera["elevation"] or view["pose"] != "rest":
            continue
        k = row["feature"]
        values = groups.setdefault(k, {})
        angle = camera["yaw"] % 360
        need(angle not in values, k + " 같은 각도의 가로 관찰선이 겹칩니다.")
        values[angle] = length
    return {k: dict(observed=(w[45] + w[315]) / (2 * w[0]), same_points=cos(radians(45)))
            for k, w in groups.items() if {0, 45, 315} <= set(w)}


def envelope(samples):
    """수평 정투영 외곽의 지지 거리. 빈 각도는 상하한만 얻는다."""
    if not {0, 45, 90} <= samples.keys():
        return None
    sine = lambda v: sin(radians(v))
    hi = (sine(30) * samples[45] + sine(15) * samples[90]) / sine(45)
    lo = (sine(60) * samples[45] - sine(15) * samples[0]) / sine(45)
    if 135 in samples:
        lo = max(lo, (sine(75) * samples[90] - sine(30) * samples[135]) / sine(45))
    return dict(min_mm=lo * 1000, max_mm=hi * 1000, conflict=bool(lo > hi + 1e-9))


def support(folder, plan, prep):
    guide = read(folder, "appearance.json").get("cheek")
    if not guide:
        return []
    rows = []
    for view in plan["views"]:
        cam = view["camera"]
        if (view.get("level") != "head" or view["pose"] != "rest" or cam["elevation"]
                or cam["distance_m"] is not None or cam["yaw"] % 45):
            continue
        with Image.open(safe(prep, view["id"] + "_mask.png", file=True)) as im:
            rows.append((view, np.asarray(im) > 127))
    result = []
    for offset in (-0.4, -0.15, 0, 0.15, 0.35):
        z = guide["mouth_z_m"] + offset * (guide["eye_z_m"] - guide["mouth_z_m"])
        for sign in (-1, 1):
            for edge in (-1, 1):
                samples, used = {}, {}
                for v, mask in rows:
                    cam = v["camera"]
                    a = sign * cam["yaw"] % 360
                    if a not in (0, 45, 90, 135) or a in samples:
                        continue
                    x0, y0, z0 = cam["target_m"]
                    h, w = mask.shape
                    pitch = cam["span_m"] / max(w, h)
                    line = round(h * .5 + (z0 - z) / pitch - .5)
                    if not 0 <= line < h:
                        continue
                    ids = np.flatnonzero(mask[line])
                    if not len(ids) or ids[0] == 0 or ids[-1] == w - 1:
                        continue
                    theta = radians(cam["yaw"])
                    u = (float(ids[-1] if edge > 0 else ids[0]) + .5 - w * .5) * pitch
                    samples[a] = edge * (u + x0 * cos(theta) + y0 * sin(theta))
                    used[a] = v["id"]
                bound = envelope(samples)
                if bound:
                    result.append(dict(yaw=sign * 60, side="right" if edge > 0 else "left", z_m=z,
                                       views=list(used.values()), **bound))
    return result


def evidence(folder, plan, prep):
    ref = plan["form"]
    result = dict(uses=ref["sources"], notes=ref["observations"], features=paired_features(plan),
                  limits_60=support(folder, plan, prep), purpose="그림의 작화 충돌과 가림 재확인용 · 합격 조건 없음")
    from .contract import enhanced
    if enhanced(plan):
        from .anchors import common, proposals
        result.update(common=common(plan), proposals=proposals(plan, read(folder, "appearance.json")["style"]))
    return result
