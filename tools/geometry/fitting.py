"""재사용 가능한 곡면 보간. 형상·구역·강도는 호출자가 결정한다. 원본 배열을 수정하지 않는다."""

from scripts.base import finite, need
from .projection import np, raster, triangulate
from ..toolchain import use_fit


def step(values, start, end):
    need(finite(start) and finite(end) and start != end, "구간 양 끝을 구분하세요.")
    t = np.clip((np.asarray(values, dtype=float) - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def band(values, a, b, c, d):
    need(a < b <= c < d, "구역의 순서 오류")
    return step(values, a, b) * step(values, d, c)


def curve(values, table):
    """한 열 이상의 단면 치수를 단조 3차 보간한다. 사용 범위 밖은 끝값으로 고정한다."""
    use_fit()
    from scipy.interpolate import PchipInterpolator

    data = np.asarray(table, float)
    need(
        data.ndim == 2
        and data.shape[1] >= 2
        and len(data) >= 2
        and np.isfinite(data).all()
        and np.all(np.diff(data[:, 0]) > 0),
        "오름차순 좌표와 치수 표가 필요합니다.",
    )
    sample = PchipInterpolator(data[:, 0], data[:, 1:], axis=0)
    result = sample(np.clip(values, data[0, 0], data[-1, 0]))
    return result[..., 0] if data.shape[1] == 2 else result


def weights(uv):
    return np.concatenate([1 - uv.sum(axis=-1, keepdims=True), uv], axis=-1)


def interpolate(field, faces, ids, uv, *, background=0.0):
    """보이는 삼각형에서 색·법선 등 정점 속성을 픽셀별로 보간한다. 배경 ID -1은 제외한다."""
    f = triangulate(faces)
    values = np.asarray(field, dtype=float)
    need(
        values.ndim in (1, 2)
        and f.min() >= 0
        and f.max() < len(values)
        and uv.shape == ids.shape + (2,)
        and ids.dtype.kind == "i"
        and ids.min() >= -1
        and ids.max() < len(f),
        "속성 또는 투영 대응 오류",
    )
    valid = ids >= 0
    out = np.full(ids.shape + values.shape[1:], background, dtype=float)
    samples = values[f[ids[valid]]]
    out[valid] = np.einsum("ij,ij...->i...", weights(uv[valid]), samples)
    return out


def fair_depth(points, faces, camera, movable, *, strength, step_px=2, max_shift_mm, backend="auto"):
    """이웃 깊이의 2차 차이를 완화하는 변위 초안. 화면 평면·고정점·후면은 그대로 둔다."""
    use_fit()
    from scipy.sparse import csr_matrix, diags, vstack
    from scipy.sparse.linalg import spsolve

    p = np.asarray(points, float)
    tri = triangulate(faces)
    gain = np.asarray(movable, float)
    need(
        gain.shape == (len(p),) and np.isfinite(gain).all() and ((gain >= 0) & (gain <= 1)).all(),
        "원형의 꼭짓점마다 0~1 가중치가 필요합니다.",
    )
    need(
        finite(strength)
        and strength > 0
        and finite(max_shift_mm)
        and max_shift_mm > 0
        and type(step_px) is int
        and 0 < step_px < min(camera.height, camera.width) / 2,
        "곡면 보정 설정 확인",
    )
    xy = camera.project(p)
    depth, ids, uv = raster(xy, tri, camera.width, camera.height, backend=backend)
    seen = np.flatnonzero(ids.ravel() >= 0)
    need(len(seen), "조형 구역에 보이는 삼각형이 없습니다.")
    nodes = tri[ids.ravel()[seen]]
    eligible = (gain[nodes] > 0).all(1)
    seen, nodes = seen[eligible], nodes[eligible]
    need(len(seen), "고정점 밖의 가시 삼각형이 없습니다.")
    alpha = np.zeros(ids.size)
    alpha[seen] = gain[nodes].min(1)
    selected = np.unique(nodes)
    matrix = csr_matrix(
        (
            weights(uv.reshape(-1, 2)[seen]).astype(float).ravel(),
            (seen.repeat(3), np.searchsorted(selected, nodes).ravel()),
        ),
        shape=(ids.size, len(selected)),
    )
    grid = np.arange(ids.size).reshape(ids.shape)
    k = step_px
    core = grid[k:-k, k:-k].ravel()
    reg = []
    rhs = []
    z = depth.astype(float).ravel() * camera.scale
    for dx, dy in ((k, 0), (0, k), (k, k), (k, -k)):
        step = dy * camera.width + dx
        # 세 점 사이의 중간 픽셀에 배경이나 고정 경계가 있으면 그 표본은 빼고 계산한다.
        scores = alpha[core].copy()
        for n in range(1, k + 1):
            hop = step // k * n
            scores = np.minimum(scores, np.minimum(alpha[core - hop], alpha[core + hop]))
        c = core[scores > 0]
        if not len(c):
            continue
        coeff = scores[scores > 0] / (dx * dx + dy * dy)
        reg.append(diags(coeff) @ (matrix[c - step] + matrix[c + step] - 2 * matrix[c]))
        rhs.append(coeff * (2 * z[c] - z[c - step] - z[c + step]))
    need(reg, "보호 경계를 벗어나지 않는 이웃 표본이 부족합니다.")
    r = vstack(reg)
    d = np.concatenate(rhs)
    delta = (
        spsolve(strength * (r.T @ r) + diags(1.0 / gain[selected] ** 2), strength * (r.T @ d)) / camera.scale
    )
    need(np.isfinite(delta).all(), "곡면 보정 해를 계산할 수 없습니다.")
    delta = np.clip(delta, -max_shift_mm * 0.001, max_shift_mm * 0.001)
    result = p.copy()
    result[selected] += delta[:, None] * camera.axes[2]
    touched = tri[(gain[tri] > 0).any(1)]

    def area(q):
        a, b, c = q[touched].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    need(((area(p) * area(result)).sum(1) > 0).all(), "곡면 보정으로 면이 뒤집히거나 붕괴했습니다.")
    return result
