"""브라우저나 Blender 없이 등록 직교 카메라로 삼각형을 투영한다. 좌표는 Blender 월드 m."""

from dataclasses import dataclass
import ctypes
import math

from scripts.base import need, finite, vector
from scripts.environment import use_library

use_library()
import numpy as np


def triangulate(faces):
    f = np.asarray(faces)
    need(
        f.ndim == 2 and f.shape[1] in (3, 4) and f.dtype.kind in "iu" and len(f),
        "삼각 또는 사각 면의 정수 배열이 필요합니다.",
    )
    return f if f.shape[1] == 3 else np.vstack([f[:, [0, 1, 2]], f[:, [2, 3, 0]]])


def normals(points, faces):
    p, f = np.asarray(points, float), np.asarray(faces)
    _geometry(p, triangulate(f))
    n = np.zeros_like(p)
    c = (
        np.cross(p[f[:, 2]] - p[f[:, 0]], p[f[:, 3]] - p[f[:, 1]])
        if f.shape[1] == 4
        else (np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]))
    )
    for col in f.T:
        np.add.at(n, col, c)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1.0e-14)


def _geometry(p, f):
    need(
        p.ndim == 2
        and p.shape[1] == 3
        and 3 <= len(p) < 2**31
        and len(f) < 2**31
        and np.isfinite(p).all()
        and np.max(abs(p)) < 1.0e30,
        "좌표의 형식·범위 오류",
    )
    need(f.min() >= 0 and f.max() < len(p), "삼각형 정점 번호 오류")


def _numpy(p, f, cull, z, ids, uv):
    h, w = z.shape
    for i, row in enumerate(f):
        q = p[row]
        a, b, c = q
        bx, by = b[:2] - a[:2]
        cx, cy = c[:2] - a[:2]
        det = bx * cy - by * cx
        if abs(det) < 1.0e-11 or cull * det > 0:
            continue
        left, top = np.ceil(q[:, :2].min(0) - 0.5)
        right, bottom = np.floor(q[:, :2].max(0) - 0.5)
        x0, y0, x1, y1 = max(0, int(left)), max(0, int(top)), min(w - 1, int(right)), min(h - 1, int(bottom))
        if x1 < x0 or y1 < y0:
            continue
        x = np.arange(x0, x1 + 1) + 0.5 - a[0]
        for first in range(y0, y1 + 1, 64):
            stop = min(y1 + 1, first + 64)
            y = np.arange(first, stop)[:, None] + 0.5 - a[1]
            u, v = (x * cy - y * cx) / det, (y * bx - x * by) / det
            dep = (a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])).astype("f4")
            area = np.s_[first:stop, x0 : x1 + 1]
            yes = (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8) & (dep < z[area])
            z[area][yes], ids[area][yes] = dep[yes], i
            uv[area][yes] = np.stack((u[yes], v[yes]), axis=1)


def _native(file, points, faces, cull, z, ids, uv):
    lib = ctypes.CDLL(str(file))
    call = lib.d3d_raster
    integer, address = ctypes.c_int, ctypes.c_void_p
    call.argtypes = [integer, integer, address, integer, address, integer, integer, address, address, address]
    call.restype = integer
    rc = call(
        z.shape[1],
        z.shape[0],
        points.ctypes.data,
        len(points),
        faces.ctypes.data,
        len(faces),
        cull,
        z.ctypes.data,
        ids.ctypes.data,
        uv.ctypes.data,
    )
    need(rc == 0, f"가속 계산 오류 {rc}")


def raster(points, faces, width, height, cull=0, *, backend="auto"):
    """화면 좌표 (x,y,깊이)에서 (깊이, 삼각형 ID, 두 무게중심 계수)를 반환한다."""
    need(
        type(width) is int
        and type(height) is int
        and width > 0
        and height > 0
        and width * height <= 32_000_000,
        "래스터 크기 확인",
    )
    need(type(cull) is int and cull in (-1, 0, 1) and backend in ("auto", "numpy", "native"), "투영 모드 오류")
    p = np.ascontiguousarray(points, dtype="f8")
    f = triangulate(faces)
    _geometry(p, f)
    f = np.ascontiguousarray(f, dtype="i4")
    target = _buffers(width, height)
    binary = None
    if backend != "numpy":
        from ..toolchain import selected

        binary = selected("native")
        need(binary or backend == "auto", "가속 모듈이 없습니다. python -B -m tools setup --native")
    if binary:
        _native(binary, p, f, cull, *target)
    else:
        _numpy(p, f, cull, *target)
    return target


def _buffers(w, h):
    return (np.full((h, w), np.inf, "f4"), np.full((h, w), -1, "i4"), np.zeros((h, w, 2), "f4"))


def selfcheck(binary):
    # 뒤에서 같은 영역을 덮는 면, 일부가 화면 밖인 면과 반대 감기 순서를 함께 비교한다.
    p = np.array([[-2, 0, 5], [8, 0, 2], [0, 8, 4], [0, 0, 1], [4, 0, 1], [0, 5, 1]], "f8")
    f = np.array([[0, 1, 2], [3, 5, 4], [0, 0, 1]], "i4")
    for cull in (0, 1, -1):
        a = raster(p, f, 7, 6, cull, backend="numpy")
        b = _buffers(7, 6)
        _native(binary, p, f, cull, *b)
        need(
            np.array_equal(a[1], b[1])
            and np.allclose(a[0], b[0], atol=1e-6)
            and np.allclose(a[2], b[2], atol=1e-6),
            "가속 결과와 기본 투영 불일치",
        )


