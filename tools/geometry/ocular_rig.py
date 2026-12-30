"""원화에서 정한 안와 단면을 Blender의 연속 소체·안구·눈썹에 연결한다."""

from contextlib import contextmanager
import json
from pathlib import Path

import numpy as np

from . import brows


def jaw_levels(levels, opening, start, full, release, stop):
    """움직이는 입 아래의 역면이 줄 순서를 뒤집지 않게 복귀 폭을 정한다.

    아래가 양수인 샘플에서 smoothstep의 최대 기울기는 1.5다.
    복귀 폭을 입 벌림의 두 배 이상으로 두면 잔여 기울기는 최소 1/4이다.
    표정 자세의 입술 높이는 바꾸지 않는다.
    """
    h=np.asarray(levels,dtype=float)
    if (h.ndim!=1 or len(h)<2 or not np.all(np.diff(h)>0.)
            or not np.isfinite(h).all() or not np.isfinite([opening,start,full,release,stop]).all()
            or opening<0. or not start<full<=release<stop):
        raise ValueError("입과 턱의 높이 및 복귀 폭을 확인하세요.")
    end=min(release,stop-2.*opening)
    if full>end:
        raise ValueError("턱 하단까지 입술 이동을 완만하게 줄일 구간이 부족합니다.")
    def smooth(u):
        t=np.clip(u,0.,1.)
        return t*t*(3.-2.*t)
    moved=h+opening*smooth((h-start)/(full-start))*smooth((stop-h)/(stop-end))
    if np.any(np.diff(moved)<=0.):
        raise ValueError("턱 아래의 윤곽 단면 순서가 뒤집힙니다.")
    return moved


def _read(items):
    xyz = np.empty((len(items), 3), dtype=np.float32)
    items.foreach_get("co", xyz.ravel())
    return xyz


def _write(items, positions):
    items.foreach_set("co", np.ascontiguousarray(positions, dtype=np.float32).ravel())


def _all(mesh):
    yield mesh.vertices
    if mesh.shape_keys:
        for key in mesh.shape_keys.key_blocks:
            yield key.data


def _shift(obj, cache, tag):
    mesh = obj.data
    if int(cache[tag + "_expected"]) != len(mesh.vertices):
        raise ValueError(obj.name + "의 피부 정점 대응을 다시 구하세요.")
    ids, offset = cache[tag + "_ids"], cache[tag + "_offset"]
    for items in _all(mesh):
        p = _read(items)
        p[ids] += offset
        _write(items, p)
    mesh.update()


@contextmanager
def _support(obj, cache):
    """하관 마감 동안 원래 기저로 되돌린다. 선택된 점과 보호된 점은 왕복 오차도 남기지 않는다."""
    mesh = obj.data
    ids, offset = cache["body_ids"], cache["body_offset"]
    before = []
    for items in _all(mesh):
        p = _read(items)
        has_socket = p[ids].copy()
        p[ids] -= offset
        before.append((has_socket, p[ids].copy()))
        _write(items, p)
    mesh.update()
    try:
        yield
    finally:
        for items, (saved, plain) in zip(_all(mesh), before, strict=True):
            p = _read(items)
            p[ids] = saved + (p[ids] - plain)
            _write(items, p)
        mesh.update()



def _trim(obj, cache, cfg):
    """윤곽용 뒤집힌 외피만 안와보다 한 줄 넓게 잘라 낸다. 실제 피부의 사각망은 유지한다."""
    import bmesh

    mesh = obj.data
    if len(mesh.vertices) != int(cache["ink_expected"]):
        raise ValueError(obj.name+"의 윤곽 대응이 바뀌었습니다.")
    p = _read(mesh.vertices)
    local = p * 1.e3
    local[:,0] = np.abs(local[:,0])
    d = np.linalg.norm(local - [cfg["c"][0],-cfg["c"][1],cfg["z"]],axis=1)
    cut = d < cfg["r"] + 2.4
    cut[cache["ink_ids"]] = True
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        remove = [bm.verts[int(i)] for i in np.flatnonzero(cut)]
        bmesh.ops.delete(bm,geom=remove,context="VERTS")
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm,geom=loose,context="VERTS")
        stray = [e for e in bm.edges if not e.link_faces]
        if stray:
            bmesh.ops.delete(bm,geom=stray,context="EDGES")
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
    obj["외곽선"] = "눈 주위의 반전 윤곽을 안와 가장자리 뒤에서 마감"


