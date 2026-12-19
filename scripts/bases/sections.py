"""같은 메시의 횡단면을 변형 전후에 추적한다. 얼굴 수·정점 수만으로 평가하지 않는다."""
from collections import defaultdict
from hashlib import sha256

import numpy as np
from scripts.base import need


def unit(v):
    size = np.linalg.norm(v)
    need(size > 1e-9, "영벡터인 관절축")
    return v / size


def topology(faces):
    # 한 변이 반대 방향으로 두 번만 나타나야 한다. 경계·중복·뒤집힘을 함께 찾는다.
    a, b = faces.ravel(), np.roll(faces, -1, axis=1).ravel()
    edges, counts = np.unique(np.sort(np.stack([a, b], axis=1)), axis=0, return_counts=True)
    need(np.all(counts == 2) and np.all(a != b) and
         len(np.unique(np.stack([a, b], axis=1), axis=0)) == len(a), "닫힌 본체의 모서리 연결 오류")
    return sha256(faces.astype("<u4").tobytes()).hexdigest()


def correspondence(native, imported, tolerance=2e-6):
    """GLB의 UV·재질 경계 정점은 원래 정점 하나에 대응한다. 모든 분할본을 추적한다."""
    order = np.argsort(native[:, 2])
    match = np.full(len(imported), -1)
    low, high = [np.searchsorted(native[order, 2], imported[:, 2] + t)
                 for t in (-tolerance, tolerance)]
    for offset in range(int(np.max(high - low))):
        ids = np.flatnonzero((match == -1) & (low + offset < high))
        candidates = order[low[ids] + offset]
        close = np.linalg.norm(native[candidates] - imported[ids], axis=1) < tolerance
        match[ids[close]] = candidates[close]
    need(match.min() >= 0 and len(np.unique(match)) == len(native), "교환본 휴식 정점 대응 실패")
    return match


class OffCenter(ValueError):
    """측정 평면이 목표 관절 외의 표면까지 걸친 경우."""


def section(xyz, faces, center, axis):
    """평면과 닿는 원래 변을 따라 닫힌 경로를 연결한 뒤 관절 중심에서 가장 가까운 고리를 고른다."""
    dist = (xyz - center) @ unit(axis) + 1e-10
    side = dist[faces] > 0
    crossed = (side != np.roll(side, -1, axis=1))
    links = defaultdict(list)
    for f, mask in zip(faces[crossed.any(axis=1)], crossed[crossed.any(axis=1)]):
        pairs = [tuple(sorted((f[i], f[(i + 1) % len(f)]))) for i in np.flatnonzero(mask)]
        for a, b in zip(pairs[::2], pairs[1::2]):
            links[a].append(b)
            links[b].append(a)
    loops = []
    while links:
        now = first = next(iter(links))
        path = []
        while now in links:
            path.append(now)
            a, b = links.pop(now)
            now = a if a in links else b
        need(now == first or first in (a, b), "단면이 열려 있습니다.")
        i, j = np.array(path).T
        w = (dist[i] / (dist[i] - dist[j]))[:, None]
        points = sample(xyz, (i, j, w))
        loops.append((np.linalg.norm(points.mean(0) - center), (i, j, w)))
    need(loops, "관절 단면 누락")
    offset, best = min(loops, key=lambda pair: pair[0])
    points = sample(xyz, best)
    if offset >= np.linalg.norm(points - points.mean(0), axis=1).mean():
        raise OffCenter("단면 중심과 관절축 불일치")
    return best


def sample(xyz, ring):
    i, j, w = ring
    return xyz[i] * (1 - w) + xyz[j] * w


def shape(xyz, ring):
    points = sample(xyz, ring)
    origin = points.mean(axis=0)
    # 실제 단면의 최적 평면에 사영하고 넓이와 최소 폭을 함께 본다.
    basis = np.linalg.svd(points - origin, full_matrices=False)[2][:2]
    x, y = ((points - origin) @ basis.T).T
    area = .5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    angles = np.linspace(0, np.pi, 90, endpoint=False)
    width = np.ptp(np.outer(x, np.cos(angles)) + np.outer(y, np.sin(angles)), axis=0).min()
    need(area > 1e-10 and width > 1e-7, "붕괴한 단면")
    return np.array([area, width])


def measure(xyz, faces, joint, parent, child, frames, thumb_base=False):
    axis = unit(unit(joint - parent) + unit(child - joint))
    # 엄지 뿌리 평면은 손바닥을 포함하기도 한다. 휴식 형상에서만 후보를 정한다.
    for offset in (range(6) if thumb_base else [0]):
        try:
            ring = section(xyz, faces, joint + (child - joint) * offset / 10, axis)
            break
        except OffCenter:
            if not thumb_base or offset == 5:
                raise
    before = shape(xyz, ring)
    after = np.array([shape(frame, ring) for frame in frames])
    ratio = after / before
    movement = np.linalg.norm(sample(frames[-1], ring) - sample(xyz, ring), axis=1).max()
    return {"edges": len(ring[0]), "offset": offset / 10, "area_min": round(float(ratio[:, 0].min()), 4),
            "width_min": round(float(ratio[:, 1].min()), 4), "travel_mm": round(float(movement * 1000), 2)}


def track_band(xyz, faces, joint, parent, child, poses):
    """팔꿈치·무릎 둘레에서 동일한 물질점을 따라 9개 단면의 폭과 구간 부피를 본다."""
    from scripts.model_pipeline.joint_math import band_stats

    axis = unit(unit(joint - parent) + unit(child - joint))
    right = unit(np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))]))
    up = np.cross(axis, right)
    radius = np.sqrt(shape(xyz, section(xyz, faces, joint, axis))[0] / np.pi)
    sections = [[] for _ in range(1 + len(poses))]
    for offset in np.linspace(-1.5, 1.5, 9):
        center = joint + offset * radius * axis
        ring = section(xyz, faces, center, axis)
        rest = sample(xyz, ring)
        angles = np.arctan2((rest - center) @ up, (rest - center) @ right)
        # 모든 고리의 시작 방향과 순서를 휴식 자세에서 맞춘 다음 같은 보간 계수를 사용한다.
        order = np.argsort(angles)
        order = np.r_[order, order[0]]
        arc = np.r_[angles[order[:-1]], angles[order[0]] + 2 * np.pi]
        target = (np.arange(48) * np.pi / 24 - arc[0]) % (2 * np.pi) + arc[0]
        ids = np.searchsorted(arc, target, side="right").clip(1, len(arc) - 1)
        blend = ((target - arc[ids-1]) / np.maximum(arc[ids] - arc[ids-1], 1e-12))[:, None]
        for rows, frame in zip(sections, [xyz, *poses]):
            pts = sample(frame, ring)[order]
            rows.append(pts[ids-1] * (1 - blend) + pts[ids] * blend)
    area, width, volume = band_stats(sections[0])
    after = [band_stats(rows) for rows in sections[1:]]
    return {"area_min": round(float(min((a / area).min() for a, _, _ in after)), 5),
            "width_min": round(float(min((w / width).min() for _, w, _ in after)), 5),
            "volume": [round(float(v / volume), 5) for _, _, v in after]}
