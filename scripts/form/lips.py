"""한 접촉선에 여러 부속을 매고, 동일 표본의 닫힘·개구·복귀를 대조한다."""

import numpy as np

from ..base import finite, need, vector
from .contract import indices, records


def validate(rules, parts):
    for rule in records(rules, "입술 접촉"):
        need(set(rule) == {"id", "upper", "lower", "max_closed_mm", "min_open_mm", "up"},
             "입술 접촉선 항목 누락 또는 추가")
        for side in ["upper", "lower"]:
            row = rule[side]
            need(isinstance(row, dict) and set(row) == {"part", "vertices"} and row["part"] in parts,
                 "접촉선 부품과 원래 점 번호 확인")
            indices(row["vertices"], "입술 접촉선", 3)
        upper, lower = rule["upper"], rule["lower"]
        n = len(upper["vertices"])
        need(n == len(lower["vertices"]) and n % 2 == 1, "입술 상하의 대응점은 중앙을 포함한 홀수 쌍입니다.")
        if upper["part"] == lower["part"]:
            need(upper["vertices"][n // 2] != lower["vertices"][n // 2], "열릴 입술 중앙이 같은 점입니다.")
        need(finite(rule["max_closed_mm"]) and finite(rule["min_open_mm"])
             and rule["min_open_mm"] > rule["max_closed_mm"] >= 0, "입술 닫힘 상한과 개구 하한 확인")
        need(np.linalg.norm(vector(rule["up"], 3, "입술 위쪽 축")) > 1e-9, "입술 위쪽 축 소실")


def line_binding(points, xyz, path, max_mm):
    """부속마다 다른 피부 면을 고르는 대신, 하나의 원래 선분열에 투영한 비율을 고정한다."""
    indices(path, "공통 입선", 3)
    need(max(path) < len(xyz) and len(points), "접촉선 번호 또는 부속 크기 오류")
    edges = np.column_stack((path[:-1], path[1:]))
    a, b = xyz[edges.T]
    direction = b - a
    length2 = (direction * direction).sum(1)
    need(np.min(length2) > 1e-16, "입술 기준선의 중복 위치")
    selected, weights, peak = [], [], 0.
    for start in range(0, len(points), 256):
        trial = points[start:start + 256, None, :] - a
        t = np.clip(np.einsum("ijk,jk->ij", trial, direction) / length2, 0, 1)
        distances = np.linalg.norm(trial - t[:, :, None] * direction, axis=2)
        best = distances.argmin(axis=1)
        idx = np.arange(len(best))
        peak = max(peak, float(distances[idx, best].max() * 1000.))
        selected.append(edges[best])
        u = t[idx, best]
        weights.append(np.column_stack((1 - u, u)))
    need(peak <= max_mm + 1e-5, f"공통 입선 거리 {peak:.4f} mm 초과")
    return np.vstack(selected), np.vstack(weights), peak


def related(rules, available):
    result = []
    for r in rules:
        names = {r[k]["part"] for k in ("upper", "lower")}
        if names & available:
            need(names <= available, r["id"] + " 위아래 입술을 같은 비교에 포함하세요.")
            result.append(r)
    return result


def midline(rule, positions):
    rows = []
    for side in ("upper", "lower"):
        spec = rule[side]
        src = positions[spec["part"]]
        need(max(spec["vertices"]) < len(src), "입술 대응점 범위 오류")
        rows.append(src[spec["vertices"]])
    return (rows[0] + rows[1]) * .5


def gaps(rule, positions, label):
    """입꼬리는 닫힌 채 가운데만 열리는 경우가 있어 중앙의 부호 있는 간격을 따로 본다."""
    def take(side):
        end = rule[side]
        coords = positions[end["part"]]
        ids = end["vertices"]
        need(max(ids) < len(coords), rule["id"] + " 입술 대응점 누락")
        return coords[ids]

    delta = (take("upper") - take("lower")) * 1000.
    need(np.isfinite(delta).all(), "비정상 접촉선 위치")
    up = np.asarray(rule["up"], float)
    height = delta @ (up / np.linalg.norm(up))
    distances = np.linalg.norm(delta, axis=1)
    middle = len(height) // 2
    passed = True
    if label in ("rest", "return"):
        passed = distances.max() <= rule["max_closed_mm"] + 1.e-5
    elif label == "open_100":
        passed = height[middle] >= rule["min_open_mm"] - 1.e-5
    # 작은 개구에서 입술이 뒤집히는 경우를 끝 자세 검사만으로 놓치지 않는다.
    if label.startswith(("open_", "mixed")):
        passed = passed and height.min() >= -rule["max_closed_mm"] - 1.e-5
    return dict(id=rule["id"], pose=label, max_mm=float(distances.max()), center_mm=float(height[middle]),
                ends_mm=[float(distances[0]), float(distances[-1])], passed=bool(passed))


def check_glb(glb, form, views, mapping, rest_lines=None):
    rules = form.get("closures", [])
    if not rules:
        return []
    names = {r[side]["part"] for r in rules for side in ("upper", "lower")}
    targets = {name: mapping[name + "__vertex"] for name in names}
    result = []
    for s in views["shots"]:
        if s["id"] == "worn_000":
            label = "rest"
        elif s["category"] == "expression" and s["channel"] == "pbr":
            label = s["id"].removesuffix("_pbr")
        elif s["id"] == "holdout_mix":
            label = "mixed_holdout"
        else:
            continue
        pts = {}
        for name in names:
            chunk = []
            for piece in glb.parts[name]:
                active = s["actual_weights"].get(str(piece.node), [])
                coords, _ = glb.sample(piece, dict(zip(piece.targets, active, strict=True)), normals=False)
                chunk.append(coords)
            vertices = np.vstack(chunk)
            ids = targets[name]
            unique, first = np.unique(ids, return_index=True)
            need(np.array_equal(unique, np.arange(len(unique))) and len(vertices) == len(ids),
                 name + " 입술 정점 대응표 오류")
            need(np.linalg.norm(vertices[first[ids]] - vertices, axis=1).max() <= .00005,
                 name + " 표정에서 입술의 분할점이 벌어졌습니다.")
            pts[name] = vertices[first][:, [0, 2, 1]] * [1., -1., 1.]
        if rest_lines is not None and label == "rest":
            rest_lines.update({rule["id"]: midline(rule, pts) for rule in rules})
        result.extend(gaps(rule, pts, label) for rule in rules)
    need({"rest", "open_12", "open_50", "open_100", "return"} <= {r["pose"] for r in result},
         "입술 접촉선을 지정했으나 중립·작은 개구·중간·끝·복귀가 없습니다.")
    return result
