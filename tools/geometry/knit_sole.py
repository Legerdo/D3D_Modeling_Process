"""구두 속에서 끝났던 착장 원단을 발등과 발바닥까지 잇는다.

mm 단면으로 설계하고 마지막에 한 번만 미터로 환산한다. 우선 원단 끝의
두 고리가 있으면 각각의 순서와 색, 단면을 이어 쓴다. 편집용 원본은 읽기 전용이다.
"""
from __future__ import annotations

import numpy as np


def smooth(t):
    t = np.clip(t, 0., 1.)
    return t*t*(3.-2.*t)


def boundaries(mesh, skip=()):
    """한 번만 쓰인 가장자리를 기존 면의 진행 방향으로 따라간다."""
    edges = np.empty(len(mesh.loops), "i4")
    mesh.loops.foreach_get("edge_index", edges)
    used=np.ones(len(edges),bool)
    for f in skip:
        used[list(mesh.polygons[f].loop_indices)]=False
    border = np.bincount(edges[used], minlength=len(mesh.edges)) == 1
    links = {}
    for poly in mesh.polygons:
        if poly.index in skip:
            continue
        idx = np.arange(poly.loop_start, poly.loop_start+poly.loop_total)
        if not border[edges[idx]].any():
            continue
        for i in np.where(border[edges[idx]])[0]:
            a = mesh.loops[int(idx[i])].vertex_index
            b = mesh.loops[int(idx[(i+1) % len(idx)])].vertex_index
            if a in links:
                raise ValueError("겹친 시접의 끝을 구분하세요.")
            links[a] = b
    while links:
        a = min(links)
        ring = [a]
        b = links.pop(a)
        while b != a:
            ring.append(b)
            b = links.pop(b)
        yield np.array(ring)


def section(points, edges, height, directions, clearance):
    """한 단면의 외측 지지선을 구한다. 경사진 발등은 위아래의 여유도 쓴다."""
    src, dst = edges.T
    z = points[:, 2]
    pieces = []
    fields = []
    for d in (-.96, -.69, 0., .69, .96):
        h = height+d*clearance
        keep = (z[src] < h) != (z[dst] < h)
        if not keep.any():
            continue
        a, b = points[src[keep]], points[dst[keep]]
        t = ((h-a[:, 2])/(b[:, 2]-a[:, 2]))[:, None]
        pieces.append((a+t*(b-a))[:, :2])
        fields.append(np.full(len(a), np.sqrt(1.-d*d)*clearance))
    # 작은 돌기나 발가락 끝이 두 단면 사이의 꼭짓점으로만 남을 때도 포함한다.
    keep = abs(z-height) < clearance
    if keep.any():
        pieces.append(points[keep, :2])
        fields.append(np.sqrt(clearance**2-(z[keep]-height)**2))
    if not pieces:
        raise ValueError("단면이 발과 떨어져 있습니다.")
    table = np.vstack(pieces) @ directions.T
    return (table + np.concatenate(fields)[:, None]).max(0)


def rays(ring):
    mid = (ring[:, :2].max(0)+ring[:, :2].min(0))*.5
    rel = ring[:, :2]-mid
    size = np.ptp(ring[:, :2], axis=0)
    angles = np.unwrap(np.arctan2(rel[:, 0]/size[0], -rel[:, 1]/size[1]))
    sign = np.sign(angles[-1]-angles[0])
    step = np.arange(len(ring))*2.*np.pi/len(ring)*sign
    # 0/1 경계에서 첫 열을 지키면서 불균일한 앞판의 간격만 서서히 완화한다.
    phi = step+np.mean(angles-step)
    return np.column_stack([np.sin(phi), -np.cos(phi)]), int(sign)


def along(support, directions, v):
    n = len(directions)//4
    lo = -support[:, [2*n, 3*n]]
    hi = support[:, [0, n]]
    c = (lo+hi)*.5
    size = (hi-lo)*.5
    d = v[None, :, :]*size[:, None, :]
    fractions = np.maximum(1.e-8, np.einsum('nmk,ik->nmi', d, directions))
    r = np.min((support-c @ directions.T)[:, None, :]/fractions, axis=2)
    if r.min() < .06:
        raise ValueError("단면 중심이 발등 바깥에 있습니다.")
    return c[:, None, :]+d*r[:, :, None]


