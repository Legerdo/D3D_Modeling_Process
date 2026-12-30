"""가동 안구의 회전 기준과 실제 곡면. Blender 월드 X 오른쪽, -Y 앞, Z 위, 미터."""

import math
import numpy as np


def _vec(x, n):
    a = np.asarray(x, dtype=float)
    if a.shape != (n,) or not np.isfinite(a).all():
        raise ValueError(f"유한 좌표 {n}개가 필요합니다.")
    return a


def radius_from_chord(width, height):
    """중심을 지나는 단면의 현 길이와 화살높이. 얕은 쪽 원호만 사용한다."""
    if not (0 < height <= width / 2 and math.isfinite(width)):
        raise ValueError("돌출은 양수이고 현의 절반 이하여야 합니다.")
    return (width * width / 4 + height * height) / (2 * height)


def fit(centers, clearances, rim_xz, iris_xz, *, mid_x=0., margin=0.):
    """측정한 내부 중심마다 피부와 중앙선을 넘지 않고 정면 개구를 덮는 최대 구를 구한다.

    clearances는 폐곡면 안에 있는 각 후보에서 피부 삼각형까지의 최근접 거리다.
    정면 홍채점의 깊이 순으로 반환한다. 두 눈의 실제 간격과 개구의 가림은 따로 검사한다.
    """
    c, gap, rim = [np.asarray(v, dtype=float) for v in (centers, clearances, rim_xz)]
    iris = _vec(iris_xz, 2)
    if (c.ndim != 2 or c.shape[1] != 3 or gap.shape != (len(c),) or rim.ndim != 2
            or rim.shape[1] != 2 or len(rim) < 3 or margin < 0 or not math.isfinite(margin + mid_x)
            or not all(np.isfinite(a).all() for a in (c, gap, rim)) or np.any(gap < 0)):
        raise ValueError("안구 중심·피부 거리·개구 테두리 배열을 확인하세요.")
    result = []
    for p, d in zip(c, gap, strict=True):
        if (p[0] - mid_x) * (iris[0] - mid_x) <= 0:
            continue
        r = float(min(abs(p[0] - mid_x), d) - margin)
        extent = float(np.linalg.norm(rim - p[[0, 2]], axis=1).max())
        along = float(np.linalg.norm(iris - p[[0, 2]]))
        if r < extent + margin or r <= along:
            continue
        result.append(dict(center_m=p.tolist(), radius_m=r, rim_margin_m=r-extent,
                           iris_depth_m=float(-p[1]+math.sqrt(r*r-along*along)),
                           tilt_deg=math.degrees(math.asin(along/r))))
    return sorted(result, key=lambda v: -v["iris_depth_m"])


def _unit(a):
    norm = np.linalg.norm(a, axis=-1, keepdims=True)
    if np.any(norm < 1.e-12):
        raise ValueError("방향 벡터 퇴화")
    return a / norm


def _front(xz, radius):
    q = radius**2 - np.sum(xz*xz, axis=-1)
    if not np.isfinite(q).all() or np.min(q) <= 0:
        raise ValueError("구의 앞 반면이 홍채 또는 눈꺼풀 끝까지 닿지 않습니다.")
    return np.stack((xz[..., 0], -np.sqrt(q), xz[..., 1]), axis=-1)


def _strip(n, m):
    a = np.arange((n-1)*m).reshape(n-1, m)
    b = np.roll(a, -1, axis=1)
    return np.stack((a, a+m, b+m, b), axis=-1).reshape(-1, 4)


def globe(center_m, radius_m, iris_xz_m, half_size_m, *, drop_m=0., segments=96, rings=40):
    """연결된 단일 구를 만든다. iris_uv는 중앙 (0,0), 가장자리 반경 1, 위쪽 +v다.

    뒤쪽의 흰자까지 같은 본으로 구동한다. 선택적인 앞 돔 보정은 경계에서 기울기가 0이다.
    """
    c = _vec(center_m, 3)
    radii = _vec(half_size_m, 2)
    delta = _vec(iris_xz_m, 2) - c[[0, 2]]
    if (not math.isfinite(radius_m) or radius_m <= 0 or radii.min() <= 0
            or not 0 <= drop_m < radius_m or type(segments) is not int or type(rings) is not int
            or segments < 12 or rings < 3 or (rings + 40) * segments > 1_000_000):
        raise ValueError("안구·홍채 크기, 돔의 깊이 또는 표면 해상도 오류")
    axis = _front(delta, radius_m) / radius_m
    angle = np.arange(segments) * (2 * math.pi / segments)
    radial = np.stack([np.cos(angle), np.sin(angle)], axis=1)
    uv = (np.arange(1, rings+1) / rings)[:, None, None] * radial
    points = _front(delta + uv*radii, radius_m)
    points -= drop_m * (1. - np.sum(uv*uv, axis=2, keepdims=True))**2 * axis
    edge = points[-1]/radius_m
    theta = np.arccos(np.clip(edge @ axis, -1, 1))
    tangent = _unit(edge - np.cos(theta)[:, None]*axis)
    # 안구 앞쪽과 옆을 더 촘촘히 분할한다. UV 경계에서 홍채를 겹쳐 그리지 않는다.
    q = np.r_[.003, np.linspace(.014, .51, 24), np.linspace(.535, .975, 15)]
    arc = theta + (np.pi-theta) * q[:, None]
    white = radius_m * (np.cos(arc)[..., None]*axis + np.sin(arc)[..., None]*tangent)
    n = rings+len(white)
    p = np.vstack([points.reshape(-1, 3), white.reshape(-1, 3),
                   axis*(radius_m-drop_m), -axis*radius_m])
    colors = np.vstack([uv.reshape(-1, 2), ((1+q)[:, None, None]*radial).reshape(-1, 2),
                        [0., 0.], [2., 0.]])
    sides = _strip(n, segments)
    i = np.arange(segments)
    nxt = (i+1) % segments
    last = (n-1)*segments
    poles = np.concatenate([np.stack([0*i+n*segments, i, nxt], 1),
                            np.stack([0*i+n*segments+1, last+nxt, last+i], 1)])
    triangles = np.vstack([sides[:, [0,1,2]], sides[:, [0,2,3]], poles])
    a, b, d = p[triangles].transpose(1, 0, 2)
    if np.any(np.einsum("ij,ij->i", np.cross(b-a, d-a), a) <= 0):
        raise ValueError("돔 또는 홍채 경계에서 면이 뒤집혔습니다.")
    return dict(points=p+c, triangles=triangles, iris_uv=colors, iris_center=n*segments)


