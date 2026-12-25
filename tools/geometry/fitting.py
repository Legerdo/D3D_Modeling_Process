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


def outline_pairs(projected, faces, reference, *, max_distance_px, blur_px=2., backend="auto"):
    """같은 구도의 경계에서 실제 가시 정점과 양방향 법선 변위를 구한다."""
    use_fit()
    from scipy.ndimage import binary_erosion, gaussian_filter
    from scipy.spatial import cKDTree

    ref = np.asarray(reference)
    need(ref.ndim == 2 and ref.dtype.kind == "b" and ref.any(), "참거짓 전경이 필요합니다.")
    need(finite(max_distance_px) and max_distance_px > 0 and finite(blur_px) and blur_px > 0,
         "대응 거리와 방향 표본의 폭은 양수입니다.")
    h, w = ref.shape
    f = triangulate(faces)
    _, ids, coeff = raster(projected, f, w, h, backend=backend)
    vis = ids >= 0

    def border(mask):
        y, x = np.where(mask & ~binary_erosion(mask))
        valid = (x > 0) & (y > 0) & (x < w - 1) & (y < h - 1)
        need(valid.any(), "화면 안에 보이는 경계가 없습니다.")
        return np.column_stack((x[valid], y[valid]))

    source = border(vis)
    target = border(ref)
    _, first = cKDTree(target).query(source)
    _, second = cKDTree(source).query(target)
    src = np.concatenate((source, source[second]))
    dst = np.concatenate((target[first], target))
    x, y = src.T
    # 픽셀 격자의 계단을 완화한다. 겹침 때문에 기울기를 판독할 수 없는 표본은 버린다.
    sy, sx = np.gradient(-gaussian_filter(vis.astype(float), min(blur_px, max(h, w))))
    vec = np.column_stack((sx[y, x], sy[y, x]))
    length = np.linalg.norm(vec, axis=1)
    valid = (length > 1.e-8) & (np.linalg.norm(dst - src, axis=1) <= max_distance_px)
    need(valid.any(), "제한 거리 안에 유효한 짝이 없습니다.")
    normal = vec[valid] / length[valid, None]
    signed = np.einsum("ij,ij->i", (dst - src)[valid], normal)
    return f[ids[y[valid], x[valid]]], weights(coeff[y[valid], x[valid]]), normal, signed


def outline_system(pairs, fields, screen):
    """윤곽 대응에서 공통 제어값의 희소 선형식 A, b를 만든다. 가시성은 매 회 다시 계산한다."""
    use_fit()
    from scipy.sparse import csr_matrix

    idx, weight, normal, distance = (np.asarray(v) for v in pairs)
    axes = np.asarray(screen, float)
    n = len(idx)
    need(
        n > 0
        and idx.shape == weight.shape == (n, 3)
        and idx.dtype.kind in "iu"
        and idx.min() >= 0
        and normal.shape == (n, 2)
        and distance.shape == (n,)
        and len(fields) > 0
        and axes.shape == (2, len(fields)),
        "실제 윤곽 표본과 투영 축의 차원을 확인하세요.",
    )
    need(
        all(np.isfinite(v).all() for v in (weight, normal, distance, axes))
        and np.allclose(weight.sum(axis=1), 1., atol=1.e-5),
        "가중치 합계 또는 유한한 계수 확인",
    )
    basis = [csr_matrix(field) for field in fields]
    vertex_count, controls = basis[0].shape
    need(
        vertex_count > idx.max()
        and controls > 0
        and all(f.shape == (vertex_count, controls) and np.isfinite(f.data).all() for f in basis),
        "모든 축에 동일한 정점과 제어 열이 필요합니다.",
    )
    # 각 정점의 변위를 가시 삼각형에서 보간한 다음 화면의 경계 법선으로 분해한다.
    sample = csr_matrix(
        (weight.ravel(), (np.arange(n).repeat(3), idx.ravel())), shape=(n, vertex_count)
    )
    coefficients = normal @ axes
    jac = csr_matrix((n, controls))
    for i, field in enumerate(basis):
        if np.any(coefficients[:, i]):
            jac += (sample @ field).multiply(coefficients[:, i, None])
    return jac.tocsr(), distance.copy()