def panel(cuff, points, edges, profile, pad, depth=1.9, rows=None):
    """발가락과 뒤축 높이 차를 펼친 좌표에서 조형한 뒤 원래 굽을 복원한다."""
    table = np.asarray(profile, float)*1000.
    if not np.isfinite(table).all() or np.min(np.diff(table[:,0]))<=0:
        raise ValueError("발끝부터 뒤꿈치까지의 지지선 순서를 확인하세요.")
    source = points.copy()
    length = (cuff[:, 2].mean()-table[:, 1].min())
    top = cuff[:, 2].mean()
    if pad <= .2 or length < 14.:
        raise ValueError("발의 마감 여유와 원단 시작점이 필요합니다.")
    def relief(y):
        return np.interp(y, *table.T)-table[:, 1].min()
    # 원래 높이 z = 펼친 높이 u + (top-u) / length * y에 따른 굽 높이 차
    tilt = relief(points[:, 1])/length
    if tilt.max() >= .77:
        raise ValueError("굽이 너무 가파르므로 단면 시작점을 올리세요.")
    source[:, 2] = (points[:, 2]-top*tilt)/(1.-tilt)
    low = source[:, 2].min()
    if rows is None:
        rows = max(20, int(np.ceil((top-low)/depth)))
    levels = np.linspace(top-.55, low, rows)
    theta = np.arange(96)*np.pi/48.
    normal = np.column_stack((np.cos(theta), np.sin(theta)))
    radii = []
    for level in levels:
        radii.append(section(source, edges, level, normal, pad))
    # 앞쪽 유격을 해치지 않고 세로 주름을 고르게 펴서 원단이 발가락끼리 파고들지 않게 한다.
    support = np.array(radii)
    for _ in range(3):
        avg = (support[:-2]+support[2:]+2*support[1:-1])*.25
        support[1:-1] = np.maximum(avg, support[1:-1]-.06)
    # 지지점 한 곳으로 마지막 열이 접히지 않도록 앞볼의 끝 세 열을 함께 받친다.
    support[-1] = np.maximum(support[-1], support[-3]-.38)
    support[-2] = np.maximum(support[-2], support[-3]-.18)
    v, sign = rays(cuff)
    xy = along(support, normal, v)
    edge = xy[-max(3, int(np.ceil(3./depth))):].mean(0)
    center = edge.mean(0)
    end = [edge*(1.-w)+center*w for w in [.04, .11, .26, .46, .67, .84, .94]]
    xy = np.concatenate((xy, end))
    levels = np.r_[levels, low-pad*np.array([.62, .88, 1., 1.06, 1.08, 1.1, 1.11])]
    blend = smooth((top-levels)/min(10., (top-low)*.2))
    xy += (1.-blend[:, None, None])*(cuff[None, :, :2]-xy[0])
    height = levels[:, None] + (top-levels[:, None])/length*relief(xy[:, :, 1])
    # 사용하던 원단의 끝이 비스듬할 때 첫 열이 접히지 않도록 기존 높이차를 감쇠시킨다.
    height+=(cuff[:,2]-top)[None,:]*(1.-smooth((top-levels)/max(14.,3.*np.ptp(cuff[:,2]))))[:,None]
    return np.dstack((xy, height)), sign

def source_cloud(ctx, rules, sign, height):
    """같은 좌표의 소체와 외곽, 발톱에서 필요한 단면만 추출한다."""
    from .transplant import vertices
    frames, lines, i = [], [], 0
    for label in rules['affected']:
        if label in rules['socks']:
            continue
        obj = ctx.objects[label]
        xyz = vertices(obj.data.vertices).astype(float)*1000.
        keep = (xyz[:, 0]*sign > 0.) & (xyz[:, 2] < height+65.)
        if not keep.any():
            continue
        es = np.empty((len(obj.data.edges), 2), "i4")
        obj.data.edges.foreach_get("vertices", es.ravel())
        indices = np.cumsum(keep)-1
        lines.append(i+indices[es[keep[es].all(1)]])
        frames.append(xyz[keep])
        i += int(keep.sum())
    return np.vstack(frames), np.vstack(lines)