def lid_surface(center_m, radius_m, outer, opened_xz, closed_xz, weight, *,
                clearance_m, thickness_m, rows=8):
    """실제 피부의 외곽 고리와 개구를 잇고 안쪽 끝을 구면으로 돌린다.

    점 순서는 정면에서 반시계 방향이다. 첫 고리는 접촉선, 마지막은 고정된 피부다.
    열린 점과 닫힌 점의 대응을 작업자가 지정한다. 여러 단계에서 호출해 감기 키를 만든다.
    """
    c = _vec(center_m, 3)
    outer, a, b = (np.asarray(v, dtype=float) for v in (outer, opened_xz, closed_xz))
    if (not 0 <= weight <= 1 or not 0 < clearance_m < thickness_m < radius_m
            or not math.isfinite(radius_m) or type(rows) is not int or not 2 <= rows <= 256
            or a.ndim != 2 or a.shape != b.shape or len(a) < 6 or a.shape[1] != 2
            or outer.shape != (len(a), 3) or not np.isfinite(outer).all()):
        raise ValueError("눈꺼풀 경계와 두께, 단계 입력 오류")
    projected = a*(1.-weight)+b*weight
    contact = _front(projected - c[[0, 2]], radius_m + clearance_m)
    # 끝에서 구면 안쪽으로 선형 보간하지 않는다. 중간 띠도 최소 반경 밖으로 제한한다.
    lip = contact.copy()
    lip[:, 1] -= thickness_m-clearance_m
    t = np.linspace(0., 1., rows+1)[:, None, None]
    band = (1-t)*lip + t*(outer-c)
    dist = np.linalg.norm(band, axis=2, keepdims=True)
    if np.any(dist[-1] < radius_m+clearance_m) or dist.min() < 1.e-10:
        raise ValueError("고정 피부가 안구와 겹칩니다.")
    band *= np.maximum(1., (radius_m + clearance_m)/dist)
    # 감을 때 앞선만 만나게 한다. 안쪽 끝까지 한 선으로 접으면 양 끝의 법선이 서로 상쇄된다.
    back = (outer[:, [0, 2]]-projected)
    back /= np.maximum(np.linalg.norm(back, axis=1, keepdims=True), 1.e-12)
    rolled = projected + back * (thickness_m-clearance_m) * .42 * weight
    contact = _front(rolled - c[[0, 2]], radius_m + clearance_m)
    return np.concatenate([contact[None], band])+c, _strip(rows+2, len(a))