def closed_quad_bands(faces):
    """겹치지 않는 두 경계 고리를 갖는 사각형 띠들을 인덱스로 찾는다."""
    src = np.asarray(faces)
    need(src.ndim == 2 and src.shape[1] == 4 and src.dtype.kind in "iu", "사각면 정점 번호가 필요합니다.")
    links = {}
    for face in src.tolist():
        need(min(face) >= 0 and len(set(face)) == 4, "사각형에 유효한 점 네 개가 필요합니다.")
        for index in range(4):
            a, b, c, d = face[index:] + face[:index]
            if a > b:
                a, b, d, c = b, a, c, d
            links.setdefault((a, b), []).append((d, c))

    seen = set()
    result = []
    for start in sorted(links):
        if start in seen:
            continue
        # 열린 띠의 중간이나 갈림길에서 시작해도 같은 성분을 여러 번 탐색하지 않는다.
        pending = [start]
        component = set()
        while pending:
            edge = pending.pop()
            if edge in component:
                continue
            component.add(edge)
            pending.extend(tuple(sorted(other)) for other in links[edge])
        seen.update(component)
        if len(component) < 4 or any(len(links[e]) != 2 for e in component):
            continue
        if len({vertex for e in component for vertex in e}) != 2 * len(component):
            continue
        chain = [start]
        previous = None
        edge = start
        for _ in range(len(component)):
            choices = [pair for pair in links[edge] if tuple(sorted(pair)) != previous]
            if not choices:
                break
            pair = min(choices)
            if chain[-1] != edge:
                pair = pair[::-1]
            previous, edge = edge, tuple(sorted(pair))
            chain.append(pair)
            if edge == start:
                break
        if len(chain) == len(component) + 1 and chain[-1] == start:
            result.append(np.asarray(chain[:-1], dtype=src.dtype).T.copy())
    return result


def refine_quads(values, faces, strength=1.):
    """추가 외피를 한 번 분할한다. 좌표와 같은 행의 연속 속성도 같은 비율로 보간한다."""
    data = np.asarray(values, float)
    src = np.asarray(faces)
    need(finite(strength) and 0 <= strength <= 1, "분할 강도는 0~1이어야 합니다.")
    need(data.ndim == 2 and data.shape[1] > 0 and np.isfinite(data).all(), "정점 속성 오류")
    need(
        src.ndim == 2 and src.shape[1] == 4 and src.size and src.dtype.kind in "iu"
        and src.min() >= 0 and src.max() < len(data)
        and (np.diff(np.sort(src, axis=1), axis=1) > 0).all(),
        "네 점이 다른 사각형이 필요합니다.",
    )
    f = src.astype(np.intp, copy=False)
    oriented = np.stack((f, np.roll(f, -1, axis=1)), axis=2).reshape(-1, 2)
    edges, ids, counts = np.unique(np.sort(oriented, axis=1), return_inverse=True, return_counts=True, axis=0)
    ids = ids.reshape(-1)
    need(counts.max() <= 2 and len(np.unique(oriented, axis=0)) == len(oriented), "면의 연결과 방향 오류")
    center = data[f].mean(axis=1)
    midpoint = data[edges].mean(axis=1)
    split = midpoint.copy()
    start = data.copy()
    if strength:
        # 두 면이 만나는 변만 양 면 중심과 끝점을 함께 쓴다.
        interior = counts == 2
        total = np.zeros_like(split)
        np.add.at(total, ids, np.repeat(center, 4, axis=0))
        split[interior] += strength * (.25 * total[interior] - .5 * midpoint[interior])
        # 내부 정점의 새 값은 (인접 면 평균 + 2 × 변 중점 평균 + (n−3) × 원래 값) / n 이다.
        neighbors = np.zeros_like(data)
        np.add.at(neighbors, f.ravel(), np.repeat(center, 4, axis=0))
        for side in edges.T:
            np.add.at(neighbors, side, 2 * midpoint)
        degree = np.bincount(edges.ravel(), minlength=len(data))
        movable = degree >= 3
        movable[edges[~interior].ravel()] = False
        n = degree[movable, None]
        start[movable] += strength * (neighbors[movable] / n - 3 * data[movable]) / n
    side = ids.reshape(f.shape) + len(start)
    middle = np.broadcast_to((len(start) + len(edges) + np.arange(len(f)))[:, None], f.shape)
    child = np.stack((f, side, middle, np.roll(side, 1, axis=1)), axis=2).reshape(-1, 4)
    return np.vstack((start, split, center)), child