def transfer(ctx, sock, path, sign):
    """다리의 국소 삼각형에서 발목과 발볼의 가중치를 읽는다."""
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform
    from mathutils import Vector
    from .transplant import vertices
    body = ctx.objects[ctx.plan["integration"]["body_skin"]]
    mesh = body.data
    p = vertices(mesh.vertices)
    tri = np.empty((len(mesh.loop_triangles), 3), "i4")
    mesh.loop_triangles.foreach_get('vertices', tri.ravel())
    use = (p[:, 2] < path[:, 2].max()+.091) & (p[:, 0]*sign > 0.)
    tri = tri[use[tri].all(1)]
    tree = BVHTree.FromPolygons(p.tolist(), tri.tolist(), all_triangles=True)
    basis = [Vector(k) for k in np.eye(3)]
    names = [part.name for part in body.vertex_groups]
    w = np.zeros((len(p),len(names)))
    for i in np.flatnonzero(use):
        for g in mesh.vertices[i].groups:
            w[i, g.group] = g.weight
    data = []
    for pos in path:
        x, _, i, _ = tree.find_nearest(pos)
        b = barycentric_transform(x,*[Vector(q) for q in p[tri[i]]],*basis)
        row = np.maximum(0., np.asarray(b) @ w[tri[i]])
        row[np.argsort(row)[:-4]] = 0.
        row[row < 1.e-5] = 0.
        if row.sum() <= 1.e-4:
            raise ValueError("발 받침의 본 복사 누락")
        data.append(row/row.sum())
    data = np.array(data)
    for j in np.flatnonzero(data.max(0) > 1.e-6):
        name = names[j]
        group = sock.vertex_groups.get(name) or sock.vertex_groups.new(name=name)
        yield group, data[:, j]



def reverse_panel(near, far, piece, winding, thickness):
    """뒤집은 윤곽 면도 같은 정점에 대응시켜 발가락 끝에서 두 겹의 단면이 교차하지 않게 한다."""
    match = np.linalg.norm(near[None]-far[:,None],axis=-1).argmin(1)
    order = (int(match[0])-np.arange(len(far)))%len(far)
    forward = (int(match[0])+np.arange(len(far)))%len(far)
    if np.linalg.norm(near[forward]-far) < np.linalg.norm(near[order]-far):
        order=forward
    m, n = piece.shape[:2]
    all_sections = np.vstack((near[None],piece,piece[-1].mean(0)[None,None,:].repeat(n,1)))
    lengthwise=all_sections[2:]-all_sections[:-2]
    sideways=np.roll(piece,-1,axis=1)-np.roll(piece,1,axis=1)
    axis=winding*np.cross(lengthwise,sideways)
    axis/=np.maximum(np.linalg.norm(axis,axis=2,keepdims=True),1.e-10)
    for _ in range(2):
        tmp=axis*.50+.25*(np.roll(axis,1,1)+np.roll(axis,-1,1))
        tmp[1:-1]=.62*tmp[1:-1]+.19*(tmp[2:]+tmp[:-2])
        axis=tmp
    norm=axis/np.maximum(np.linalg.norm(axis,axis=2,keepdims=True),1.e-10)
    norm[-1]=[0,0,-1.]
    mate=piece[:,order].copy()
    ratio=smooth((np.arange(m)+.15)*.25)[:,None,None]
    mate+=ratio*norm[:,order]*thickness+(1.-ratio)*(far-near[order])[None]
    return mate

