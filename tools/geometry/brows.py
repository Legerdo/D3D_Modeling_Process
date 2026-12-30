"""분리된 좌우 눈썹을 이마에 다시 맞춘 절대 표본과 가중치. Blender 월드 미터."""

import numpy as np


def _points(points):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not len(p) or not np.isfinite(p).all():
        raise ValueError("유한한 눈썹 점 (N,3)이 필요합니다.")
    return p


def weights(mapping, inner, tail, steps):
    """한쪽 눈썹에서 주변 격자 자세만 보간한다. 중립은 Basis가 담당한다."""
    if type(steps) is not int or not 1 <= steps <= 4 or not -1 <= inner <= 1 or not -1 <= tail <= 1:
        raise ValueError("눈썹 이동량은 -1~1, 방향별 표본 수는 1~4입니다.")
    return {name: max(0.,1.-steps*abs(inner-a))*max(0.,1.-steps*abs(tail-b))
            for name,a,b in mapping}


def soften_peak(points, along, inner, tail, strength, *, contour="center"):
    """미간이 올라가고 꼬리가 처지는 조합에서만 중립 아치의 잔여 봉우리를 줄인다.

    같은 단면의 점은 같은 along 값이어야 한다. 상하 폭은 보존하고 높이만 함께 옮긴다.
    contour는 중심선(center) 또는 윗선(upper) 기준이다.
    """
    p = _points(points)
    t = np.asarray(along,dtype=float)
    if contour not in ("center","upper") or not 0 <= strength <= 1 or t.shape != (len(p),):
        raise ValueError("미간 곡선의 기준·강도·흐름을 확인하세요.")
    if not np.isfinite(t).all() or np.min(t)<0 or np.max(t)>1 or not -1<=inner<=1 or not -1<=tail<=1:
        raise ValueError("눈썹 단면 또는 제어 범위 오류")
    if strength == 0 or inner <= 0 or tail >= 0:
        return p.copy()
    stations, index = np.unique(t.round(5),return_inverse=True)
    index = index.reshape(-1)
    if len(stations)<3 or stations[0]!=0 or stations[-1]!=1:
        raise ValueError("미간 0부터 꼬리 1까지의 흐름과 중간 단면이 필요합니다.")
    top = np.full(len(stations),-np.inf)
    low = np.full(len(stations),np.inf)
    np.maximum.at(top,index,p[:,2])
    np.minimum.at(low,index,p[:,2])
    rail = top if contour=="upper" else (top+low)/2.
    # 꼬리는 그대로 두고 봉우리 높이의 일부를 안쪽 끝에 배분한다.
    rise = max(0.,float(rail[stations<=.5].max()-rail[0]))
    if rise <= 1.e-10 or rail[0] <= rail[-1]:
        return p.copy()
    start = rail[0]+.72*rise
    u = stations
    # 가운데의 완만한 둥근 선은 남기고 안쪽의 국소 최고점만 풀어 준다.
    fall = .55*u + .45*u*u*(2-u)
    desired = start + (rail[-1]-start)*fall
    amount = strength*min(1.,inner*2.)*min(1.,-tail*2.)
    q = p.copy()
    q[:,2] += amount*(desired-rail)[index]
    return q


def shape(points, side, inner, tail, *, along=None, up=(.24,.21), down=(.25,.21),
          gather=.072, arch=.033, falling=0., contour="center"):
    """실제 눈썹 폭에 대한 상대 이동. along은 미간 0, 관자놀이 1의 점별 비율이다."""
    p = _points(points)
    if side not in ("L","R") or not -1 <= inner <= 1 or not -1 <= tail <= 1:
        raise ValueError("눈썹 좌우 또는 안쪽·바깥쪽 제어 범위 오류")
    sign = 1 if side == "L" else -1
    x = sign*p[:,0]
    span = np.ptp(x)
    if span <= 1.e-8 or len(up) != 2 or len(down) != 2 or not all(
        np.isfinite(v) and v >= 0 for v in (*up,*down,gather,arch)
    ):
        raise ValueError("눈썹 폭과 이동 비율을 확인하세요.")
    t = (x-x.min())/span if along is None else np.asarray(along,float)
    if t.shape != x.shape or not np.isfinite(t).all() or t.min()<0 or t.max()>1:
        raise ValueError("눈썹 흐름은 점마다 0~1입니다.")
    u = np.clip((t-.05)/.9,0.,1.)
    u = u*u*(3.-2.*u)
    y = inner*(up if inner>=0 else down)[0]*(1.-u) + tail*(up if tail>=0 else down)[1]*u
    curve = (max(tail,0.)-1.12*max(inner,0.)+.41*min(inner,0.)-.55*min(tail,0.))*arch
    q = p.copy()
    q[:,0] += sign*span*(min(0.,inner)*gather*(1.-u)+.017*(max(0.,inner)*(1.-u)+tail*u))
    q[:,2] += span*(y+4*t*(1.-t)*curve)
    if falling and along is None:
        raise ValueError("표정의 봉우리를 조절할 때는 같은 단면에 같은 along 값을 주세요.")
    return soften_peak(q,t,inner,tail,falling,contour=contour)


