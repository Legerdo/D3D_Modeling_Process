"""GLB에서 실제 뼈와 모프를 적용해 안구와 피부의 교차·가림을 검사한다. Blender 전용."""

from collections import OrderedDict

import numpy as np
from mathutils.bvhtree import BVHTree

from ..appearance import motion
from ..base import need, digest
from .contract import SIDES, sweep, required
from .states import inspect, controls


def _surface(glb, part, state):
    mats, weights = state
    items = glb.parts[part]
    matrix = glb.transform_for(items[0].node, mats)
    keys = dict(zip(items[0].targets, weights.get(str(items[0].node), []), strict=True))
    points = [glb.sample(p, keys, matrices=matrix, normals=False)[0] for p in items]
    return np.vstack(points)*1000


def _tree(x, tri):
    return BVHTree.FromPolygons(x.tolist(), tri, all_triangles=True)


def _skin_index(tri, factory=_tree):
    """한 측정에서 순서가 고정된 피부와 눈꺼풀만 공유한다. 안구와 국소 면은 매번 계산한다."""
    recent = OrderedDict()

    def lookup(points):
        a = np.ascontiguousarray(points)
        # 큰 피부일 때 이전 자세들을 무제한 보관하지 않는다. BVH 크기는 보수적 추정치다.
        charge = a.nbytes + len(a)*32 + len(tri)*144
        capacity = min(18, (256 << 20) // max(1, charge))
        if capacity < 2:
            return factory(a, tri)
        key = (a.dtype.str, a.shape, a.tobytes())
        if key in recent:
            recent.move_to_end(key)
            return recent[key]
        while len(recent) >= capacity:
            recent.popitem(last=False)
        recent[key] = factory(a, tri)
        return recent[key]

    return lookup


def _connectivity(x, f, closed):
    # 이미 단일 본과 모프가 검증된 안구에 한해 UV 분할 위치로 기하 연결만 재구성한다.
    _, ids = np.unique(x.round(5), axis=0, return_inverse=True)
    tri = ids.reshape(-1)[f]
    e = np.concatenate([tri[:, [j, (j+1)%3]] for j in range(3)])
    pairs, n = np.unique(np.sort(e, axis=1), axis=0, return_counts=True)
    need(not np.any(e[:, 0] == e[:, 1]) and n.max() <= 2 and len(np.unique(e, axis=0)) == len(e),
         "안구의 면 중복·방향 또는 퇴화 오류")
    if closed:
        need(n.min() == 2 and len(np.unique(tri))-len(pairs)+len(tri) == 2,
             "구형 안구를 열어 두었거나 별도 홍채 판이 남았습니다.")
    v = np.arange(len(np.unique(tri)))
    need(tri.max() < len(v) and len(np.unique(ids)) == len(v), "사용하지 않는 안구 정점")
    for _ in range(len(v)):
        old = v.copy()
        np.minimum.at(v, e[:, 0], v[e[:, 1]])
        np.minimum.at(v, e[:, 1], v[e[:, 0]])
        v = v[v]
        if np.array_equal(old, v):
            break
    need(np.all(v == v[0]), "안구와 홍채가 서로 다른 표면입니다.")


def _hit(tree, start, direction):
    z = tree.ray_cast(start, direction)
    return z[3] if z[0] is not None else float("inf")


def _window(ball, skin, center, radius, marker, angle):
    """저해상도 격자는 노출 유무를, 별도 중앙 광선은 홍채 표식의 가림을 판독한다."""
    a = np.radians(angle)
    ex = np.array([np.cos(a), 0., -np.sin(a)])
    away = np.array([np.sin(a), 0., np.cos(a)])
    normal = -away
    start = center + away * (radius * 6.)
    open_count, hole = 0, 0
    for dx, dy in GRID:
        origin = start + ex*(dx*radius)
        origin[1] += dy*radius
        end = _hit(skin, origin, normal)
        pupil = _hit(ball, origin, normal)
        if pupil < end:
            open_count += 1
        elif not np.isfinite(end):
            hole += 1
    ray = marker + away * (radius*6.)
    distance = _hit(ball, ray, normal)
    center_seen = (distance < _hit(skin, ray, normal) and abs(distance-6*radius) < .01)
    return dict(visible=open_count, marker=bool(center_seen), empty_rays=hole)


GRID = [(float(x), float(y)) for x in np.linspace(-1., 1., 33)
        for y in np.linspace(-1., 1., 33) if x*x+y*y <= 1.]


def _rim_ids(xyz, center, radius, marker, sphere):
    """중립의 앞쪽 피부만 탐색한다. 눈꺼풀이 닫혀도 같은 표본을 추적한다."""
    q = xyz - center
    d = np.linalg.norm(q, axis=1)
    front = np.flatnonzero((q[:, 2] >= 0) & (d < 1.6*radius))
    radial = xyz[front] - marker
    angle = np.arctan2(radial[:, 1], radial[:, 0])
    cells = np.floor((angle+np.pi)*8/np.pi).astype(int) % 16
    result = []
    for i in range(16):
        ids = front[cells == i]
        if len(ids):
            order = ids[np.argsort(np.abs(d[ids]-radius))[:8]]
            index = min(order, key=lambda k:sphere.find_nearest(xyz[k].tolist())[3])
            result.append(int(index))
    return result


def _rim(xyz, ids, sphere):
    distances = [float(sphere.find_nearest(xyz[k].tolist())[3]) for k in ids]
    return dict(sectors=len(ids), min_mm=min(distances, default=None),
                max_mm=max(distances, default=None), gaps_mm=distances)


def measure(glb, g):
    rig = inspect(glb, g)
    base = motion.state(glb, {})
    sources, faces = {}, {}
    for name in sorted(required(g)):
        sources[name], faces[name] = glb.surface(name)
        sources[name] *= 1000
    eyelids = sorted(set(g["skin"]) | set(g["lids"]))
    wall = []
    offset = 0
    for name in eyelids:
        wall.append(faces[name]+offset)
        offset += len(sources[name])
    wall = np.vstack(wall).tolist()
    skin_at = _skin_index(wall)
    neutral_skin = np.vstack([sources[n] for n in g["skin"]])
    facts = {}
    for k in SIDES:
        eye = g["eyes"][k]
        name = eye["part"]
        x, f = sources[name], faces[name]
        center = base[0][rig[1][k]][:3, 3]*1000
        r = np.linalg.norm(x-center, axis=1)
        solid = eye["shape"] == "sphere"
        _connectivity(x, f, solid)
        need(r.max() > 1.e-5 and (not solid or r.max()-r.min() < .005),
             f"{name} 회전 중심과 정점 반경 불일치. 비구면은 profile로 검사하세요.")
        px, py = np.array(eye["iris_xz_m"])*1000
        surface = _tree(x, f.tolist())
        ray = surface.ray_cast([px, py, center[2]+2.*r.max()], [0.,0.,-1.])
        need(ray[0] is not None and ray[0].z > center[2], name+" 홍채 기준점이 안구 앞면을 벗어납니다.")
        facts[k] = dict(center_mm=center.tolist(), radius_mm=[float(r.min()), float(r.max())],
                        marker_mm=list(ray[0]), shape=eye["shape"],
                        skin_order=g["skin"], rim_indices=_rim_ids(neutral_skin, center, r.max(), ray[0], surface))
    distance = np.linalg.norm(np.subtract(facts["L"]["center_mm"], facts["R"]["center_mm"]))
    failures, observations = [], []
    if all(facts[s]["shape"] == "sphere" for s in SIDES):
        if distance < sum(facts[s]["radius_mm"][1] for s in SIDES)-.002:
            failures.append("양쪽 안구가 겹칩니다.")
    rows = []
    for x, y, blink in sweep(g):
        state = motion.state(glb, controls(glb, g, x, y, blink, rig))
        # 안구가 실제로 보이는지 확인할 때도 등록한 피부와 속눈썹을 모두 사용한다.
        surface = {name:_surface(glb, name, state) for name in eyelids}
        skin = skin_at(np.vstack(list(surface.values())))
        contact = np.vstack([surface[n] for n in g["skin"]])
        row = dict(input=[x,y,blink], eyes={})
        balls = []
        for k in SIDES:
            fact = facts[k]
            center = np.array(fact["center_mm"])
            radius = fact["radius_mm"][1]
            kind = fact["shape"]
            key = g["eyes"][k]["part"]
            idx = rig[1][k]
            delta = state[0][idx] @ np.linalg.inv(base[0][idx])
            eye = _surface(glb, key, state)
            expected = (sources[key]-center) @ delta[:3, :3].T + center
            need(np.max(np.linalg.norm(eye-expected, axis=1)) < .002,
                 key+" 실제 가동과 회전 중심 불일치")
            marker = delta[:3,:3] @ (np.array(fact["marker_mm"])-center)+center
            sphere = _tree(eye, faces[key].tolist())
            balls.append(sphere)
            gap = float(skin.find_nearest(center.tolist())[3]-radius)
            # 구는 외접 반경으로 보수적으로 검사하고, 비구면은 돌린 뒤에 실제 면을 다시 비교한다.
            crosses = gap < -.002 if kind == "sphere" else bool(sphere.overlap(skin))
            views = {}
            for yaw in (0,45,60,90):
                views[str(yaw)] = _window(sphere, skin, center, radius, marker, yaw if k=="L" else -yaw)
            values = dict(marker_mm=marker.tolist(), sphere_margin_mm=gap, crosses=crosses, views=views,
                          rim=_rim(contact, fact["rim_indices"], sphere))
            where = f"{k} ({x:g}, {y:g}, {blink:g})"
            if crosses:
                failures.append(where+" 안구와 눈 주위 면 교차")
            if blink == 0 and not views["0"]["marker"]:
                failures.append(where+" 정면 홍채 기준점이 가려졌습니다.")
            if blink == 1 and any(v["visible"] for v in views.values()):
                failures.append(where+" 폐안 뒤 안구 노출")
            if blink == 0 and x == y == 0 and not views["0"]["visible"]:
                failures.append(where+" 정면에 열린 눈이 없습니다.")
            if blink == 0 and x == 0 and y:
                # 윗눈꺼풀·아랫눈꺼풀 명령을 실제 표면의 세로 변위와 대조한다.
                moved = []
                for nm in g["skin"]:
                    if "up" not in g["lids"].get(nm, {}).get(k, {}):
                        continue
                    d = surface[nm] - sources[nm]
                    zone = np.linalg.norm(sources[nm]-center, axis=1) <= radius*1.5
                    moved.extend((np.sign(y)*d[zone, 1]).tolist())
                indices = fact["rim_indices"]
                heights = neutral_skin[indices,1]-fact["marker_mm"][1]
                delta_z = contact[indices,1]-neutral_skin[indices,1]
                for label, zone in (("upper", heights>0), ("lower", heights<0)):
                    values[label+"_mm"] = float(np.median(delta_z[zone])) if zone.any() else None
                values["follow_mm"] = max(moved, default=0.)
                if values["follow_mm"] <= .0001:
                    failures.append(where+" 상하 눈꺼풀 추종이 관찰되지 않습니다.")
            if blink == 0 and (x or y):
                shift = marker - fact["marker_mm"]
                if (x and x*shift[0] <= 0) or (y and y*shift[1] <= 0):
                    failures.append(where+" 홍채가 지시한 방향으로 움직이지 않습니다.")
            row["eyes"][k] = values
        if any(facts[k]["shape"] == "profile" for k in SIDES) and balls[0].overlap(balls[1]):
            failures.append(f"좌우 비구면 교차 ({x:g}, {y:g}, {blink:g})")
        rows.append(row)
    need(rows[0]["input"] != rows[-1]["input"], "가동 범위 누락")
    neutral = next(r for r in rows if r["input"] == [0,0,0])
    need(rows[-1]["eyes"] == neutral["eyes"], "안구 중립 복귀 불일치")
    for k in SIDES:
        checks = [q["eyes"][k]["rim"] for q in rows]
        follow = [q for q in rows if "upper_mm" in q["eyes"][k]]
        if any(q["eyes"][k]["upper_mm"] is None or q["eyes"][k]["upper_mm"]*q["input"][1] <= 0.
               for q in follow):
            observations.append(k+" 위 눈꺼풀의 대표점이 시선 방향을 따르는지 확인하세요.")
        if any(a["sectors"] < 4 for a in checks):
            observations.append(k+" 눈꺼풀 부근 피부 표본이 부족합니다. 안쪽 단면을 확인하세요.")
        if facts[k]["shape"] == "profile":
            observations.append(k+" 비구면은 겹침과 별도로 눈머리·눈꼬리의 틈과 절단면 노출을 확인하세요.")
    return dict(asset=glb.sha, contract=digest(g), geometry=facts, rays_per_view=len(GRID),
                rows=rows, failures=failures, review=observations, passed=not failures)