def _soft_skin(ctx, cfg):
    """눈을 감싸는 깊은 피부는 안구와 같은 거리로 지지하고 볼 쪽에서 원래 표정으로 이어 준다."""
    obj = ctx.objects[cfg["body"]]
    mesh = obj.data
    base = _read(mesh.vertices)
    p = base*1.e3
    p[:,0] = np.abs(p[:,0])
    clearance = np.linalg.norm(p - [cfg["c"][0],-cfg["c"][1],cfg["z"]], axis=1)-cfg["r"]
    u = np.clip((clearance-1.82)/6.05,0.,1.)
    factor = (u*u*(3.-2.*u))[:,None]
    roles = ctx.plan["form"]["expressions"]
    for name in {key for role in roles.values() for key in role.get(obj.name,[])}:
        items = mesh.shape_keys.key_blocks[name].data
        q = _read(items)
        mask = u<1.
        q[mask] = base[mask] + (q[mask] - base[mask])*factor[mask]
        _write(items, q)
    mesh.update()


def _speech(ctx):
    """입의 공동을 막는 피부를 확인하고 앞쪽 색면과 맞닿은 립 열에만 여유를 배분한다."""
    from mathutils.bvhtree import BVHTree
    from . import mouth

    form = ctx.plan["form"]
    parts = form["refinement"]["oral"]
    skin, rim, inside = [ctx.objects[k].data for k in
                         (parts["skin"], parts["rim"][0], parts["inside"][0])]
    roles = form["expressions"]
    order = [k for k in ("open","smile","press","corner","pucker","thrust","cheek") if k in roles]
    def mm(points):
        return _read(points)[:,[0,2,1]].astype(float)*[1.e3,1.e3,-1.e3]
    def collect(mesh, name):
        p = mm(mesh.vertices)
        blocks = mesh.shape_keys.key_blocks
        columns = np.zeros((len(order), *p.shape))
        for j, role in enumerate(order):
            for key in roles[role].get(name,[]):
                columns[j] += mm(blocks[key].data)-p
        return p, columns
    base, keys = collect(skin,parts["skin"])
    strip, dye = collect(inside,parts["inside"][0])
    lip = mm(rim.vertices)
    # 실제 정점의 X가 같은 대응을 찾는다. 인물마다 단면 순서와 지지 열 수가 다르다.
    anchor = np.unique(np.round(strip[:,0], 4))
    if len(anchor)<7 or len(anchor)>132:
        raise ValueError("입 안쪽 색면의 세로 단면을 확인하세요.")
    station = np.argmin(abs(anchor-strip[:,0,None]),axis=1)
    own = (abs(base[:,0])<np.abs(strip[:,0]).max()+42) & (abs(base[:,1]-np.median(strip[:,1]))<46) & (base[:,2]>0.)
    skin.calc_loop_triangles()
    tri = np.asarray([t.vertices[:] for t in skin.loop_triangles])
    tri = tri[own[tri].all(1)]
    active, inv = np.unique(tri, return_inverse=True)
    faces = inv.reshape(-1,3).tolist()
    trials = list(mouth.levels(order))
    for amount in (.25,.50,.75):
        trials.append({k:(1. if k in ("open","thrust") else amount if k=="corner" else 0.) for k in order})
    a = np.array([[r[k] for k in order]for r in trials])
    samples = []
    for row in a:
        b = base[active]+np.einsum("i,ijk->jk",row,keys[:,active,:])
        surface = BVHTree.FromPolygons(b.tolist(),faces,all_triangles=True)
        p = strip+np.einsum("i,ijk->jk",row,dye)
        distance = mouth.clearance(surface,p,260.,360.)
        if not np.isfinite(distance).all():
            raise ValueError("입술 지지면을 벗어난 점이 있습니다.")
        borders = np.full(len(anchor),np.inf)
        np.minimum.at(borders,station,distance)
        samples.append(borders)
    if min(samples[0])<=.002:
        # 원래 구강 깊이가 있는 형식에는 표면 도료용 전진 보정을 사용하지 않는다.
        return
    preference = np.array([float(bool(roles[k].get(parts["inside"][0]))) for k in order])
    target = np.minimum(.095,samples[0]*.9)
    change = mouth.share_depth(a, samples, target, preference=preference)
    if not np.max(change):
        return
    # 뾰족한 이상점에만 여유가 몰리지 않도록 주변 2 mm로 펴고 뒤쪽 지지는 피부에 남긴다.
    kernel = np.exp(-.5*((anchor-anchor[:,None])/1.68)**2)
    smooth = np.max(change[:,:,None]*kernel,axis=1)
    if np.max(smooth)>1.15:
        raise ValueError("키당 1.15 mm를 넘는 입술 수정은 먼저 원래 조형을 검토하세요. "+str(smooth.max()))
    ref = np.vstack([strip,strip[0],strip[-1]])
    nearest = np.empty(len(lip))
    for start in range(0,len(lip),200):
        dif = lip[start:start+200,None,:]-ref[None,:,:]
        nearest[start:start+200] = np.sqrt(np.min((dif*dif).sum(2),axis=1))
    fade = np.clip((4.5-nearest)/3.6,0.,1.)
    for i, role in enumerate(order):
        if not np.max(smooth[i]):
            continue
        for mesh, name, amount in ((inside,parts["inside"][0],smooth[i,station]),
             (rim,parts["rim"][0],np.interp(lip[:,0],anchor,smooth[i])*fade)):
            labels = roles[role][name]
            if len(labels)!=1:
                raise ValueError("열별 입술 보정은 단일 키를 지정하세요.")
            items = mesh.shape_keys.key_blocks[labels[0]].data
            points = _read(items)
            points[:,1] -= amount*.001
            _write(items,points)
            mesh.update()
    ctx.objects[parts["inside"][0]]["색면 최대 전진 mm"] = float(np.max(smooth))


