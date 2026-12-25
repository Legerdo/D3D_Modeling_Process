"""부분 조형용 수치 보조. 입력은 같은 로컬 좌표계, 길이는 m. 원래 메시와 리그에 쓰지 않는다."""

import numpy as np

from scripts.base import finite, need


def _unit(values, length, title):
    a = np.asarray(values, dtype=float)
    norm = np.linalg.norm(a)
    need(a.shape == (length,) and np.isfinite(norm) and norm > 1.e-12, title + " 단위 방향 확인")
    return a/norm


def project_delta(basis, reference, pairs, taper, regularization, *, weights=None):
    """명시한 [받는 점, 참조 점]에서만 변위를 맞춘다. 기저는 대상 위상에 이미 정의된 축이다."""
    fields, source, gain = (np.asarray(x, dtype=float) for x in (basis, reference, taper))
    ids = np.asarray(pairs)
    need(fields.ndim == 3 and fields.shape[2] == 3 and len(fields) and source.ndim == 2 and source.shape[1] == 3
         and gain.shape == (fields.shape[1],) and all(np.isfinite(x).all() for x in (fields, source, gain))
         and ((gain >= 0) & (gain <= 1)).all(), "변형 기저·참조 변위·접합 감쇠 확인")
    need(ids.ndim == 2 and ids.shape[1] == 2 and ids.dtype.kind in "iu" and len(ids) >= 3
         and np.min(ids) >= 0 and np.max(ids[:, 0]) < len(gain) and np.max(ids[:, 1]) < len(source)
         and all(len(np.unique(col)) == len(ids) for col in ids.T), "일대일 대응점 번호·중복 확인")
    need(finite(regularization) and regularization > 0., "규제 계수는 양수여야 합니다.")
    a, b = ids.T
    scale = np.ones(len(a)) if weights is None else np.asarray(weights, float)
    need(scale.shape == a.shape and np.isfinite(scale).all() and (scale >= 0).all()
         and np.count_nonzero((gain[a] > 0) & (scale > 0)) >= 3, "유효한 대응점 부족")
    # 기저 크기와 단위를 바꿔도 규제의 상대 강도가 유지되게 한다.
    safe = fields * gain[None, :, None]
    design = safe[:, a].reshape(len(fields), -1).T
    w = np.repeat(np.sqrt(scale/scale.max()), 3)
    matrix = w[:, None] * design
    norms = np.linalg.norm(matrix, axis=0)
    need(np.all(norms > 1.e-12), "등록 범위에서 관찰할 수 없는 변형 축")
    penalized = np.vstack((matrix/norms, np.sqrt(regularization)*np.eye(len(fields))))
    rhs = np.r_[w * source[b].ravel(), np.zeros(len(fields))]
    coeff = np.linalg.lstsq(penalized, rhs, rcond=None)[0] / norms
    result = np.einsum("k,kij->ij", coeff, safe)
    error = np.linalg.norm(result[a]-source[b], axis=1) * 1000
    need(np.isfinite(error).all() and np.isfinite(result).all() and not result[gain == 0].any(),
         "변형 전사 중 고정점 또는 수치 오류")
    return result, dict(coefficients=coeff.tolist(), residual_mm=error.tolist(),
                        rms_mm=float(np.sqrt(np.average(error**2, weights=scale))))


def close_strip(upper, lower, up, eligible, *, limit_mm, lateral_mm, rest_tolerance_mm=0.):
    """작업자가 닫힘을 지정한 표본에만 작은 양의 간격을 줄인다. 약식 개구와 이미 닫힌 곳은 그대로 둔다."""
    a, b = np.asarray(upper, float), np.asarray(lower, float)
    active = np.asarray(eligible)
    need(a.ndim == 2 and a.shape == b.shape and a.shape[1] == 3 and len(a) >= 3
         and np.isfinite(a).all() and np.isfinite(b).all() and active.dtype == bool
         and active.shape == (len(a),), "입술 띠의 대응과 의도된 닫힘 표식 확인")
    need(all(finite(v) for v in (limit_mm, lateral_mm, rest_tolerance_mm))
         and 0 <= rest_tolerance_mm < limit_mm and lateral_mm >= 0, "닫힘 보조의 범위 확인")
    direction = _unit(up, 3, "입술")
    heights = (a - b) @ direction
    sideways = np.linalg.norm(a - b - heights[:, None]*direction, axis=1)
    # 순서를 잘못 찍은 먼 표본을 가까운 표본으로 대체하지 않는다.
    use = active & (heights*1000 > rest_tolerance_mm) & (heights*1000 <= limit_mm) & (sideways*1000 <= lateral_mm)
    shift = .5 * (np.where(use, heights, 0.)[:, None] * direction)
    return a - shift, b + shift, np.flatnonzero(use).tolist()


def twist_samples(rotation, axis, fractions):
    """부모와 같은 좌표계의 단위 쿼터니언(w,x,y,z). 공통 스윙에 각 위치까지의 누적 비틀림을 더한다."""
    q = _unit(rotation, 4, "회전")
    d = _unit(axis, 3, "뼈")
    samples = np.asarray(fractions, float)
    need(samples.ndim == 1 and len(samples) and np.isfinite(samples).all()
         and np.all((0 <= samples) & (samples <= 1)) and np.all(np.diff(samples) > 0),
         "보조 위치를 0~1의 오름차순으로 지정하세요.")
    if q[0] < 0 or (q[0] == 0 and q[1:] @ d < 0):
        q = -q
    factor = np.array([q[0], q[1:] @ d])
    need(np.linalg.norm(factor) > 1.e-8, "180도 스윙 부근에서 비틀림을 분리할 수 없습니다.")
    half = np.arctan2(factor[1], factor[0])
    # q * inverse(twist) * twist(t). 아래 값은 각 본에 더할 증분 회전이 아니다.
    phi = half * (samples - 1.)
    vec = np.sin(phi)[:, None] * d
    w = np.cos(phi)
    return np.column_stack((q[0]*w - vec @ q[1:], q[0]*vec + w[:, None]*q[1:] + np.cross(q[1:], vec)))