def extend(ctx, spec, side):
    """시접에 두 개의 연속 고리를 봉합한다. 위쪽 면과 정점 ID를 유지한다."""
    import bpy
    from .transplant import vertices
    rules = ctx.plan["integration"]["footwear"]
    name = spec["part"]
    obj = ctx.waiting_parts[name]
    sign = 1 if side == "L" else -1
    mesh = obj.data
    if mesh.shape_keys or len(mesh.uv_layers)!=1 or len(mesh.color_attributes)!=1:
        raise ValueError("원단의 봉합 전 키와 UV·채색 확인 "+name)
    paint = mesh.color_attributes.active_color
    if paint.domain != "POINT" or len(mesh.materials) != 1:
        raise ValueError("정점색과 하나의 실 재질이 필요합니다.")
    a = vertices(mesh.vertices).astype(float)*1000.
    # 안쪽과 겉면을 이미 막아 둔 원단은 아래쪽의 연결 사각면 한 줄만 연다.
    skipped=set()
    if 'hem' in spec:
        level, stride = spec['hem']
        row = level*stride
        for poly in mesh.polygons:
            ids = list(poly.vertices)
            if len(ids)==4 and min(ids)>=row-stride and max(ids)<row+stride and min(ids)<row<=max(ids):
                skipped.add(poly.index)
        if len(skipped)!=stride:
            raise ValueError("양말 하단 시접의 안쪽·바깥쪽을 확인하세요.")
    hidden=spec.get("liner")
    if not hidden:
        ends = [r for r in boundaries(mesh,skipped) if a[r, 2].mean() < a[:, 2].min()+10.]
        if len(ends)!=(3 if skipped else 2) or len(set(map(len,ends)))!=1:
            raise ValueError("아래 시접의 고리를 확인하세요. "+name+str([len(v)for v in ends]))
        top=max(a[r, 2].max() for r in ends)
    else:
        top=float(hidden['height_mm'])
    p, e = source_cloud(ctx, rules, sign, top)
    values = np.zeros((len(a), 4), "f4")
    paint.data.foreach_get("color", values.ravel())
    norms = np.empty((len(mesh.loops), 3), "f4")
    mesh.corner_normals.foreach_get("vector", norms.ravel())
    tex = np.empty((len(mesh.loops), 2), "f4")
    mesh.uv_layers.active.data.foreach_get("uv", tex.ravel())
    orig = [tuple(f.vertices) for f in mesh.polygons if f.index not in skipped]
    if skipped:
        keep=np.ones(len(mesh.loops),bool)
        for k in skipped:
            keep[list(mesh.polygons[k].loop_indices)]=False
        norms, tex = norms[keep], tex[keep]
    # 기존 이중 원단 모두 같은 네 꼭짓점을 한 쌍으로 갖는 경우에만 대각선도 맞춘다.
    mid = len(orig)//2
    jump = len(a)//2
    if len(orig)==2*mid and len(a)==2*jump and all(
            len(f)==4 and {i+jump for i in f}==set(h) for f,h in zip(orig[:mid],orig[mid:])):
        for i,q in enumerate(orig[mid:]):
            d = q.index(orig[i][0]+jump)
            if d:
                orig[mid+i] = q[d:]+q[:d]
                s=slice((mid+i)*4,(mid+i+1)*4)
                tex[s]=np.roll(tex[s],-d,axis=0)
                norms[s]=np.roll(norms[s],-d,axis=0)
    faces = orig.copy()
    xyz, rgba = [a], [values]
    mark = [tex*[1., .76]]
    start = len(a)
    if hidden:
        # 주름진 워머는 끝단을 풀지 않는다. 아래에 발목 안쪽의 니트 양말을 넣는다.
        theta=np.arange(96)*np.pi/48.
        axis=np.column_stack((np.cos(theta),np.sin(theta)))
        count=int(hidden.get('vertices',48))
        phi=np.arange(count)*2.*np.pi/count
        radial=np.column_stack((np.sin(phi),-np.cos(phi)))
        ends=[]
        for i,(r,color0) in enumerate([(spec['pad_mm'],hidden['color']),(spec['pad_mm']+.44,hidden['ink'])]):
            limits=section(p,e,top,axis,r)
            coords=along(limits[None],axis,radial)[0]
            xyz.append(np.column_stack((coords,np.full(count,top))))
            color=np.r_[np.array(list(bytes.fromhex(color0)))/255.,1.]
            rgba.append(np.tile(color,(count,1)))
            ix=np.arange(count)
            ends.append(start+(ix if not i else (-ix)%count))
            start+=count
        # 원래 정점은 위쪽에 남기고 추가한 고리만 후속 색·표면 계산에 사용한다.
        coords0=np.vstack(xyz)
        values=np.vstack(rgba)
    else:
        coords0=a
    # 반대 방향의 시접을 각각 이어서 안쪽과 바깥쪽의 광택·법선 경계를 남긴다.
    for idx,ring in enumerate(sorted(ends, key=lambda t:int(t.min()))):
        cuff = coords0[ring]
        if idx == 0:
            U, winding = panel(cuff, p, e, rules["floor_profile"], spec["pad_mm"], spec.get("step_mm", 1.82))
            base, original, order = U, cuff, winding
        else:
            depth=spec.get('ink_mm',.45) if not skipped or idx==2 else -spec.get("lining_mm",.49)
            U = reverse_panel(original, cuff, base, order, depth)
        m, n = U.shape[:2]
        prev = ring
        values0 = values[ring]
        col = np.tile(values0, (m,1))
        xyz.append(U.reshape(-1,3))
        rgba.append(col)
        band=.23/len(ends)
        area=band*(idx+1)+.761
        for i in range(m):
            curr = start+np.arange(n)
            y = area-(band-.005)*i/(m+1)
            y2 = area-(band-.005)*(i+1)/(m+1)
            for u in range(n):
                v = (u+1)%n
                quad = (prev[u],curr[u],curr[v],prev[v])
                uv = [(u/n,y),(u/n,y2),((u+1)/n,y2),((u+1)/n,y)]
                # 반대 시접에서도 같은 대각선을 써서 발바닥의 두께를 유지한다.
                faces.append(quad[-1:]+quad[:-1] if idx else quad)
                mark.append(uv[-1:]+uv[:-1] if idx else uv)
            prev = curr
            start += n
        xyz.append(U[-1].mean(axis=0)[None, :]-[0., 0., .03])
        rgba.append(values0.mean(axis=0)[None, :])
        for u in range(n):
            faces.append((prev[u],start,prev[(u+1)%n]))
            mark.append([(u/n,y2),((u+.5)/n,area-(band-.005)),((u+1)/n,y2)])
        start += 1
    coords = np.vstack(xyz)*.001
    labels = [(g.name, g.index) for g in obj.vertex_groups]
    weights = [[(g.group,g.weight)for g in v.groups]for v in mesh.vertices]
    new = bpy.data.meshes.new(mesh.name+".Knit")
    new.from_pydata(coords.tolist(), [], faces)
    new.materials.append(mesh.materials[0])
    new.polygons.foreach_set("use_smooth",np.ones(len(faces),dtype=bool))
    color = new.color_attributes.new(name=paint.name,type=paint.data_type,domain=paint.domain)
    color.data.foreach_set('color', np.ascontiguousarray(np.vstack(rgba),'f4').ravel())
    layer = new.uv_layers.new(name=mesh.uv_layers.active.name)
    layer.data.foreach_set('uv',np.ascontiguousarray(np.vstack(mark),'f4').ravel())
    new.update()
    if new.validate(verbose=False,clean_customdata=False):
        raise ValueError("잘못된 마감 면 "+name)
    extra = np.empty((len(new.loops), 3), "f4")
    new.corner_normals.foreach_get("vector", extra.ravel())
    extra[:len(norms)] = norms
    new.normals_split_custom_set(extra.tolist())
    obj.data = new
    for label, i in labels:
        group = obj.vertex_groups.get(label) or obj.vertex_groups.new(name=label)
        if group.index != i:
            raise ValueError("봉합 전후 본 순서가 다릅니다.")
    for i,row in enumerate(weights):
        for group,val in row:
            obj.vertex_groups[group].add([i],val,'REPLACE')
    for part, distribution in transfer(ctx, obj, coords[len(a):], sign):
        for i in np.flatnonzero(distribution>0.):
            part.add([len(a)+int(i)],float(distribution[i]),'REPLACE')
    new.update()
    if mesh.users==0:
        bpy.data.meshes.remove(mesh)
    obj["ToePanel"] = len(a)
    if not np.allclose(vertices(new.vertices)[:len(a)]*1000.,a,atol=.0002):
        raise ValueError("살려둔 원단 위치 변화")
    return len(coords)-len(a)
