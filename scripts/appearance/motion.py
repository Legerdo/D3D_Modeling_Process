"""GLB 애니메이션을 별도로 표본화해 실제 렌더러의 본 행렬·모프와 구도를 대조한다."""

import math
import numpy as np

from ..base import need
from .glb import at, xform, unit, extrema


def interpolate(times, values, seconds, method, rotation=False):
    times = np.asarray(times).ravel()
    cubic = method == "CUBICSPLINE"
    need(
        method in ("LINEAR", "STEP", "CUBICSPLINE")
        and len(times) > int(cubic)
        and times[0] >= 0
        and (np.diff(times) > 0).all(),
        "클립 시간 또는 보간 오류",
    )
    rows = np.asarray(values, dtype=float).reshape(len(times), 3 if cubic else 1, -1)
    right = int(np.searchsorted(times, seconds, side="right"))
    if right == 0 or right == len(times):
        return rows[0 if right == 0 else -1, int(cubic)]
    left = right - 1
    duration = float(times[right]) - float(times[left])
    t = (seconds - float(times[left])) / duration
    a, b = rows[left, int(cubic)], rows[right, int(cubic)]
    if method == "STEP":
        return a
    if cubic:
        out = (2 * t**3 - 3 * t * t + 1) * a + (3 * t * t - 2 * t**3) * b
        out += duration * ((t**3 - 2 * t * t + t) * rows[left, 2] + (t**3 - t * t) * rows[right, 0])
        return unit(out) if rotation else out
    if not rotation:
        return (1 - t) * a + t * b
    a, b = unit(a), unit(b)
    dot = float(a @ b)
    if dot < 0:
        b = -b
        dot = -dot
    if dot >= 1.0 - 1.0e-6:
        return unit((1 - t) * a + t * b)
    theta = math.acos(dot)
    return unit(math.sin((1 - t) * theta) * a + math.sin(t * theta) * b)


def state(asset, shot):
    weights = {str(p[0].node): list(p[0].weights) for p in asset.parts.values() if p[0].targets}
    if "animation" not in shot:
        weights.update(shot.get("weights", {}))
        return asset.matrices, weights
    clip = at(asset.doc["animations"], shot["animation"], "동작")
    local = {}
    used = set()
    for channel in clip["channels"]:
        target = channel["target"]
        idx, path = target["node"], target["path"]
        need(idx in asset.matrices and (idx, path) not in used, "클립 대상 누락·중복")
        used.add((idx, path))
        s = at(clip["samplers"], channel["sampler"], "동작 표본")
        value = interpolate(
            asset.array(s["input"]),
            asset.array(s["output"]),
            shot["seconds"],
            s.get("interpolation", "LINEAR"),
            path == "rotation",
        )
        if path == "weights":
            need(str(idx) in weights and len(weights[str(idx)]) == len(value), "애니메이션 모프 수 불일치")
            weights[str(idx)] = value.tolist()
        else:
            need(
                path in ("translation", "rotation", "scale")
                and len(value) == (4 if path == "rotation" else 3),
                "클립 변환 채널 오류",
            )
            local.setdefault(idx, dict(asset.nodes[idx]))[path] = value.tolist()
    matrices = {}

    def visit(i, parent):
        node = local.get(i, asset.nodes[i])
        matrices[i] = parent @ xform(node)
        for child in node.get("children", []):
            visit(child, matrices[i])

    for i in asset.root["nodes"]:
        visit(i, np.eye(4))
    return matrices, weights


def sample(asset, shot, rest=None):
    """애니메이션 프레임의 정적 상자 의존·클리핑과 재생 오류를 구분한다."""
    matrices, weights = state(asset, shot)
    actual = shot["actual_weights"]
    need(set(weights) == set(actual), "외부 렌더러에서 모프 부품이 누락됐습니다.")
    delta = 0.0
    for key, values in weights.items():
        row = actual[key]
        need(len(row) == len(values) and np.isfinite(row).all(), "재생 모프 계수 누락")
        delta = max(delta, float(np.max(np.abs(np.array(values) - row))))
    report = dict(weight_error=delta, matched=delta <= 1.0e-5)
    if "animation" not in shot and not shot.get("track"):
        return report
    seen = shot["actual_matrices"]
    err = 0.0
    for key, m in matrices.items():
        q = np.asarray(seen[str(key)], float).reshape(4, 4).T
        need(np.isfinite(q).all(), "비정상 재생 행렬")
        err = max(err, float(np.abs(m - q).max()))
    report.update(matrix_error=err, matched=report["matched"] and err <= 1.0e-5)
    if "animation" not in shot:
        return report
    view = np.reshape(shot["view"], (4, 4)).T
    projection = np.reshape(shot["projection"], (4, 4)).T
    pv = projection @ view
    extent, cropped, outside = [], [], []
    for key, pieces in asset.parts.items():
        node = pieces[0].node
        if node not in shot["visible"]:
            continue
        mat = asset.transform_for(node, matrices)
        morph = dict(zip(pieces[0].targets, weights.get(str(node), []), strict=True))
        limits = []
        for piece in pieces:
            points, _ = asset.sample(piece, morph, matrices=mat, normals=False)
            limits.extend(extrema(points))
            if (np.abs(points @ pv[:3, :3].T + pv[:3, 3]) > 1.0).any():
                cropped.append(key)
        b = np.array(extrema(np.asarray(limits)))
        extent.extend(b)
        low, high = rest[key]
        if np.any((low - b[0]) > 1.0e-5) or np.any((b[1] - high) > 1.0e-5):
            outside.append(key)
    report.update(
        bounds_m=extrema(np.asarray(extent)), crop=sorted(set(cropped)), beyond_rest=sorted(outside)
    )
    return report


def measure(asset, metadata, views):
    return {
        s["id"]: sample(asset, s, metadata["bounds_by_part"])
        for s in views["shots"]
        if s.get("track") or s["category"] in ("expression", "motion") or s["id"] == "worn_000"
    }