def recess(points, indices, center_m, radius_m, opening_xz, half_widths, *, clearance_m, transition=.72):
    """닫힌 소체에서 선택한 안와만 오목하게 감싼다. 원본 순서와 연결, 바깥점은 유지한다.

    앞쪽의 단일 피부 패치에만 사용한다. 끝의 반경 1이 고정 경계다.
    밀도가 낮아 삼각형이 구를 가로지르거나 인접 부위와 충돌하면 그대로 채택하지 않는다.
    """
    p = np.array(points, dtype=float, copy=True)
    ids = np.asarray(indices)
    c, origin, axes = _vec(center_m, 3), _vec(opening_xz, 2), _vec(half_widths, 2)
    if (p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all()
            or ids.ndim != 1 or ids.dtype.kind not in "iu" or len(ids) < 3
            or ids.min() < 0 or ids.max() >= len(p) or len(np.unique(ids)) != len(ids)
            or np.any(axes <= 0) or not 0 < clearance_m < radius_m
            or not math.isfinite(radius_m) or not 0 < transition < 1):
        raise ValueError("안와의 점과 여유 입력 오류")
    uv = (p[ids][:, [0, 2]]-origin)/axes
    dist = np.linalg.norm(uv, axis=1)
    use = dist < 1.
    ids, dist = ids[use], dist[use]
    if not len(ids) or np.any(p[ids, 1] >= c[1]):
        raise ValueError("안구 앞쪽 피부를 선택하세요.")
    aim = _unit(_front(origin - c[[0, 2]], radius_m))
    x = _unit(np.cross([0., 0., 1.], aim))
    z = np.cross(aim, x)
    tangent = uv[use] @ np.stack([x, z])
    tangent /= np.maximum(1.e-12, dist[:, None])
    angle = np.pi - (np.pi - np.arcsin(min(.98, axes.min()*transition/radius_m))) * np.minimum(dist/transition, 1.)
    shell = (radius_m+clearance_m)*(np.cos(angle)[:, None]*aim + np.sin(angle)[:, None]*tangent)
    w = np.clip((dist-transition)/(1-transition), 0., 1.)[:, None]
    q = (1.-w)*shell+w*(p[ids]-c)
    p[ids] = c + _unit(q)*np.maximum(radius_m+clearance_m, np.linalg.norm(q, axis=1, keepdims=True))
    return p


def _closest(tri):
    """원점에서 삼각형 변과 면 안쪽에 내린 수선 중 가장 가까운 점."""
    a, b, c = tri.transpose(1, 0, 2)
    normal = np.cross(b-a,c-a)
    n2 = np.sum(normal*normal, axis=1)
    if np.any(n2 < 1.e-28):
        raise ValueError("안와에 면적이 없는 삼각형이 있습니다.")
    projection = normal*(np.sum(normal*a, axis=1)/n2)[:,None]
    edges = np.roll(tri, -1, axis=1)-tri
    t = -np.sum(tri*edges, axis=2)/np.sum(edges*edges, axis=2)
    segments = tri + np.clip(t, 0., 1.)[...,None]*edges
    best = np.argmin(np.sum(segments*segments,axis=2),axis=1)
    outside = segments[np.arange(len(tri)),best]
    signs = np.einsum("ijk,ik->ij", np.cross(edges, projection[:,None]-tri),normal)
    return np.where((signs >= 0.).all(axis=1)[:,None], projection, outside)


def clear_faces(points, triangles, movable, center_m, radius_m, *, clearance_m, max_expand_m):
    """정점 사이의 면이 구를 자르면 해당 면의 지지 평면 바깥까지 방사상으로 늘린다.

    실제 내보낼 삼각형으로 검사한다. 두 눈 사이·관자놀이 방향의 자가교차 검사와
    표정별 거리는 별도다. 지정 영역 밖이나 한도 이상으로 수정이 필요하면 거부한다.
    """
    p = np.asarray(points, float)
    f = np.asarray(triangles)
    ids = np.asarray(movable)
    if (p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all()
            or f.ndim != 2 or f.shape[1] != 3 or not len(f) or f.dtype.kind not in "iu"
            or f.min() < 0 or f.max() >= len(p) or ids.ndim != 1 or not len(ids)
            or ids.dtype.kind not in "iu" or ids.min() < 0 or ids.max() >= len(p)
            or not np.isfinite([radius_m,clearance_m,max_expand_m]).all()
            or not (radius_m>0 and max_expand_m>0 and clearance_m>=0)):
        raise ValueError("안와 삼각형·허용 영역·거리 한도 오류")
    origin = _vec(center_m, 3)
    a = p-origin
    r = radius_m+clearance_m
    relevant = (a[f].max(1) >= -r).all(1) & (a[f].min(1) <= r).all(1)
    subset = f[relevant]
    hit = _closest(a[subset])
    bad = np.linalg.norm(hit,axis=1) < r-1.e-9
    if not bad.any():
        return p.copy()
    # 원점의 최근접점 방향은 볼록한 삼각형의 지지 평면 법선이다. 같은 정점의
    # 가장 큰 배율을 쓰면 앞서 통과한 다른 삼각형도 자기 지지 평면 안으로 돌아가지 않는다.
    normal = _unit(hit[bad])
    support = np.einsum("ijk,ik->ij", a[subset[bad]], normal)
    if np.min(support) <= 0:
        raise ValueError("안와가 회전 중심을 통과합니다. 다른 중심이나 개구가 필요합니다.")
    scale = np.ones(len(p))
    np.maximum.at(scale, subset[bad], (r+1.e-8)/support)
    changed = np.flatnonzero(scale > 1.)
    if not np.isin(changed,ids).all():
        raise ValueError("고정된 피부를 움직여야 합니다. 안와 범위와 중심을 다시 확인하세요.")
    expanded = a[changed]*(scale[changed,None]-1.)
    if np.linalg.norm(expanded,axis=1).max() > max_expand_m:
        raise ValueError("안와 보정 한도를 초과했습니다. 반지름이나 분할 간격을 조정하세요.")
    q = p.copy()
    q[changed] += expanded
    if np.linalg.norm(_closest(q[subset]-origin),axis=1).min() < r-1.e-8:
        raise ValueError("안구와 피부가 아직 겹칩니다.")
    return q
