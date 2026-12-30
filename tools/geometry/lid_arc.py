"""구면 안구의 중심·반경을 유지한 눈꺼풀 조형. X 가로, -Y 앞, Z 위, 미터."""
import numpy as np


def bend(points, center_yz_m, offset_m, min_depth_m):
    """바꾸려는 세로 높이를 앞쪽 깊이에서의 회전각으로 바꾼다. 좌우 폭은 유지한다."""
    p = np.asarray(points, dtype=float)
    pivot = np.asarray(center_yz_m, dtype=float)
    shift = np.asarray(offset_m, dtype=float)
    if (p.ndim != 2 or p.shape[1] != 3 or not len(p) or pivot.shape != (2,)
            or shift.shape != (len(p),) or not np.isfinite(min_depth_m) or min_depth_m <= 0
            or not all(np.isfinite(v).all() for v in (p, pivot, shift))):
        raise ValueError("안구 중심과 점별 세로 변화량, 양의 기준 깊이를 확인하세요.")
    chosen = shift != 0.
    out = p.copy()
    front = pivot[0] - p[chosen, 1]
    dz = p[chosen, 2] - pivot[1]
    if np.any(front <= 0.):
        raise ValueError("눈꺼풀 변위가 안구 뒤쪽까지 걸렸습니다.")
    angle = shift[chosen] / np.maximum(min_depth_m, front)
    s, c = np.sin(angle), np.cos(angle)
    out[chosen, 1] = pivot[0] - (front*c - dz*s)
    out[chosen, 2] = pivot[1] + front*s + dz*c
    return out


def reshape(mesh, transform):
    """동일한 절대 좌표에는 같은 변환을 적용한다. 가산 눈웃음은 감긴 위치에서 계산한다."""
    from .transplant import vertices

    def write(data, values):
        data.foreach_set("co", np.ascontiguousarray(values, dtype="f4").ravel())

    if mesh.shape_keys is None:
        write(mesh.vertices, transform(vertices(mesh.vertices)))
        mesh.update()
        return
    keys = mesh.shape_keys.key_blocks
    origin = vertices(keys[0].data)
    base = transform(origin)
    corrected = {}
    for side in ("L", "R"):
        name = "JoyFold_" + side
        if name not in keys:
            continue
        closed = vertices(keys["Blink_" + side].data)
        happy = vertices(keys[name].data)
        corrected[name] = base + transform(closed + happy - origin) - transform(closed)
    for key in list(keys)[1:]:
        write(key.data, corrected[key.name] if key.name in corrected else transform(vertices(key.data)))
    write(keys[0].data, base)
    write(mesh.vertices, base)
    mesh.update()