@dataclass(frozen=True)
class Camera:
    origin: np.ndarray
    axes: np.ndarray
    width: int
    height: int
    scale: float

    @classmethod
    def from_view(cls, view):
        cam = view["camera"]
        need(cam["distance_m"] is None, "직교 카메라 전용입니다. 원근 자료를 같은 배율로 간주할 수 없습니다.")
        w, h = view["crop"][2:]
        need(
            all(type(v) is int and v > 0 for v in (w, h)) and finite(cam["span_m"]) and cam["span_m"] > 0,
            "화면 크기 또는 배율 오류",
        )
        a, e = np.deg2rad(vector([cam["yaw"], cam["elevation"]], 2, "회전각"))
        s, c = math.sin(a), math.cos(a)
        v, u = math.sin(e), math.cos(e)
        axes = np.array([[c, s, 0], [s * v, -c * v, -u], [-s * u, c * u, -v]])
        return cls(np.array(vector(cam["target_m"], 3, "카메라 중심")), axes, w, h, max(w, h) / cam["span_m"])

    def project(self, points):
        out = (np.asarray(points, float) - self.origin) @ self.axes.T
        out[..., :2] = out[..., :2] * self.scale + [self.width / 2, self.height / 2]
        return out

    def render(self, points, faces, **options):
        return raster(self.project(points), faces, self.width, self.height, **options)


class Depth:
    """이미 투영한 점에서 z 맵을 구성한다. 가려진 영역을 채웠더라도 원래 마스크를 보존한다."""

    def __init__(self, projected, faces, width, height, *, blur_px=0, backend="auto"):
        from ..toolchain import use_fit

        use_fit()
        from scipy import ndimage

        need(finite(blur_px) and blur_px >= 0, "흐림 반경 오류")
        z, ids, _ = raster(projected, faces, width, height, backend=backend)
        self.visible = ids >= 0
        need(self.visible.any(), "촬영창 안에 보이는 표면이 없습니다.")
        idx = ndimage.distance_transform_edt(~self.visible, return_distances=False, return_indices=True)
        self.z = ndimage.gaussian_filter(z[tuple(idx)], blur_px) if blur_px else z[tuple(idx)]
        self.ids = ids

    def __call__(self, x, y):
        from scipy import ndimage

        a, b = np.broadcast_arrays(x, y)
        return ndimage.map_coordinates(
            self.z, [b.ravel() - 0.5, a.ravel() - 0.5], order=1, mode="nearest"
        ).reshape(a.shape)


def score(reference, measured):
    """수동 승인과 분리한 전경과 사각형 이동량. 순서는 왼쪽·위·오른쪽·아래다."""
    a, b = (np.asarray(m, dtype=bool) for m in (reference, measured))
    need(a.ndim == 2 and a.shape == b.shape and a.any() and b.any(), "비교할 같은 크기의 전경이 필요합니다.")

    def extent(mask):
        y, x = np.nonzero(mask)
        return np.array([x.min(), y.min(), x.max() + 1, y.max() + 1])

    edges = extent(b) - extent(a)
    same = int((a & b).sum())
    return dict(
        iou=same / int((a | b).sum()),
        dice=2 * same / int(a.sum() + b.sum()),
        center_px=edges.reshape(2, 2).mean(0).tolist(),
        edges_px=edges.tolist(),
    )


def scanline_mask(xy, triangles, width, height):
    """구형 정수 격자 재투영용 전경. 픽셀 중심 및 깊이를 쓰는 raster와 구분한다."""
    need(
        type(width) is int and type(height) is int and min(width, height) > 0 and width * height <= 32_000_000,
        "전경 크기 오류",
    )
    screen = np.asarray(xy, dtype="f4")
    tri = triangulate(triangles)
    need(
        screen.ndim == 2
        and screen.shape[1] == 2
        and np.isfinite(screen).all()
        and np.max(abs(screen)) < 1e15
        and tri.min() >= 0
        and tri.max() < len(screen),
        "전경 좌표·면 번호 오류",
    )
    out = np.zeros((height, width), dtype=bool)
    for face in screen[tri]:
        a, b, c = face
        if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) >= 0:
            continue
        a, b, c = face[np.argsort(face[:, 1], kind="stable")]
        for y in range(max(0, math.ceil(a[1])), min(height, math.ceil(c[1]))):
            lo, hi = (a, b) if y < b[1] else (b, c)
            mid = a[0] + (y - a[1]) * ((c[0] - a[0]) / (c[1] - a[1]))
            side = lo[0] + (y - lo[1]) * (hi[0] - lo[0]) / (hi[1] - lo[1])
            left, right = sorted((math.ceil(mid), math.ceil(side)))
            if right > 0 and left < width:
                out[y, max(0, left) : min(width, right)] = True
    return out
