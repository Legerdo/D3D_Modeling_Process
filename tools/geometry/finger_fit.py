"""개별 손의 끝마디 간격과 지지 위치를 손바닥 좌표에서 계산한다. 길이 단위는 mm다."""
import numpy as np

from scripts.base import need


def unit(v):
    size = np.linalg.norm(v)
    need(np.isfinite(size) and size > 1.e-9, "손과 물체의 접촉 방향이 정해지지 않았습니다.")
    return v / size


def separation(a, b):
    """두 끝마디를 마주 보는 평면과 지지점으로 근사한다. 실제 삼각면 검사를 대신하지 않는다."""
    x, y = a.mean(0), b.mean(0)
    for _ in range(55):
        d = y-x
        u = a[(a@d).argmax()]
        v = b[(b@d).argmin()]
        step = v-u-d
        f = np.clip(-step@d / max(float(step@step), 1.e-12), 0., 1.)
        x += f*(u-x)
        y += f*(v-y)
    normal = unit(y-x)
    left, right = (a@normal).max(), (b@normal).min()
    center = (x+y)*.5
    center += normal*((left+right)*.5 - center@normal)
    return right-left, normal, center


def tip_rotations(skin, row, target_mm):
    """한쪽 엄지만으로 닿지 않는 경우 두 손가락 뿌리의 작은 회전으로 간격을 나눈다."""
    from mathutils import Vector
    hand = skin.hand
    result = list(row)
    for _ in range(10):
        points = skin.sample(result)[0]
        gap, normal, _ = separation(points[skin.distal["thumb"]], points[skin.distal["index"]])
        error = gap-target_mm
        if abs(error) < .035:
            break
        for key, share in (("index", -.44), ("thumb", .56)):
            first = hand.names.index(key+"_01_"+hand.side)
            direction = Vector(points[skin.distal[key]].mean(0))-hand.frames[hand.names[first]].translation*1000.
            towards = direction + Vector(normal)*share*float(np.clip(error*1.24, -2., 4.))
            delta = direction.rotation_difference(towards)
            q = hand.rest[first]
            value = (q.inverted() @ delta @ q @ result[first]).normalized()
            if value.w < 0.:
                value.negate()
            result[first] = value
    return result


def palm_support(points, tags, width, radius):
    """손바닥 쪽에서도 구를 지지하는 위치를 찾는다. 손가락이 먼저 닿아 뜬 원점은 제외한다."""
    need(width > 0. and radius > 0. and np.isfinite(points).all(), "구 또는 손 너비를 확인하세요.")
    palm = points[tags == "hand"]
    if not len(palm):
        return None
    # 손 크기를 따라 탐색하되 구의 지름은 바꾸지 않는다. 중앙에 가까운 후보부터 본다.
    options = [(width*x, width*y) for x in np.arange(-.15, -1.21, -.075)
               for y in np.arange(-.78, .45, .1)]
    options.sort(key=lambda p: p[0]**2+(p[1]+.21*width)**2)
    for x, y in options:
        squared = ((points[:, :2]-[x, y])**2).sum(1)
        z = (points[:, 2]+np.sqrt(np.maximum(0., (radius+.57)**2-squared))).max()
        center = np.array([x, y, z])
        if np.linalg.norm(palm-center, axis=1).min()-radius <= 1.31:
            return center
    return None


def ring_frame(index, middle, tip, radius):
    """중지 반대쪽으로 평범한 고리의 중심을 옮긴다. 끝마디는 고리 안에 남긴다."""
    axis = unit(tip-index.mean(0))
    away = tip-middle[np.argmin(np.linalg.norm(middle-tip, axis=1))]
    radial = unit(away-axis*(axis@away))
    across = unit(np.cross(axis, radial))
    local = index-tip
    f = local[local@axis > -6.]
    need(len(f) > 0, "고리 안쪽 끝마디의 표본이 없습니다.")
    tangent = np.maximum((radius-1.)**2-(f@across)**2, .36)
    offset = np.clip((f@radial+np.sqrt(tangent)).min(), 0., radius-2.5)
    return tip+offset*radial, np.array([axis, radial, across]).T
