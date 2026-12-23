"""한 부품 안의 원본 삼각형·코너와 GLB 분할 정점 사이의 대응. 다른 부품을 붙이지 않는다."""

from dataclasses import dataclass
import numpy as np

from ..base import need
from .glb import angle


def _coordinates(src, output, tolerance):
    """좌표는 후보 선별에만 쓴다. 실제 대응은 세 꼭짓점과 모서리를 함께 대조한다."""
    unique, codes = np.unique(np.ascontiguousarray(src), axis=0, return_inverse=True)
    codes = codes.reshape(-1)
    combined, pointers = np.unique(np.vstack((unique, output)), axis=0, return_inverse=True)
    pointers = pointers.reshape(-1)
    back = np.full(len(combined), -1, dtype=np.int32)
    back[pointers[: len(unique)]] = np.arange(len(unique))
    rest = pointers[len(unique) :]
    missing = np.flatnonzero(back < 0)
    if len(missing):
        try:
            from mathutils.kdtree import KDTree
        except ImportError:
            KDTree = None
        if KDTree is not None:
            tree = KDTree(len(unique))
            for i, v in enumerate(unique):
                tree.insert(v, i)
            tree.balance()
        for i in missing:
            if KDTree is not None:
                choices = tree.find_n(combined[i], 2)
                distances = [(d, j) for _, j, d in choices]
            else:
                values = np.linalg.norm(unique - combined[i], axis=1)
                distances = [(values[j], j) for j in np.argsort(values)[:2]]
            need(distances and distances[0][0] <= tolerance, "대응점 거리 초과")
            need(len(distances) == 1 or distances[1][0] - distances[0][0] > 1e-9, "근접 후보 모호")
            back[i] = distances[0][1]
    return codes, back[rest]


def _canonical(ident, triangles):
    tri = ident[triangles]
    # 시작 코너만 정규화한다. 순환과 반대 방향의 면은 구분해야 한다.
    move = (np.argmin(tri, axis=1)[:, None] + np.arange(3)) % 3
    ordered = np.take_along_axis(tri, move, axis=1)
    rows = np.lexsort(ordered.T[::-1])
    return ordered[rows], (3 * rows[:, None] + move[rows]).ravel()


@dataclass
class Mapping:
    source: np.ndarray
    target: np.ndarray
    origin: np.ndarray
    first: np.ndarray
    worst_mm: float

    def remap(self, values):
        need(len(values) == len(self.origin), "점 대응표 크기 오류")
        return values[self.first]

    def spread(self, values):
        return float(np.linalg.norm(values - values[self.first[self.origin]], axis=1).max() * 1000.0)

    def check_weights(self, original, exported, tolerance=1e-5):
        """같은 정점의 모든 분할본에서 본과 유효 가중치를 대조한다."""
        need(len(original) == len(self.first) and len(exported) == len(self.origin), "웨이트 대응 수 오류")
        error = 0.0
        example = None
        for j, i in enumerate(self.origin):
            a, b = original[i], exported[j]
            diff = max((abs(a.get(bone, 0.0) - b.get(bone, 0.0)) for bone in set(a) | set(b)), default=0.0)
            if diff > error:
                error, example = diff, (int(i), j, a, b)
        need(error <= tolerance, f"분할점 본·가중치 불일치 {error} · {example}")
        return error


