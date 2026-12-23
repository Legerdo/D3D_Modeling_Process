"""공간 회전·이동에 불변인 표면 변형과 실제 길이를 함께 기록한다."""
import numpy as np
from ..base import need


def lengths(points, edges):
    a, b = edges.T
    return np.linalg.norm(points[a] - points[b], axis=1)


def areas(points, triangles):
    a, b, c = triangles.T
    return .5 * np.linalg.norm(np.cross(points[b] - points[a], points[c] - points[a]), axis=1)


def neighborhood(edges, triangles, ring=None):
    """기준 단면을 지나가는 선 전체를 고른다. 계산용 대각선을 추가하지 않는다."""
    if ring is not None:
        edges = edges[np.isin(edges, ring).any(axis=1)]
        triangles = triangles[np.isin(triangles, ring).any(axis=1)]
    need(len(edges) and len(triangles), "검사할 표면이 없습니다.")
    ids = np.unique(np.r_[edges.ravel(), triangles.ravel()])
    return ids, np.searchsorted(ids, edges), np.searchsorted(ids, triangles)


def extent(r):
    return [round(float(x), 6) for x in np.quantile(r, [0, .01, .99, 1])]


class Area:
    def __init__(self, mesh, ids, edges, triangles, xyz):
        self.mesh, self.ids = mesh, ids
        self.edges, self.triangles = edges, triangles
        self.rest = xyz
        self.length = lengths(xyz, edges)
        self.area = areas(xyz, triangles)
        need(np.isfinite(xyz).all() and self.length.min() > 1e-9 and self.area.min() > 1e-14,
             mesh + " 중립 자세에서 길이나 면적이 없는 요소를 확인하세요.")

    def measure(self, points, rules):
        need(points.shape == self.rest.shape and np.isfinite(points).all(), self.mesh + " 정점 변경")
        size = lengths(points, self.edges)
        ratio = size / self.length
        area = areas(points, self.triangles) / self.area
        delta = (size - self.length) * 1000.
        small, big = rules["length_ratio"]
        lo, hi = rules["area_ratio"]
        eligible = ((self.length * 1000 >= rules["min_length_mm"]) &
                    (np.abs(delta) >= rules["min_change_mm"]))
        deformed = ((ratio < small) | (ratio > big)) & eligible
        stretched = int(np.count_nonzero((ratio > big) & eligible))
        # 가장 짧은 선 하나가 순위를 좌우하지 않게 절대 변화도 집계한다.
        alarming = (area < lo) | (area > hi)
        severity = np.maximum(ratio / big, small / np.maximum(ratio, 1e-10))
        index = int(np.argmax(np.where(deformed, severity, 0.))) if deformed.any() else int(np.argmax(np.abs(delta)))
        def sample(i):
            return [*self.ids[self.edges[i]].tolist(), round(float(self.length[i] * 1000), 6),
                    round(float(size[i] * 1000), 6)]
        return {"mesh": self.mesh, "edges": len(size), "triangles": len(area),
                "length": extent(ratio), "area": extent(area),
                "max_change_mm": round(float(abs(delta).max()), 6),
                "stretch": stretched, "compression": int(deformed.sum()) - stretched,
                "area_alerts": int(alarming.sum()),
                "collapsed": bool(size.min() <= 1e-9 or area.min() < 1e-6),
                "high": sample(ratio.argmax()), "low": sample(ratio.argmin()),
                "focus": sample(index), "severity": round(max(float(severity[deformed].max(initial=0)),
                    float((area / hi).max()), float((lo / np.maximum(area, 1e-10)).max())), 5)}

    def drawing(self, points, row, max_edges=240):
        """같은 정점의 두 자세를 같은 배율로 볼 수 있도록 관심 선 주변만 남긴다."""
        g = self.edges
        order = np.searchsorted(self.ids, row["focus"][:2])
        center = self.rest[order].mean(axis=0)
        mids = self.rest[g].mean(axis=1)
        sel = np.argsort(np.linalg.norm(mids - center, axis=1), kind="stable")[:max_edges]
        focus = int(np.flatnonzero((g == order).all(axis=1))[0])
        subset = np.unique(np.r_[sel, focus])
        ix = np.unique(g[subset])
        edge = np.searchsorted(ix, g[subset])
        return {"edges": edge.tolist(), "focus": int(np.searchsorted(subset, focus)),
                "rest": (self.rest[ix] * 1000.).round(4).tolist(),
                "pose": (points[ix] * 1000.).round(4).tolist(),
                "ratios": (lengths(points, g[subset]) / self.length[subset]).round(5).tolist()}


def assess_pair(points, neutral, indices, weight, config):
    delta = np.linalg.norm(points - neutral, axis=1) * 1000.
    i = int(delta.argmax())
    mm, weight = float(delta[i]), float(weight)
    return {"vertices": len(indices), "vertex": int(indices[i]), "mm": mm, "weight": weight,
            "passed": mm <= config["side_tolerance_mm"] and weight <= config["side_weight_max"]}