def _center(ctx, cfg):
    """같은 인물의 시선 본을 이동하고 부모·꼬리 방향과 나머지 본을 보존한다."""
    import bpy
    from mathutils import Vector

    rig = ctx.rig
    view = bpy.context.view_layer
    view.update()
    previous = view.objects.active
    selected = rig.select_get()
    rig.select_set(True)
    view.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for side, sign in (("L", 1), ("R", -1)):
            bone = rig.data.edit_bones[ctx.plan["gaze"]["eyes"][side]["bone"]]
            length = bone.tail - bone.head
            bone.use_connect = False
            bone.use_deform = True
            target = Vector((sign*cfg["c"][0], -cfg["c"][1], cfg["z"])) * .001
            bone.head = rig.matrix_world.inverted() @ target
            bone.tail = bone.head + length
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        rig.select_set(selected)
        view.objects.active = previous
        view.update()


def _remove(ctx, name):
    """별도 제작 장면의 교체 대상 한 개만 비운다."""
    import bpy

    if name not in ctx.objects:
        return
    obj = ctx.objects.pop(name)
    mesh = obj.data
    materials = list(mesh.materials)
    for pin in list(ctx.pins):
        if ctx.pins[pin].get("part") == name:
            del ctx.pins[pin]
    bpy.data.objects.remove(obj, do_unlink=True)
    if not mesh.users:
        bpy.data.meshes.remove(mesh)
    for mat in materials:
        if mat is not None and not mat.users:
            bpy.data.materials.remove(mat)


def replace_outline(ctx, name, part):
    _remove(ctx, name)
    part.attach(ctx)