def match(
    src, src_tri, exported, exported_tri, tolerance=1e-5, *, src_uv=None, out_uv=None, import_order=False
):
    """원본 면의 코너 순서로 내보낸 정점 번호를 정렬한다. 모호한 면은 임의 선택하지 않는다."""
    need(src_tri.shape == exported_tri.shape and src_tri.shape[1] == 3, "대응할 삼각형 수 불일치")
    # 병합을 끈 재수입에서만 같은 인덱스·면 코너 순서를 우선한다. 좌표가 같은 분할본도 각각 보존한다.
    if (
        import_order
        and len(src) == len(exported)
        and np.array_equal(src_tri, exported_tri)
        and len(np.unique(src_tri)) == len(src)
        and (
            (src_uv is None and out_uv is None)
            or (
                src_uv is not None and out_uv is not None and np.allclose(src_uv, out_uv, rtol=0, atol=1.0e-6)
            )
        )
    ):
        delta = float(np.linalg.norm(src - exported, axis=1).max())
        if delta <= tolerance:
            index = np.arange(len(src))
            return Mapping(src_tri.ravel(), exported_tri.ravel(), index, index, delta * 1000)
    a, b = _coordinates(src, exported, tolerance)
    ka, ia = _canonical(a, src_tri)
    kb, ib = _canonical(b, exported_tri)
    need(np.array_equal(ka, kb), "삼각형 연결 또는 방향 불일치")
    repeats = np.all(ka[1:] == ka[:-1], axis=1)
    if repeats.any():
        # 같은 좌표의 완전 중복 면은 UV의 대응까지 확정될 때만 연결한다.
        need(src_uv is not None and out_uv is not None, "중복 면 대응 모호")

        def ordered(keys, indices, uv):
            codes = np.column_stack((keys, np.round(uv[indices].reshape(-1, 6), 5)))
            order = np.lexsort(codes.T[::-1])
            sorted_codes = codes[order]
            need(
                not np.all(sorted_codes[1:] == sorted_codes[:-1], axis=1).any(), "UV가 같은 중복 면 대응 모호"
            )
            return sorted_codes, indices.reshape(-1, 3)[order].ravel()

        ka, ia = ordered(ka, ia, src_uv)
        kb, ib = ordered(kb, ib, out_uv)
        need(np.array_equal(ka, kb), "중복 면 UV 불일치")
    src_flat = src_tri.ravel()
    target = np.empty_like(src_flat)
    target[ia] = exported_tri.ravel()[ib]
    origin = np.full(len(exported), -1, dtype=int)
    origin[target] = src_flat
    need(
        (origin >= 0).all() and np.array_equal(origin[target], src_flat),
        "다른 원본 점 병합 또는 미사용 분할점",
    )
    first = np.full(len(src), -1, dtype=int)
    first[origin] = np.arange(len(origin))
    need((first >= 0).all(), "원본 정점 대응 누락")
    err = np.linalg.norm(src[origin] - exported, axis=1)
    need(err.max() <= tolerance, "좌표 대응 오차")
    return Mapping(src_flat, target, origin, first, float(err.max() * 1000.0))


def normal_stats(ref, out):
    delta = angle(ref, out)
    return dict(
        corners=len(delta),
        median_deg=float(np.median(delta)),
        p95_deg=float(np.percentile(delta, 95)),
        max_deg=float(delta.max()),
        worst_corner=int(np.argmax(delta)),
    )


def discontinuity(positions, neutral, current):
    """동일 원본 점의 코너만 비교한다. 서로 다른 점의 곡률 변화는 여기에 섞지 않는다."""
    rows = np.argsort(positions, kind="stable")
    ids = positions[rows]
    # 한 정점의 모든 코너 쌍을 본다. 원래부터 날카로운 모서리는 별개로 센다.
    lengths = np.diff(np.r_[0, np.flatnonzero(ids[1:] != ids[:-1]) + 1, len(ids)])
    count = sharp = 0
    largest = worst = None
    for step in range(1, int(lengths.max())):
        same = ids[:-step] == ids[step:]
        a, b = rows[:-step][same], rows[step:][same]
        ok = np.max(np.abs(neutral[a] - neutral[b]), axis=1) < 1e-5
        sharp += int((~ok).sum())
        if ok.any():
            x, y = a[ok], b[ok]
            delta = angle(current[x], current[y])
            j = int(delta.argmax())
            count += len(x)
            if largest is None or delta[j] > largest:
                largest = float(delta[j])
                worst = dict(vertex=int(positions[x[j]]), exported=[int(x[j]), int(y[j])])
    return dict(continuous=count, sharp=sharp, max_deg=largest, worst=worst)
