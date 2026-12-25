"""높이별 단면. Blender 월드에서 X는 가로, -Y는 앞, Z는 위다. 정점 순서를 바꾸지 않는다."""

import numpy as np

from scripts.base import need


def interpolate(levels, values, sample):
    """양 끝에서 접선이 수평인 구간별 3차 보간. 극점에서 기울기를 꺾거나 값을 과장하지 않는다."""
    x, y, z = (np.asarray(v, dtype=float) for v in (levels, values, sample))
    need(x.ndim == y.ndim == 1 and len(x) >= 2 and y.shape == x.shape
         and all(np.isfinite(a).all() for a in (x, y, z)), "단면 보간의 표본과 값 확인")
    h = np.diff(x)
    need((h > 0).all(), "단면 높이는 아래에서 위로 중복 없이 지정하세요.")
    slope = np.diff(y) / h
    tangent = np.zeros_like(x)
    a, b = slope[:-1], slope[1:]
    # 같은 부호일 때만 양쪽 할선의 조화 평균으로 한 접선을 공유한다.
    np.divide(2 * a * b, a + b, out=tangent[1:-1], where=(a * b > 0))
    i = np.clip(np.searchsorted(x, z) - 1, 0, len(x) - 2)
    t = np.clip((z - x[i]) / h[i], 0., 1.)
    blend = t * t * (3 - 2 * t)
    # 끝단의 작은 반올림 잔여도 실제 변위로 남기지 않는다.
    return ((1.-blend)*y[i] + blend*y[i+1]
            + h[i]*t*(1.-t) * ((1.-t) * tangent[i] - t * tangent[i+1]))


def loft_guides(rows, heights, count=48):
    """[높이, 반폭, 앞 깊이, 최대폭 깊이, 뒤 깊이, 앞면 전환]을 폐곡선 표본으로 반환한다.

    앞·옆·후면의 접선이 맞닿는 사분면을 연결한다. 출력은 새 위상을 강제하지 않는 참조 고리다.
    """
    table = np.asarray(rows, float)
    levels = np.asarray(heights, float)
    need(table.ndim == 2 and table.shape[1] == 6 and len(table) >= 2
         and np.isfinite(table).all() and levels.ndim == 1 and len(levels)
         and (np.diff(levels) > 0).all() and levels[0] >= table[0, 0] and levels[-1] <= table[-1, 0]
         and type(count) is int and count >= 8 and count % 4 == 0, "단면 배열과 표본 수 확인")
    need((table[:, 1] > 0).all() and (table[:, 2] > table[:, 3]).all()
         and (table[:, 3] > table[:, 4]).all() and ((table[:, 5] > 0) & (table[:, 5] < 1)).all(),
         "단면 폭·앞뒤 깊이 순서와 전환 비율 확인")
    w, f, side, back, turn = [interpolate(table[:, 0], c, levels)[:, None] for c in table.T[1:]]
    need((f > side).all() and (side > back).all(), "보간한 단면의 앞뒤 순서가 뒤집혔습니다.")
    theta = np.arange(count) * (2 * np.pi / count)
    u, v = np.sin(theta), np.cos(theta)
    # 중심과 옆면은 접선을 지키고 그 사이에서만 앞면의 깊이 배분을 바꾼다.
    curve = v + (turn - .5) * v * (1. - v * v)
    depth = side + np.where(v > 0., (f-side) * curve, (side-back) * v)
    return np.stack((w*u, -depth, np.broadcast_to(levels[:, None], depth.shape)), axis=-1)


# 정규화한 높이, 전환 중심, 옆볼 전진량, 입 주위 후퇴량. 전체 두상 비율이나 합격선은 제공하지 않는다.
DEFAULT_SECTIONS = (
    (-.44, .78, .0, .0),
    (-.24, .82, .038, .022),
    (-.07, .90, .072, .046),
    (.10, .94, .075, .034),
    (.26, .98, .036, .0),
    (.46, 1., .0, .0),
)


def section_table(rows):
    need(isinstance(rows, (list, tuple)) and 3 <= len(rows) <= 32, "조형 단면은 3~32개입니다.")
    from scripts.base import finite
    need(all(isinstance(row, (list, tuple)) and len(row) == 4 and all(map(finite, row)) for row in rows),
         "단면마다 높이·전환·옆볼·입 주변 수치가 필요합니다.")
    a = np.asarray(rows, float)
    need((np.diff(a[:, 0]) > 0).all() and -.5 <= a[0, 0] < 0 < a[-1, 0] <= .6
         and ((a[:, 1] >= .55) & (a[:, 1] <= 1.2)).all() and np.max(abs(a[:, 2:])) <= .2
         and not a[[0, -1], 2:].any(), "높이 순서·앞면 전환·강도와 양 끝 영변위 확인")
    return a


def curve_shift(rows, x, z, forward, axis):
    """가로·높이 모두 연속인 깊이 변위. 중심, 상안면, 턱끝, 뒷면으로 새지 않게 한다."""
    levels, turn, cheek, seat = section_table(rows).T

    def ease(t):
        t = np.clip(t, 0., 1.)
        return t*t*(3. - 2.*t)

    u = abs(x)
    pivot = interpolate(levels, turn, z)
    if axis == "cheek_curve":
        # 입 중앙과 최대 폭을 남기고, 앞볼이 옆으로 도는 깊이만 채운다.
        depth = -interpolate(levels, cheek, z)
        depth *= ease((u - .27) / (pivot - .27)) * ease((1.48 - u) / (1.48 - pivot))
    else:
        need(axis == "lip_support", "등록하지 않은 단면 축")
        depth = interpolate(levels, seat, z) * (1 - ease(u / pivot))
    return depth * ease((forward - .08) / .48)