def _paint(mesh, rgb, normals):
    mesh.normals_split_custom_set_from_vertices(normals.tolist())
    attr = mesh.color_attributes.new("Pigment", "BYTE_COLOR", "POINT")
    colors = np.c_[rgb, np.ones(len(rgb))].astype("f4")
    attr.data.foreach_set("color", colors.ravel())
    mesh.color_attributes.active_color = attr
    mesh.color_attributes.render_color_index = mesh.color_attributes.active_color_index
    tree = mesh.materials[0].node_tree
    tree.nodes.clear()
    pigment = tree.nodes.new("ShaderNodeVertexColor")
    pigment.layer_name = attr.name
    pigment.location = (-290, 0)
    shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
    shader.inputs["Roughness"].default_value = .74
    shader.inputs["Specular IOR Level"].default_value = .045
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    out.location = (320, 0)
    tree.links.new(pigment.outputs["Color"], shader.inputs["Base Color"])
    tree.links.new(shader.outputs["BSDF"], out.inputs["Surface"])


def _lids(ctx, cfg, data, side):
    from scripts.gaze.blender import add_lids

    g = ctx.plan["gaze"]
    for tag in ("rim", "lash", "fold"):
        if not cfg.get(tag):
            continue
        name = cfg[tag] + side
        _remove(ctx, name)
        prefix = tag + side + "_"
        obj = ctx.mesh(name, data[prefix+"base"], data[prefix+"faces"], "#ffffff")
        _paint(obj.data, data[prefix+"color"], data[prefix+"normal"])
        ctx.bind(name, g["head"])
        obj.modifiers[-1].use_deform_preserve_volume = False
        row = g["lids"][name][side]
        keys = [*row["blink"], row["up"], row["down"]]
        states = ("quarter", "half", "last", "closed", "up", "down")
        add_lids(ctx, name, {k:data[prefix+v] for k, v in zip(keys, states, strict=True)})
        obj["가동"] = "감기 0·25·50·75·100%의 인접한 두 자세만 보간. 수직 추종은 첫 감기까지."


def _forehead(ctx, cfg):
    from mathutils.bvhtree import BVHTree

    points, faces = [], []
    for name in ctx.plan["gaze"]["skin"]:
        ob = ctx.objects[name]
        mesh = ob.data
        mesh.calc_loop_triangles()
        start = len(points)
        points.extend(ob.matrix_world @ v.co for v in mesh.vertices)
        faces.extend(tuple(start + i for i in t.vertices) for t in mesh.loop_triangles)
    return BVHTree.FromPolygons(points, faces, all_triangles=True)


def _against(tree, target, gap, start):
    """사선으로 만나는 이마와 눈두덩 경계에서 바깥쪽 등거리면을 찾는다."""
    try:
        return brows.project(tree,target,gap,start)
    except ValueError:
        hit, n, _, _ = tree.ray_cast((target[0],start,target[2]),(0.,1.,0.))
        if hit is None:
            raise ValueError("이마 경계에 없는 눈썹 표본 "+str(target))
        q = np.asarray(hit, dtype=float)
        lo, hi = float(hit[1])-.0045, float(hit[1])
        for _ in range(24):
            q[1] = (lo+hi)*.5
            if tree.find_nearest(q.tolist())[3] >= gap:
                lo = q[1]
            else:
                hi = q[1]
        q[1] = lo
        if abs(tree.find_nearest(q.tolist())[3]-gap)>1.e-6:
            raise ValueError("눈썹 지지 위치가 이마의 범위를 벗어납니다.")
        return q