def project(tree, target, gap, start_y, *, tolerance_m=2.e-7):
    """캐릭터 앞의 국소 이마 BVH를 사용한다. 단위는 m이며 -Y가 앞이다."""
    q = np.asarray(target, dtype=float)
    if not gap > 0 or not np.isfinite(gap):
        raise ValueError("양의 피부 여유가 필요합니다.")
    hit, normal, _, _ = tree.ray_cast((q[0], start_y, q[2]), (0.,1.,0.))
    if hit is None or normal.y >= -1.e-4:
        raise ValueError("목표점 앞쪽에 이마가 없거나 옆면입니다. 이동 범위를 줄여 보세요.")
    candidate = np.array(hit)
    candidate[1] -= gap / max(.3,-normal.y)
    for _ in range(12):
        pos, n, _, d = tree.find_nearest(candidate.tolist())
        if pos is None or d <= 0:
            break
        # 모서리에서는 삼각형 하나의 법선보다 최근접점에서 바깥으로 향하는 방향이 안정적이다.
        direction = (candidate-np.asarray(pos))/d
        if direction[1] >= -1.e-4 or direction@np.asarray(n) <= 0:
            break
        if abs(d-gap) <= tolerance_m:
            return np.asarray(pos)+direction*gap
        candidate[1] += (gap-d)/direction[1]
    raise ValueError("눈썹을 이마 바깥에 유지할 수 없습니다. 피부와 이동 한계를 확인하세요.")


def samples(tree, points_m, side, *, steps=2, clearance_m=None, **options):
    """눈썹 한쪽의 표본별 절대 월드 좌표를 반환한다. 기존 중립 위치와 점 순서를 유지한다."""
    p = _points(points_m)
    if type(steps) is not int or not 1 <= steps <= 4:
        raise ValueError("방향별 표본 수는 1~4입니다.")
    clearances = []
    for point in p:
        pos,n,_,d = tree.find_nearest(point.tolist())
        if pos is None or d <= 0 or (point-np.asarray(pos))@np.asarray(n) <= 0:
            raise ValueError("중립 눈썹이 피부에 묻혔습니다.")
        clearances.append(d)
    gap = np.array(clearances)
    if clearance_m is not None:
        gap = np.broadcast_to(clearance_m,gap.shape)
    grid, positions = [], {}
    start = float(p[:,1].min() - 2.*np.ptp(p[:,0]) - gap.max())
    def label(i):
        return "Up"+str(i) if i>0 else "Down"+str(-i) if i<0 else "Rest"
    for i in range(-steps,steps+1):
        for j in range(-steps,steps+1):
            if i==0 and j==0:
                continue
            a,b = i/steps,j/steps
            trial = shape(p,side,a,b,**options)
            key = f"Brow_In{label(i)}_Tail{label(j)}_{side}"
            positions[key] = np.asarray([project(tree, target, d, start)
                                         for target,d in zip(trial,gap,strict=True)])
            grid.append([key,a,b])
    return dict(mapping=grid,positions=positions,neutral_m=clearances,steps=steps)


def attach(brow, skin, side, **options):
    """기존 Blender 눈썹에 없는 키만 만든다. 피부와 눈썹은 중립의 서로 다른 메시다."""
    from mathutils.bvhtree import BVHTree
    if skin == brow:
        raise ValueError("피부와 분리된 눈썹 메시를 지정하세요.")
    if brow.data.users != 1 or abs(brow.matrix_world.determinant()) < 1.e-14:
        raise ValueError("눈썹의 공유 메시 또는 영 축척을 확인하세요.")
    keys = brow.data.shape_keys
    if keys and (not keys.use_relative or any(abs(k.value)>1.e-7 for k in keys.key_blocks[1:])):
        raise ValueError("상대 모프의 중립 상태에서 눈썹 이동을 생성하세요.")
    skin.data.calc_loop_triangles()
    tree = BVHTree.FromPolygons([skin.matrix_world@v.co for v in skin.data.vertices],
                               [t.vertices[:] for t in skin.data.loop_triangles], all_triangles=True)
    data = samples(tree,[brow.matrix_world@v.co for v in brow.data.vertices],side,**options)
    if keys and any(k.name.startswith("Brow_In") and "_Tail" in k.name for k in keys.key_blocks):
        raise ValueError("눈썹 이동 키가 이미 있습니다.")
    if not keys:
        brow.shape_key_add(name="Basis",from_mix=False)
    inv = np.asarray(brow.matrix_world.inverted())
    for name,p in data["positions"].items():
        block = brow.shape_key_add(name=name,from_mix=False)
        local = p@inv[:3,:3].T + inv[:3,3]
        block.data.foreach_set("co",np.ascontiguousarray(local,"f4").ravel())
        block.value = 0.
    return dict(part=brow.name, steps=data["steps"], mapping=data["mapping"])
