"""의상 솔버 경계. 외부 형식은 m, Z 위, 월드 좌표, 정수 프레임이다."""
import numpy as np
from scripts.base import need, finite

FIELDS = {"guide", "triangles", "pinned", "collider", "body_triangles", "fps"}


def geometry(x, f, label):
    need(x.dtype.kind == "f" and x.ndim == 3 and x.shape[2] == 3 and
         len(x) >= 2 and x.shape[1] >= 3 and np.isfinite(x).all(), label + " 좌표 형식")
    need(f.dtype.kind in "iu" and f.ndim == 2 and f.shape[1] == 3 and len(f) > 0 and
         f.min() >= 0 and f.max() < x.shape[1] and len(np.unique(f)) == x.shape[1], label + " 삼각형 또는 미사용 정점")
    t = x[0][f]
    need(np.all(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 2e-12),
         label + " 면적이 없는 삼각형")
    edges = np.stack((f, np.roll(f, 1, axis=1)), axis=2).reshape(-1, 2)
    undirected, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    need(counts.max() <= 2 and len(np.unique(edges, axis=0)) == len(edges) and
         len(np.unique(np.sort(f, axis=1), axis=0)) == len(f), label + " 중복면·방향·비다양체 오류")
    return undirected


def check(data):
    need(set(data) == FIELDS, "cloth 입력 배열 구성이 다릅니다.")
    fps = data["fps"]
    need(fps.ndim == 0 and fps.dtype.kind in "iu" and 1 <= int(fps) <= 240, "fps는 1~240 정수")
    x, y = data["guide"], data["collider"]
    e = geometry(x, data["triangles"], "천")
    geometry(y, data["body_triangles"], "충돌체")
    need(len(x) == len(y), "천과 충돌체의 시간 표본 수 불일치")
    pinned = data["pinned"]
    need(pinned.dtype == np.bool_ and pinned.shape == (x.shape[1],) and pinned.any() and not pinned.all(),
         "고정점과 자유 정점을 모두 지정하세요.")
    return e


def read_input(path):
    with np.load(path, allow_pickle=False) as f:
        data = dict(f)
    check(data)
    return data


def save_input(path, **data):
    check(data)
    with path.open("xb") as f:
        np.savez_compressed(f, **data)


def y_up(z):
    return np.ascontiguousarray(z[..., [0, 2, 1]] * np.array([1, 1, -1]), np.float32)


def z_up(y):
    return np.ascontiguousarray(y[..., [0, 2, 1]] * np.array([1, -1, 1]), np.float32)


def options(substeps=10, iterations=5, material=None, contact_mm=4.):
    need(type(substeps) is int and 1 <= substeps <= 120 and type(iterations) is int and 1 <= iterations <= 100,
         "의상 계산 횟수 범위 확인")
    need(finite(contact_mm) and 0 < contact_mm <= 5, "충돌체 접촉 반경은 0 초과 5mm 이하입니다.")
    mat = dict(density=.2, tri_ke=10., tri_ka=20., edge_ke=.001, friction=.6)
    if material is not None:
        need(isinstance(material, dict) and material.keys() <= mat.keys() and
             all(finite(v) and v >= 0 for v in material.values()), "지원하지 않는 재질 값")
        mat.update(material)
    need(mat["density"] > 0, "면밀도는 양수여야 합니다.")
    return dict(substeps=substeps, iterations=iterations, material=mat, contact_mm=contact_mm)


def support():
    """같은 외접 크기에서 날카로운 모서리의 측면 끼임을 줄이는 둥근 충돌체."""
    size = np.array([.066, .064, .072])
    corner = .036
    vertices, faces = {}, []
    grid = np.array([-1., -.9, -.8, -.67, -.54, -.4, 0., .4, .54, .67, .8, .9, 1.])
    for axis in range(3):
        for sign in (-1, 1):
            ids = np.empty((len(grid), len(grid)), int)
            for i, u in enumerate(grid):
                for j, v in enumerate(grid):
                    k = tuple(np.roll([sign, u, v], axis))
                    ids[i,j] = vertices.setdefault(k, len(vertices))
            for i in range(len(grid)-1):
                for j in range(len(grid)-1):
                    a, b, c, d = ids[i,j], ids[i+1,j], ids[i+1,j+1], ids[i,j+1]
                    faces.extend(((a,b,c),(a,c,d)) if sign > 0 else ((a,c,b),(a,d,c)))
    p = np.array(list(vertices)) * size
    ctr = np.clip(p, corner - size, size - corner)
    v = p - ctr
    return ctr + v * corner / np.linalg.norm(v, axis=1)[:,None] + [0,.004,.072], np.array(faces)


def example(path, frames=25):
    """한 변이 고정된 수평 원단과 천을 받치는 상자. 제작본에는 사용하지 않는다."""
    need(2 <= frames <= 240, "시험 프레임 수는 2~240입니다.")
    m, n = 25, 21
    rest = np.array([(a*.012-.144, b*.012-.12, .211) for b in range(n) for a in range(m)])
    guide = np.tile(rest, (frames, 1, 1))
    v = np.arange(frames) / (frames-1)
    guide[:, :, 0] += .018 * np.sin(v * np.pi * 2)[:, None]
    triangles = []
    for j in range(n-1):
        for i in range(m-1):
            k = j*m+i
            triangles.extend(((k,k+1,k+m+1),(k,k+m+1,k+m)))
    pin = np.arange(len(rest)) < m
    vertices, faces = support()
    box = np.tile(vertices, (frames, 1, 1))
    box[:, :, 2] += .01 * np.sin(v * np.pi)[:, None]
    save_input(path, guide=guide, triangles=np.array(triangles), pinned=pin,
               collider=box, body_triangles=np.array(faces), fps=np.array(24))