def _arc(ctx, cfg, side, tree):
    """띠의 각 단면을 묶고 지지면 법선에서 같은 거리로 투영한다."""
    obj = ctx.objects[cfg["brow"]+side]
    p = np.asarray([obj.matrix_world @ v.co for v in obj.data.vertices])
    sign = 1 if side == "L" else -1
    # 각 열의 위아래가 동일한 경도를 공유하는 눈썹 격자에서 중심선의 누적 길이를 구한다.
    stations, inverse, counts = np.unique((sign*p[:,0]).round(6), return_inverse=True, return_counts=True)
    inverse = inverse.reshape(-1)
    if len(stations) < 3 or min(counts) < 2:
        raise ValueError(obj.name+" 눈썹 단면 대응이 필요합니다.")
    center = np.stack([p[inverse==i].mean(0) for i in range(len(stations))])
    lengths = np.r_[0., np.cumsum(np.linalg.norm(np.diff(center,axis=0), axis=1))]
    along = (lengths / lengths[-1])[inverse]
    gap = cfg.get("browGap", .52)*.001
    start = float(p[:,1].min() - .1)
    def layer(key):
        return np.array([_against(tree, v, gap, start) for v in key])
    q = layer(p)
    def label(i):
        return "Rest" if not i else ("Up" if i>0 else "Down")+str(abs(i))
    positions = {}
    for i in range(-2,3):
        for j in range(-2,3):
            if not i and not j:
                continue
            key = f"Brow_In{label(i)}_Tail{label(j)}_{side}"
            trial = brows.shape(q,side,i/2,j/2,along=along,up=cfg["browLift"],
                                down=cfg["browDrop"],falling=cfg["falling"],
                                contour="center",arch=cfg.get("arch",.026))
            positions[key] = layer(trial)
    inv = np.asarray(obj.matrix_world.inverted())
    def local(x):
        return x @ inv[:3,:3].T + inv[:3,3]
    _write(obj.data.vertices, local(q))
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    else:
        _write(obj.data.shape_keys.key_blocks[0].data, local(q))
    for key, values in positions.items():
        block = obj.shape_key_add(name=key, from_mix=False)
        _write(block.data, local(values))
        block.value = 0.
    obj.data.update()
    obj["가동"] = "미간·꼬리 독립, 각 방향 두 단계. 이웃 표본을 보간한다."

def _install(ctx, cfg, data):
    import bpy
    from scripts.gaze.blender import attach, check

    for side in ("L", "R"):
        eye = ctx.plan["gaze"]["eyes"][side]
        name = eye["part"]
        _remove(ctx, name)
        obj, vertex = attach(ctx, side, cfg["r"]*.001, np.asarray(cfg["iris"])*.001,
                             lambda uv, xyz: data["pigment_"+side], segments=120, rings=45)
        obj.modifiers[-1].use_deform_preserve_volume = False
        obj["가동"] = eye["bone"]+" · 홍채와 흰자가 같은 구면에서 함께 회전"
        ctx.pin(cfg["mark"]+side, name, int(vertex))
        _lids(ctx, cfg, data, side)
    bpy.context.view_layer.update()
    tree = _forehead(ctx, cfg)
    for side in ("L", "R"):
        _arc(ctx, cfg, side, tree)
    bpy.context.view_layer.update()
    check(ctx)


def settings(file):
    src = Path(file).resolve().parent
    cfg = json.loads((src/"optics.json").read_text(encoding="utf8"))
    with np.load(src/"eyelids.npz", allow_pickle=False) as z:
        return cfg, dict(z)


def draft(ctx, file):
    cfg, data = settings(file)
    _center(ctx, cfg)
    _shift(ctx.objects[cfg["body"]], data, "body")
    _soft_skin(ctx, cfg)
    _speech(ctx)
    if cfg["ink"] in ctx.objects:
        _trim(ctx.objects[cfg["ink"]], data, cfg)
    _install(ctx, cfg, data)


def complete(ctx, file, finish):
    """선발된 하관을 마감하고 그 위에서 새로 생긴 윤곽과 부속만 맞춘다."""
    import bpy
    from scripts.gaze.blender import check

    cfg, data = settings(file)
    with _support(ctx.objects[cfg["body"]], data):
        finish(ctx)
    _trim(ctx.objects[cfg["ink"]], data, cfg)
    _speech(ctx)
    if not ctx.objects[cfg["eye"]+"L"].get("가동"):
        _install(ctx, cfg, data)
    if ctx.plan.get("uv_required"):
        from .ocular_uv import assign
        assign(ctx,cfg)
    bpy.context.view_layer.update()
    check(ctx)

