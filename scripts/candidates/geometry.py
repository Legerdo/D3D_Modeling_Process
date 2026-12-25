"""고정한 공통 초안의 실제 모서리와 부위 좌표계에서만 조형한다. 거리는 m 단위다."""

import hashlib
import numpy as np

from ..base import need, finite, vector
from ..deform.metrics import lengths, areas

from .cli import AXES, CURVE_AXES, FACE_AXES, PROFILES


def signature(a):
    a = np.ascontiguousarray(a)
    return hashlib.sha256(str((a.shape, a.dtype.str)).encode() + a.tobytes()).hexdigest()


def recipe(axis, amount, field=None):
    need(axis in AXES + FACE_AXES and finite(amount) and 0 < abs(amount) <= 1, "변형 축과 강도(-1~1, 0 제외) 확인")
    change = dict(axis=axis, amount=amount)
    if axis == "field":
        need(
            isinstance(field, dict) and set(field) == {"center_m", "radius_m", "offset_mm"},
            "국소 이동의 중심, 반경, 변위를 지정하세요.",
        )
        for k in field:
            vector(field[k], 3, k)
        need(min(field["radius_m"]) > 0 and any(field["offset_mm"]), "국소 반경 또는 변위 오류")
        change["field"] = field
    else:
        need(field is None, "field 축에서만 국소 이동을 지정하세요.")
    return change


def alternatives(profile, axes=None):
    need(profile in PROFILES, "조형 유형 오류")
    if axes is None:
        axes = [recipe(k, 0.5) for k in PROFILES[profile]]
    need(isinstance(axes, list) and len(axes) == 2, "두 가지 구조 변형을 지정하세요.")
    for step in axes:
        need(isinstance(step, dict) and set(step) <= {"axis", "amount", "field"}, "구조 변형 형식 오류")
        recipe(step["axis"], step["amount"], step.get("field"))
    need(axes[0] != axes[1], "같은 구조 변형을 두 번 지정했습니다.")
    return [[], [axes[0]], [axes[1]], axes]


def index_mask(n, ids, label):
    need(
        isinstance(ids, list) and all(type(i) is int and 0 <= i < n for i in ids) and len(ids) == len(set(ids)),
        label + " 정점 번호 중복 또는 범위 오류",
    )
    mask = np.zeros(n, dtype=bool)
    mask[ids] = True
    return mask


def frame(up, front):
    z = np.array(vector(up, 3, "위 방향"), float)
    f = np.array(vector(front, 3, "앞 방향"), float)
    x = np.cross(z, f)
    need(np.linalg.norm(x) > 1e-9 and np.linalg.norm(z) > 1e-9, "앞과 위 방향을 서로 다르게 지정하세요.")
    z /= np.linalg.norm(z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], axis=1)


def boundary_weights(edges, inside, fixed, rings=1):
    """영역을 자르는 원래 변의 안쪽 끝과 고정점은 움직이지 않는다."""
    a, b = edges.T
    locked = fixed | ~inside
    locked[a[~inside[b]]] = True
    locked[b[~inside[a]]] = True
    gain = (~locked).astype(float)
    for layer in range(1, rings + 1):
        rim = np.zeros(len(inside), bool)
        rim[a[locked[b]]] = True
        rim[b[locked[a]]] = True
        gain[rim & ~locked] = layer / (rings + 1)
        locked |= rim
    need(np.count_nonzero(gain) >= 3, "보호 경계를 뺀 조형점이 부족합니다. 영역을 넓히세요.")
    return gain


