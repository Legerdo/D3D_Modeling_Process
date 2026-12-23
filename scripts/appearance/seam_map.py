"""다른 경계의 대응은 기준 자세에 고정한다. 이후 프레임에서 다시 최근접점을 고르지 않는다."""

from dataclasses import dataclass
import numpy as np

from ..base import need


def chain(seq, closed):
    seq = np.asarray(seq, dtype=int)
    return np.column_stack((seq, np.roll(seq, -1)))[: len(seq) if closed else len(seq) - 1]


@dataclass
class Boundary:
    ids: np.ndarray
    segments: np.ndarray
    t: np.ndarray
    rest: np.ndarray

    @classmethod
    def bind(cls, a, b, ia, ib, closed):
        ids = np.asarray(ia, dtype=int)
        edges = chain(ib, closed)
        need(
            ids.min() >= 0 and edges.min() >= 0 and ids.max() < len(a) and edges.max() < len(b),
            "이음 정점 범위",
        )
        base = b[edges[:, 0]]
        axis = b[edges[:, 1]] - base
        square = (axis**2).sum(axis=1)
        need((square > 1e-16).all(), "기준 이음 선분 붕괴")
        anchors = []
        weights = []
        dist = []
        for v in a[ids]:
            w = np.clip(((v - base) * axis).sum(axis=1) / square, 0, 1)
            q = base + w[:, None] * axis
            d = np.linalg.norm(q - v, axis=1)
            pick = int(d.argmin())
            tied = np.flatnonzero(d <= d[pick] + 1e-9)
            if len(tied) > 1:
                common = set(edges[pick])
                for j in tied:
                    common.intersection_update(edges[j])
                need(
                    common and np.max(np.linalg.norm(q[tied] - q[pick], axis=1)) < 1e-8,
                    "서로 다른 경계 선분의 대응이 모호합니다.",
                )
            anchors.append(edges[pick])
            weights.append(w[pick])
            dist.append(d[pick])
        return cls(ids, np.asarray(anchors), np.asarray(weights)[:, None], np.asarray(dist))

    def check(self, a, b, min_mm, max_mm):
        q = b[self.segments[:, 0]] * (1 - self.t) + b[self.segments[:, 1]] * self.t
        d = np.linalg.norm(q - a[self.ids], axis=1) * 1000
        return dict(
            count=len(d),
            min_mm=float(d.min()),
            max_mm=float(d.max()),
            worst=int(self.ids[d.argmax()]),
            change_mm=float(np.max(abs(d - 1000 * self.rest))),
            passed=bool(d.min() + 1e-6 >= min_mm and d.max() <= max_mm + 1e-6),
        )


def ring(row):
    n = row["count"]
    edges = []
    for r in row["rows"]:
        s = row.get("offset", 0) + r * row.get("stride", n)
        edges.extend(chain(np.arange(s, s + n), row.get("wrap", True)))
    return np.asarray(edges)


def missing_edges(wanted, triangles):
    pairs = (
        triangles
        if triangles.shape[1] == 2
        else np.column_stack((triangles.ravel(), np.roll(triangles, -1, axis=1).ravel()))
    )
    actual = np.sort(pairs, axis=1).astype(np.int64)
    keys = np.sort(wanted, axis=1).astype(np.int64)
    need(len(actual) and len(keys) and keys.min() >= 0, "비어 있거나 잘못된 이음 선분")
    base = max(int(actual.max()), int(keys.max())) + 1
    return int((~np.isin(keys[:, 0] * base + keys[:, 1], actual[:, 0] * base + actual[:, 1])).sum())


def allowed_hits(hits, faces, rule, label, counts):
    """같은 부품쌍의 두 번째 관통은 고정부와 별개다. 양쪽 삼각형 전체가 지정 범위에 있어야 한다."""
    zone = rule.get("allow")
    if not zone:
        return 0
    mask = []
    for tri, name in zip(faces, rule["parts"], strict=True):
        ids = zone[name]
        need(min(ids) >= 0 and max(ids) < counts[name], name + " 고정부 번호 범위 오류")
        mask.append(np.isin(tri, ids).all(axis=1))
    need(
        all(m.any() for m in mask) and not all(m.all() for m in mask),
        "고정부 범위가 비었거나 부품쌍 전체입니다.",
    )
    scope = label if label.startswith("clothing/") else label.split("/")[0]
    if scope not in zone.get("poses", [scope]):
        return 0
    return sum(int(mask[0][i] and mask[1][j]) for i, j in hits)