def facial_normals(ctx, file):
    """바탕을 안쪽으로 접을 때 움직인 부분의 빛 방향만 원래 각도와 다시 맞춘다.

    Blender가 맞춤 법선을 국소 면 방향으로 저장하는 까닭에 원래 입 주변 조형이 끝나고
    정점들이 최종 위치로 돌아온 뒤 한 번 더 지정한다. 다른 영역은 그때의 법선을 그대로 쓴다.
    """
    src = Path(file).resolve().parent
    cfg = json.loads((src/"optics.json").read_text(encoding="utf8"))
    mesh = ctx.objects[cfg["body"]].data
    with np.load(src/"eyelids.npz",allow_pickle=False) as z:
        ids=z["body_ids"]
    with np.load(src.parent/"reference/eye_fields.npz",allow_pickle=False) as z:
        original=z["normal"][:,[0,2,1]]*[1.,-1.,1.]
    if original.shape!=(len(mesh.vertices),3):
        raise ValueError("원래 빛 방향과 바탕 정점 수가 다릅니다.")
    edges = np.empty((len(mesh.edges),2),np.int32)
    mesh.edges.foreach_get("vertices",edges.ravel())
    selected = np.zeros(len(mesh.vertices),bool)
    selected[ids]=True
    for _ in range(2):
        selected[edges[selected[edges].any(axis=1)].ravel()]=True
    loops = np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",loops)
    current = np.empty((len(loops),3),np.float32)
    mesh.corner_normals.foreach_get("vector",current.ravel())
    mask = selected[loops]
    current[mask] = original[loops[mask]]
    mesh.normals_split_custom_set(current.tolist())
    mesh.update()


def skin_finish(ctx,file,*,pads=None):
    """관자놀이와 입가의 인접한 표면에 원래 피부의 3차원 방향과 색을 이어 준다."""
    cfg=json.loads((Path(file).resolve().parent/"optics.json").read_text("utf8"))
    src=Path(file).resolve().parent
    with np.load(src.parent/"reference/eye_fields.npz",allow_pickle=False) as base:
        points=base["body_points"].astype(float)
        colors=base["colors"]
        normal=base["normal"][:,[0,2,1]]*[1.,-1.,1.]
    def smooth(x):
        u=np.clip(x,0.,1.)
        return u*u*(3.-2.*u)

    def apply(mesh,vertices,strength,sigma):
        indices=np.flatnonzero(strength>.00001)
        if len(indices)==0:
            return
        targets=vertices[indices]
        selected=(points>=targets.min(0)-sigma*4).all(1)&(points<=targets.max(0)+sigma*4).all(1)
        cloud=points[selected]
        rgb=mesh.color_attributes.active_color
        if not len(cloud) or not rgb or rgb.domain!="POINT":
            raise ValueError("피부 지지점과 표면 정점색을 확인하세요.")
        tone=np.empty((len(rgb.data),4),dtype="f4")
        rgb.data.foreach_get('color',tone.ravel())
        corners=np.empty(len(mesh.loops),dtype="i4")
        mesh.loops.foreach_get('vertex_index',corners)
        now=np.empty((len(mesh.loops),3),dtype="f4")
        mesh.corner_normals.foreach_get('vector',now.ravel())
        guide=np.zeros((len(mesh.vertices),3))
        for start in range(0,len(indices),192):
            ids=indices[start:start+192]
            locations=targets[start:start+192]
            distance=((locations[:,None,:]-cloud[None,:,:])/sigma)**2
            w=np.exp(-.5*distance.sum(axis=2))
            if w.sum(1).min()<1.e-9:
                raise ValueError("피부와 너무 먼 표면입니다.")
            w/=w.sum(1,keepdims=True)
            guide[ids]=w@normal[selected]
            tint=w@colors[selected]
            tone[ids,:3]+=(tint-tone[ids,:3])*strength[ids,None]
        guide/=np.maximum(1.e-8,np.linalg.norm(guide,axis=1,keepdims=True))
        now+=(guide[corners]-now)*strength[corners,None]
        now/=np.maximum(np.linalg.norm(now,axis=1,keepdims=True),1.e-8)
        mesh.normals_split_custom_set(now.tolist())
        rgb.data.foreach_set('color',tone.ravel())
        mesh.update()

    def mm(mesh):
        return _read(mesh.vertices)[:,[0,2,1]]*[1000.,1000.,-1000.]-[0.,cfg["z"],0.]
    for side in ("L","R"):
        mesh=ctx.objects[cfg["rim"]+side].data
        pos=mm(mesh)
        dist=np.abs(pos[:,0])-cfg["span"][1]
        strength=smooth((dist+1.)/(cfg["r"]*.263))
        apply(mesh,pos,strength,cfg["r"]*.224)
    for key,left,length in pads or []:
        mesh=ctx.objects[key].data
        pos=mm(mesh)
        strength=np.zeros(len(pos))
        for a,b in left:
            if not 0<=a<b<=len(pos):
                raise ValueError("입술과 지지면의 경계를 확인하세요.")
            strength[a:b]=smooth((np.abs(pos[a:b,0])/length-.58)/.36)
        apply(mesh,pos,strength,7.0)