class Region:
    def __init__(self, xyz, edges, mask, fixed, settings, guide=None):
        self.xyz = xyz
        self.edges = edges
        self.frame = frame(settings.get("up", [0, 0, 1]), settings.get("front", [0, -1, 0]))
        self.gain = boundary_weights(edges, mask, fixed, settings.get("rings", 1))
        p = xyz[mask] @ self.frame
        self.center = (p.min(0) + p.max(0)) / 2
        self.span = np.ptp(p, axis=0)
        need(self.span.max() > 1e-8, "부위 크기 소실")
        self.half = np.maximum(self.span / 2, self.span.max() * 0.025)
        self.guide = guide
        self.sections = settings.get("sections")
        self.mask = mask
        a, b = edges[np.all(mask[edges], axis=1)].T
        self.ij = np.r_[a, b], np.r_[b, a]
        self.deg = np.bincount(self.ij[0], minlength=len(xyz))
        self.base = (xyz @ self.frame - self.center) / self.half

    def mean(self, values):
        i, j = self.ij
        sums = np.zeros_like(values)
        np.add.at(sums, i, values[j])
        return np.divide(sums, self.deg[:, None], where=self.deg[:, None] > 0, out=values.copy())

    def direction(self, p, step):
        kind = step["axis"]
        if kind in FACE_AXES:
            from ..form.shape import direction
            return direction(self, p, kind)
        if kind == "field":
            field = step["field"]
            v = (p - field["center_m"]) / field["radius_m"]
            w = np.maximum(0, 1 - np.sum(v * v, axis=1)) ** 3
            return w[:, None] * np.array(field["offset_mm"]) * 0.001
        if kind == "smooth":
            return self.mean(p) - p
        q = (p @ self.frame - self.center) / self.half
        x, y, z = q.T
        d = np.zeros_like(q)
        if kind in ("cheek", "socket"):
            # 볼의 사선만 뒤로 보내고 바깥 폭과 중앙의 입술·턱끝은 보존한다.
            h, r, dx = (-0.46 if kind == "cheek" else -0.05), 0.28, 0.47
            if self.guide:
                eye, mouth = self.guide["eye_z_m"], self.guide["mouth_z_m"]
                h = ((mouth if kind == "cheek" else eye) - self.center[2]) / self.half[2]
                r = 0.42 * abs(eye - mouth) / self.half[2]
                dx = self.guide["iris_dx_m"] / self.half[0]
                x = (p[:, 0] - self.guide["mid_x_m"]) / self.half[0]
            lateral = np.maximum(0, 1 - ((abs(x) - dx) / max(0.12, dx * 0.98)) ** 2)
            vertical = np.maximum(0, 1 - ((z - h) / max(r, 0.06)) ** 2)
            front = np.clip(-y * 1.65, 0, 1)
            d[:, 1] = (lateral * vertical) ** 2 * front**2 * (0.09 if kind == "cheek" else -0.055)
        elif kind in ("width", "depth"):
            axis = 0 if kind == "width" else 1
            d[:, axis] = q[:, axis] * 0.15 * (1.0 - 0.32 * np.clip(z, -1, 1) ** 2)
        elif kind == "taper":
            d[:, :2] = -q[:, :2] * (0.12 * (1 + np.clip(z, -1, 1)))[:, None]
        elif kind == "straighten":
            # 공통 주축 주변의 완만한 중심선만 보정한다. 원래의 단면과 관절 굵기는 유지한다.
            row = self.base[self.mask]
            heights = np.linspace(-1, 1, 13)
            weights = np.exp(-(((heights[:, None] - row[:, 2]) / 0.22) ** 2))
            mid = weights @ row[:, :2] / np.maximum(weights.sum(1, keepdims=True), 1e-12)
            line = np.linspace(mid[0], mid[-1], len(mid))
            for axis in (0, 1):
                d[:, axis] = np.interp(z, heights, (line - mid)[:, axis])
        else:
            raise ValueError("알 수 없는 변형 축 " + str(kind))
        return (d * self.half) @ self.frame.T

    def move(self, p, steps):
        delta = np.zeros_like(p, dtype=float)
        curves = np.zeros_like(delta)
        for step in steps:
            if step["axis"] in CURVE_AXES:
                # 같은 중립 단면 변위를 표정마다 더한다. 표정 차이와 기존 키의 의미를 보존한다.
                curves += step["amount"] * self.direction(self.xyz, step)
            else:
                delta += step["amount"] * self.direction(p, step)
        delta *= self.gain[:, None]
        # 위치 평균은 의도적인 모서리를 깎는다. 변위만 이웃에 조금 분배한다.
        delta = 0.85 * delta + 0.15 * self.mean(delta) * self.gain[:, None]
        if curves.any():
            # 연속 곡선 바깥으로 변위가 퍼지지 않도록 표본 자체에만 경계 가중치를 적용한다.
            delta += curves * self.gain[:, None]
        result = p + delta
        need(
            np.isfinite(result).all() and np.array_equal(result[self.gain == 0], p[self.gain == 0]),
            "보호 경계 이동 또는 유효하지 않은 조형점",
        )
        return result


def _summary(a):
    return [float(q) for q in np.percentile(a, (0, 50, 95, 100))]


def _bends(points, faces, counts, movable):
    # 실제 면 고리의 법선과 공유변만 이용한다. UV나 사용자 지정 음영 법선은 제외한다.
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    other = np.roll(faces, -1)
    other[starts + counts - 1] = faces[starts]
    norm = np.add.reduceat(np.cross(points[faces], points[other]), starts, axis=0)
    size = np.linalg.norm(norm, axis=1)
    norm /= np.maximum(size[:, None], 1e-20)
    a, b = np.minimum(faces, other), np.maximum(faces, other)
    keys = a.astype(np.int64) * len(points) + b
    order = np.argsort(keys)
    ids = np.repeat(np.arange(len(counts)), counts)[order]
    pair = (np.diff(keys[order]) == 0) & (movable[a[order[:-1]]] | movable[b[order[:-1]]])
    cos = (norm[ids[:-1][pair]] * norm[ids[1:][pair]]).sum(1)
    turns = np.degrees(np.arccos(np.clip(cos, -1, 1)))
    return norm, turns


def measure(region, after, triangles, faces, counts):
    before = region.xyz
    active = region.gain > 0
    edges = region.edges[active[region.edges].any(1)]
    tri = triangles[active[triangles].any(1)]
    el, ar = lengths(before, edges), areas(before, tri)
    need(len(el) and len(ar) and el.min() > 1e-10 and ar.min() > 1e-15, "초안에 붕괴된 변이나 면이 있습니다.")
    stretch, ratio = lengths(after, edges) / el, areas(after, tri) / ar
    a, old = _bends(before, faces, counts, active)
    b, turns = _bends(after, faces, counts, active)
    touched = np.logical_or.reduceat(active[faces], np.r_[0, np.cumsum(counts)[:-1]])
    flips = int(np.sum(((a * b).sum(1) <= 0) & touched))
    changes = np.linalg.norm(after - before, axis=1) * 1000
    rough = np.linalg.norm(after - region.mean(after), axis=1)
    prior = np.linalg.norm(before - region.mean(before), axis=1)
    return dict(
        edges=len(el),
        edge_ratio=_summary(stretch),
        area_ratio=_summary(ratio),
        turn_deg=_summary(turns) if len(turns) else None,
        turn_change_deg=_summary(abs(turns - old)) if len(turns) else None,
        rough_change_mm=_summary(((rough - prior) * 1000)[active]),
        flipped=flips,
        max_mm=float(changes.max()),
        moved=int((changes > 1e-6).sum()),
        valid=bool(not flips and stretch.min() > 1e-6 and ratio.min() > 1e-6),
    )
