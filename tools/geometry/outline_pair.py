"""피부와 별도 외곽선에서 같은 사각형의 시작점과 대각선을 맞춘다."""
import json
import numpy as np


def corner_order(front, rear, mapping):
    """외곽 방향은 반대로 유지한다. 잘못 짝지어진 면을 뒤집어서 덮지 않는다."""
    outer = np.asarray(rear)
    source = np.asarray(mapping)
    if (outer.ndim != 2 or outer.shape[1] != 4 or not len(outer)
            or outer.dtype.kind not in "iu" or source.ndim != 1 or source.dtype.kind not in "iu"
            or outer.min() < 0 or outer.max() >= len(source)):
        raise ValueError("윤곽 사각형과 원래의 피부 번호를 확인하세요.")
    used = np.unique(outer)
    if len(set(source[used])) != len(used) or source[used].min() < 0:
        raise ValueError("같은 피부 정점에 여러 윤곽점이 대응했습니다.")
    lookup = {}
    for quad in front:
        if len(quad) == 4:
            key = tuple(sorted(quad))
            lookup[key] = None if key in lookup else list(quad)
    out = []
    for points in source[outer]:
        match = lookup.get(tuple(sorted(points)))
        if not match or len(set(match)) != 4:
            raise ValueError("윤곽과 짝이 되는 독립 피부 사각형이 없습니다.")
        order = (list(points).index(match[0])+np.arange(4)) % 4
        if list(points[order]) != [match[0],match[3],match[2],match[1]]:
            raise ValueError("윤곽과 피부는 반대 방향으로 이어져야 합니다.")
        out.append(order)
    return np.asarray(out)


def align(ctx, skin, ink, count, *, start_m, check_m, gap_m):
    """공통 좌표계의 편집본에서 윗부분만 정돈한다. 키와 변형의 대응은 바뀌지 않는다."""
    from mathutils.kdtree import KDTree
    from .transplant import vertices
    body, outline = ctx.objects[skin], ctx.objects[ink]
    mesh = outline.data
    if (body == outline or not np.allclose(body.matrix_world,outline.matrix_world,atol=1.e-7)
            or mesh.users != 1 or "ContourWatch" in ctx.rig or type(count) != int
            or not 4 <= count < len(mesh.vertices) or not 0 < start_m < check_m
            or not 0 < gap_m < .01):
        raise ValueError("피부 좌표계, 분리된 윤곽 범위와 이너의 시작점을 확인하세요.")
    # 새로 추가한 코너 자료의 순서를 빼먹지 않는다.
    known = {".corner_vert",".corner_edge","custom_normal",*(uv.name for uv in mesh.uv_layers)}
    if any(a.domain == "CORNER" and a.name not in known for a in mesh.attributes):
        raise ValueError("추가 코너 자료의 대응 방법이 필요합니다.")
    base, rim = vertices(body.data.vertices), vertices(mesh.vertices)[:count]
    tree = KDTree(len(base))
    for i,p in enumerate(base):
        tree.insert(p,i)
    tree.balance()
    mapping = np.full(count,-1,int)
    for index in np.flatnonzero(rim[:,2] >= start_m-gap_m):
        _,match,dist = tree.find(rim[index])
        if dist > gap_m:
            raise ValueError("피부와의 허용 거리를 벗어난 윤곽점입니다.")
        mapping[index] = match
    selected = (mapping >= 0) & (base[mapping,2] >= start_m)
    corners, polygons = [], []
    for poly in mesh.polygons:
        ids = np.asarray(poly.vertices[:])
        if ids.min() < count <= ids.max():
            raise ValueError("피부 외곽선과 이너가 한 면에서 섞였습니다.")
        if ids.max() < count and selected[ids].all():
            corners.append(list(poly.loop_indices))
            polygons.append(ids)
    rotation = corner_order((p.vertices[:] for p in body.data.polygons), polygons, mapping)
    order = np.arange(len(mesh.loops))
    order[corners] = np.take_along_axis(np.asarray(corners),rotation,axis=1)
    changed = int((order != np.arange(len(order))).sum())
    if changed:
        normal = np.empty((len(order),3),"f4")
        mesh.corner_normals.foreach_get("vector",normal.ravel())
        for uv in mesh.uv_layers:
            tex = np.empty((len(order),2),"f4")
            uv.data.foreach_get("uv",tex.ravel())
            uv.data.foreach_set("uv",tex[order].ravel())
        for key in ("vertex_index","edge_index"):
            ids = np.empty(len(order),"i4")
            mesh.loops.foreach_get(key,ids)
            mesh.loops.foreach_set(key,ids[order])
        mesh.update()
        if mesh.has_custom_normals:
            mesh.normals_split_custom_set(normal[order].tolist())
        mesh.update()
        if mesh.validate(verbose=False,clean_customdata=False):
            raise ValueError("윤곽 코너 정렬 후 형상이 달라졌습니다.")
    watch = np.flatnonzero(selected & (base[mapping,2] >= check_m))
    if len(watch) < 4 or not set(watch) <= set(np.unique(polygons)):
        raise ValueError("검사할 윤곽점에 맞춘 사각형이 없습니다.")
    ctx.rig["ContourWatch"] = json.dumps(dict(skin=skin,ink=ink,count=count,vertices=watch.tolist()),
                                           separators=(",",":"))
    print("피부와 맞춘 외곽 사각형",len(polygons),"순환한 코너",changed,"확인점",len(watch))


def combined(triangles, origin, after, count, vertices):
    """이너는 모두 검사하고 별도로 맞춘 윤곽의 지정 구간만 추가한다."""
    ids = np.asarray(triangles if origin is None else np.asarray(origin)[triangles])
    if (type(count) != int or count < 4 or not isinstance(vertices,list) or len(vertices)<4
            or not all(type(v)==int and 0<=v<count for v in vertices)
            or len(set(vertices)) != len(vertices) or ids.dtype.kind not in "iu" or ids.min()<0):
        raise ValueError("피부 윤곽의 추적 범위가 잘못됐습니다.")
    garment = (ids>=count).all(1)
    extra = np.isin(ids,vertices).all(1)
    if (not garment.any() or not extra.any() or np.any(garment & extra)
            or not np.array_equal(triangles[garment],after)
            or not np.array_equal(np.unique(ids[extra]),sorted(vertices))):
        raise ValueError("기존 이너 또는 추가 윤곽의 교차 검사점이 빠졌습니다.")
    return triangles[garment | extra]