def lid_falloff(home,pose,center,radius,edges,grid=None):
    """안구 앞의 입체 접힘은 유지하고, 이마·광대로 이어지는 행은 원래 자세에 머무르게 한다."""
    start,end=edges
    if not 0.<=start<end<=1. or end-start<.25 or not np.isfinite(radius) or radius<=0.:
        raise ValueError("눈꺼풀의 움직임을 줄일 범위와 반지름을 확인하세요.")
    meta=grid or dict(rows=27,width=160,inner=3)
    rows,width,inner=(meta[k]for k in ("rows","width","inner"))
    if home.shape!=(rows*width,3) or pose.shape!=home.shape or not np.isfinite([home,pose]).all() or not 0<inner<rows-1:
        raise ValueError("안검의 안단과 피부 행 구성을 확인하세요.")
    level=(np.arange(len(home))//width-inner)/(rows-1-inner)
    t=np.clip((end-level)/(end-start),0.,1.)
    gain=(t*t*(3.-2.*t))[:,None]
    actual=home+(pose-home)*gain
    # 보간된 두 표면 사이의 현이 구면 안으로 향하지 않게 한다. 끝점은 다시 만들지 않는다.
    moving=(t>0.)&(t<1.)
    radial=actual[moving]-center
    length=np.linalg.norm(radial,axis=1)
    if np.any(length<1.e-6):
        raise ValueError("눈꺼풀의 중심 거리가 유효하지 않습니다.")
    actual[moving]+=radial*np.maximum(0.,(radius+.00084)/length-1.)[:,None]
    actual[t==1.]=pose[t==1.]
    return actual


def settle_lids(ctx,file,edges):
    """표정 키의 외곽을 완화한다. 중립, 속눈썹과 안구 회전은 그대로 둔다."""
    cfg=json.loads((Path(file).resolve().parent/"optics.json").read_text("utf8"))
    for side,sign in (("L",1.),("R",-1.)):
        from scripts.fullbody import eye_part
        key=eye_part(cfg,side)
        grid=ctx.plan.get("integration",{}).get("eyelids",{}).get(side)
        obj=ctx.objects[key]
        signature="외곽 감기 구간"+(side if grid else "")
        if obj.get(signature):
            raise ValueError("눈꺼풀의 외곽을 이미 조정했습니다.")
        rows=ctx.plan["gaze"]["lids"][key][side]
        center=np.array([sign*cfg["c"][0],-cfg["c"][1],cfg["z"]])/1000.
        blocks=obj.data.shape_keys.key_blocks
        neutral=_read(blocks[0].data)
        for label in [*rows["blink"],rows["up"],rows["down"]]:
            pose=_read(blocks[label].data)
            area=slice(grid['start'],grid['start']+grid['rows']*grid['width']) if grid else slice(None)
            pose[area]=lid_falloff(neutral[area],pose[area],center,cfg["r"]*.001,edges,grid)
            _write(blocks[label].data,pose)
        obj[signature]=list(edges)
        obj.data.update()
