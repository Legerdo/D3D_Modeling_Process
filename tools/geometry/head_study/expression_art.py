"""히토리의 애니메이션 눈매, 짧은 웃는 입선, 안쪽 파우치와 눈 주변 도색."""

from math import pi

import numpy as np

from tools.geometry.eyes import globe

from .lattice import SPEECH, eyelids, stretch, strips, walk
from .meridian import bell, color, fade, mix, pigment, vec


def color_light(a, c, t):
    return color(a, c, np.clip(t, 0, 1))


def iris(sc, s):
    e = sc.s
    data = globe(
        [s * e["cx"] * 0.001, -e["cd"] * 0.001, 0],
        e["r"] * 0.001,
        [s * 0.0445, 0],
        np.array(e["iris"]) * 0.001,
        segments=144,
        rings=54,
    )
    uv = data["iris_uv"]
    u, v = uv.T
    r = np.hypot(u, v)
    shadow = fade(v, -0.8, 1.3)
    ivory = color("fffdfb", "c6bdc5", 0.44 * shadow)
    r2 = np.hypot(u / 0.429, (v - 0.068) / 0.475)
    rgb = color("50cee3", "204769", fade(v, -0.88, 0.19))
    rgb = color(rgb, "132440", 0.96 * fade(v, 0.045, 0.86))
    rim = fade(r, 0.52, 0.89)
    rgb = color(rgb, "51aeda", 0.29 * rim * fade(v, 0.65, -0.03))
    rgb = color(rgb, "b8fcff", 0.67 * bell(u, 0.085, 0.64) * bell(v, -0.65, 0.34))
    phi = np.arctan2(v - 0.055, u)
    # 홍채 하단은 짧은 방사 무늬와 청록 고리로 반짝이고 윗부분은 짙게 둔다.
    blade = np.maximum(0, np.cos(26 * phi + 0.58 * np.sin(9 * phi))) ** 5
    strands = 0.48 + 0.27 * np.sin(36 * phi + 3 * r) + 0.25 * np.cos(51 * phi - 5 * r)
    rgb = color(rgb, "184265", 0.42 * blade * fade(v, 0.27, -0.29) * bell(r, 0.60, 0.21))
    rgb = color(rgb, "abffff", 0.15 * strands * bell(r, 0.68, 0.24))
    rgb = color(rgb, "94f4fb", 0.6 * bell(u, 0, 0.55) * bell(v, -0.75, 0.215))
    rgb = color(rgb, "e2fcfc", 0.32 * bell(r, 0.761, 0.033) * fade(v, 0, -0.5))
    rgb = color(rgb, "1b4060", 0.71 * bell(r2, 1.0, 0.12))
    rgb = color(rgb, "111d2d", fade(r2, 1.01, 0.89))
    rgb = color(rgb, "1b1d2e", fade(r, 0.839, 0.988))
    rgb = color(rgb, "171927", 0.74 * fade(r, 0.93, 0.971))
    rgb = color(rgb, ivory, fade(r, 0.996, 1.003))
    for x, y, rx, ry, hue, intensity in [
        (-0.47, 0.46, 0.285, 0.188, "fffafd", 0.99),
        (-0.44, 0.484, 0.214, 0.143, "ffffff", 1.0),
        (0.435, 0.109, 0.117, 0.092, "f7fbff", 0.84),
        (0.27, -0.62, 0.14, 0.064, "d8fcff", 0.73),
        (-0.42, -0.58, 0.055, 0.051, "f7feff", 0.75),
    ]:
        rgb = color_light(rgb, hue, fade(np.hypot((u - x) / rx, (v - y) / ry), 1.10, 0.80) * intensity)
    if sc.kind == "Shell":
        rgb = color(rgb, "6beaf1", 0.28 * bell(v, -0.727, 0.29) * fade(r, 0.98, 0.81))
        rgb = color(rgb, "f7fdff", 0.94 * fade(np.hypot((u - 0.48) / 0.22, (v + 0.62) / 0.083), 1.1, 0.79))
    return data["points"] * [1000, -1000, 1000], data["triangles"], rgb, {}


def at_rim(ar, depth, idx):
    # 한 링의 앞면을 따라 그 위에 속눈썹을 붙인다.
    start = np.floor(depth).astype(int)
    start = np.clip(start, 0, len(ar) - 2)
    return mix(ar[start, idx], ar[start + 1, idx], (depth - start)[..., None])


def eye_paint(sc, s, shut, look, joy):
    path = dict(sc.patches)[s]
    ar = sc.eye(s, sc.lattice[path], shut, look, joy)
    m = ar.shape[1] // 2
    t = walk(m)
    v = np.linspace(0, 1, m + 1)
    idx = np.arange(m + 1)
    end = fade(v, 0.0, 0.14) * fade(v, 1.0, 0.91)
    thick = (2.63 + 1.27 * bell(t, 0.64, 0.34) + 1.12 * bell(t, 0.87, 0.11) - 0.70 * shut) * end + 0.12
    depth = np.linspace(0.0, 1.0, 6)[:, None]

    def offsets(path, q, length):
        x = path[:, q]
        a = np.concatenate(
            [
                np.zeros((1, len(q))),
                np.cumsum(np.linalg.norm(np.diff(x[..., [0, 2]], axis=0), axis=-1), axis=0),
            ]
        )
        ds = np.array([np.interp(u, l, np.arange(len(a))) for l, u in zip(a.T, length, strict=True)])
        return ds

    outer = offsets(ar, idx, thick)
    border = 2.8 if "shelf" in sc.s else 0.0
    if sc.kind == "Shell":
        border = 3.0 * (1.0 - 0.27 * fade(t, 0.72, 1.0))
        outer *= (1.14 + fade(t, 0.46, 0.85) * 0.27) * (0.60 + 0.40 * fade(t, 0.025, 0.25))
    skin_start = border * (1.0 - 0.55 * shut)
    parameter = skin_start + 0.93 * depth * outer[None, :] if "shelf" in sc.s else depth * outer[None, :]
    strip = at_rim(ar, parameter, idx)
    # 오목한 안와 테두리와 같은 위치의 얇은 봉합선
    strip[..., 1] += 0.22 + 0.12 * np.sin(depth * pi)
    strip[..., 2] -= 0.28 * (1.0 - depth) * end
    lowerid = (-idx) % (2 * m)
    low = at_rim(
        ar, np.linspace(0, 1, 3)[:, None] * offsets(ar, lowerid, 0.12 + end * (0.25 + 0.38 * t**3)), lowerid
    )
    if "shelf" in sc.s:
        low = at_rim(
            ar,
            skin_start
            + np.linspace(0, 1, 3)[:, None] * offsets(ar, lowerid, 0.08 + end * (0.21 + 0.34 * t**3)),
            lowerid,
        )
    low[..., 1] += 0.20
    tone = color("292032", "481f2b", 0.45 * bell(t, 0.95, 0.14))
    paint = color(tone[None, :, :], "603241", 0.31 * depth)
    points = [strip.reshape(-1, 3), low.reshape(-1, 3)]
    inks = [paint.reshape(-1, 3), color("bb7667", "732f38", np.tile(0.25 + 0.46 * t, 3))]
    faces = [strips(6, len(t), reverse=s < 0), strips(3, len(t), reverse=s > 0) + points[0].shape[0]]
    if sc.kind == "Shell":
        inks[1] = color("edcabd", "af7569", np.tile(0.03 + 0.59 * t**3, 3))
        inks[0] *= np.array([0.77, 0.82, 0.80])
        inks[0] = color(inks[0], "a85a54", np.tile(0.25 * fade(t, 0.16, 0), 6))
    # 2개의 길이가 다른 가느다란 눈꼬리
    for anchor, extent, rise in ((0.823, 7.1, 2.65), (0.74, 4.15, 2.9)):
        center = np.abs(t - anchor).argmin()
        spine = strip[3, center]
        u = np.linspace(0.0, 1.0, 15)
        tip = spine + np.array([s * extent, -1.0, rise])
        delta = tip - spine
        xyz = spine + u[:, None] * delta
        xyz[:, 2] -= np.sin(u * pi) * 0.34
        xyz[:, 1] += 0.48 + u * 0.54
        roll = np.vstack([xyz, xyz])
        roll[: len(u), 2] -= (1.0 - u) ** 1.54 * 2.28 + 0.04
        roll[len(u) :, 2] += (1.0 - u) ** 1.14 * 1.19 + 0.04
        faces.append(strips(2, len(u), reverse=s < 0) + sum(len(x) for x in points))
        points.append(roll)
        inks.append(np.tile(pigment("312033"), (len(roll), 1)))
    # 짧은 윗선은 이마로 이어지는 띠를 각각 따라간다.
    q = np.arange(16, m - 19)
    u = np.linspace(0, 1, len(q))
    a = offsets(ar, idx, thick + 4.0)[q]
    b = offsets(ar, idx, thick + 4.1 + 0.68 * np.sin(v * pi))[q]
    arc = at_rim(
        ar, mix(a, b, np.linspace(0.0, 1.0, 3)[:, None]) + 0.66 * np.broadcast_to(skin_start, t.shape)[q], q
    )
    arc[..., 1] += 0.18
    fold = color("dfad9e", "8c514a", np.tile(np.sin(u * pi) ** 0.8, 3))
    return (np.vstack(points), np.vstack(faces), np.vstack(inks)), (
        arc.reshape(-1, 3),
        strips(3, len(q), reverse=s < 0),
        fold,
    )


def eyelash(sc, s):
    lash, fold = eye_paint(sc, s, 0.0, 0.0, False)
    ak, bk = {}, {}
    for k, amount, d in eyelids():
        a, b = eye_paint(sc, s, amount, d, k == "JoyFold")
        side = "L" if s == 1 else "R"
        name = k + "_" + side
        if k == "JoyFold":
            ak[name] = a[0] - ak["Blink_" + side] + lash[0]
            bk[name] = b[0] - bk["Blink_" + side] + fold[0]
        else:
            ak[name] = a[0]
            bk[name] = b[0]
    return (*lash, ak), (*fold, bk)


def brow(sc, s):
    t = np.linspace(0.0, 1.0, 52)
    x = s * (22.5 + 55.0 * t)
    z = 51.5 + 4.1 * np.sin(np.pi * t) - 5.48 * t + 1.15 * bell(t, 0.13, 0.27)
    thick = 0.075 + 2.46 * fade(t, 0, 0.126) * (1 - t) ** 0.68
    u = np.linspace(0.0, 1.0, 6)[:, None]
    Z = z + (u - 0.5) * thick * 1.32
    d = sc.profile(x, Z) + 0.78 + 0.19 * np.sin(u * pi)
    paint = color("502d37", "74464d", 0.32 * bell(u, 0.67, 0.34) + 0.07 * t)
    return vec(x, d, Z).reshape(-1, 3), strips(6, len(x), reverse=s < 0), paint.reshape(-1, 3), {}


def breath(sc, key):
    a, b = sc.rim(key)
    t = walk(74)
    w = 2 * t - 1.0
    roof = a.copy()
    floor = b.copy()
    t0 = np.linspace(0.0, 1.0, 3)[:, None]

    def stroke(pts, sgn):
        # 입꼬리의 가는 선단은 폭에 비례해 말아 넣어 삼각화 뒤에도 법선이 뒤집히지 않게 한다.
        width = 0.118 + (0.592 if sgn > 0 else 0.254) * np.maximum(0, np.sin(t * pi)) ** 0.52
        lift = 0.108 + 0.256 * width * np.sin(t0 * pi * 0.81)
        arc = pts[None, ...] + vec(0.0, lift, sgn * t0 * width)
        return arc.reshape(-1, 3)

    rim = np.vstack([stroke(roof, 1), stroke(floor, -1)])
    # 입 안쪽을 입술보다 깊게 말아 넣고 안쪽 끝을 연결한다.
    layers = np.linspace(0.0, 1.0, 15)[:, None, None]
    throat = mix(roof, floor, layers)
    breadth = 1 - w * w
    throat[..., 1] -= np.sin(layers[..., 0] * pi) ** 0.71 * (0.18 + 6.1 * breadth)
    throat[..., 0] *= 1.0 - 0.022 * np.sin(pi * layers[..., 0])
    # 같은 입꼬리에서 만나는 두 끝은 하나의 정점이 된다.
    throat[:, :, 1] -= 0.14 * np.sin(layers[..., 0] * pi)
    throat[:, 0] = a[0]
    throat[:, -1] = a[-1]
    keep = np.ones(throat.shape[:2], bool)
    keep[1:, 0] = False
    keep[1:, -1] = False
    tissue = throat[keep]
    return rim, tissue


def vocal(sc):
    n = 75
    u = walk(n - 1)
    w = 2 * u - 1
    upper, lower = breath(sc, None)
    lipcolor = color(
        "753842", "c77971", 0.16 + 0.5 * bell(u, 0.5, 0.14) + 0.18 * bell(np.abs(w), 1.0, 0.07)
    )
    c1 = color(lipcolor[None, :, :], "e9a096", 0.32 * np.arange(3)[:, None] / 2)
    c2 = color(lipcolor[None, :, :], "efae9e", 0.48 + np.arange(3)[:, None] * 0.10)
    if sc.kind == "Shell":
        c1 = color(c1, "ffdec9", 0.77 * bell(w, 0.0, 0.126))
        c2 = color(c2, "ffdfcf", 0.75 * bell(w, 0.0, 0.127))
    lip_faces = np.vstack([strips(3, n), strips(3, n, reverse=True) + 3 * n])
    t = np.linspace(0.0, 1.0, 15)[:, None]
    c = color("521f32", "8c3247", fade(t, 0.01, 0.76) + u * 0.0)
    c = color(c, "ef8894", 0.87 * fade(t, 0.55 + 0.28 * w * w, 0.8 + 0.23 * w * w))
    c = color(c, "ffd7cb", 0.55 * bell(t, 0.866, 0.048) * bell(w, 0.06, 0.39))
    c = color(c, "522034", 0.4 * fade(abs(w), 0.70, 0.98))
    mask = np.ones((15, n), bool)
    mask[1:, 0] = False
    mask[1:, -1] = False
    ids = np.zeros_like(mask, int)
    ids[mask] = np.arange(mask.sum())
    ids[:, 0] = 0
    ids[:, -1] = n - 1
    f = ids.ravel()[strips(15, n, reverse=True)]
    f = [list(dict.fromkeys(row)) for row in f.tolist()]
    pair = {k: breath(sc, k) for k in SPEECH}
    return (
        (
            upper,
            lip_faces,
            np.vstack([c1.reshape(-1, 3), c2.reshape(-1, 3)]),
            {k: x for k, (x, _) in pair.items()},
        ),
        (lower, f, c[mask], {k: y for k, (_, y) in pair.items()}),
    )


def glint(sc):
    t = np.linspace(0.0, 1.0, 15)
    u = np.array([-0.5, 0.5])[:, None]
    X = 0.19 + 0.47 * np.sin(t * pi) + u * (0.11 + 1.05 * np.sin(t * pi))
    z = -35.4 + 3.4 * t + 0 * u

    def channel(x, z):
        return vec(x, sc.profile(x, z) + 0.39, z).reshape(-1, 3)

    p = channel(X, z)
    h = channel(-2.04 + u * (0.23 + 2.12 * np.sin(t * pi)), z + 4.9)
    pos = np.vstack([p, h])
    f = strips(2, 15, reverse=True)
    return (
        pos,
        np.vstack([f, f + len(p)]),
        np.vstack(
            [color("c07967", "774038", np.tile(np.sin(t * pi), 2)), np.tile(pigment("fff8ea"), (len(h), 1))]
        ),
        {k: stretch(*pos.T, k) for k in SPEECH},
    )


def base_neck():
    z = np.array(
        [
            -156.0,
            -155.6,
            -154.8,
            -153.6,
            -151.0,
            -144,
            -139,
            -130,
            -121,
            -111,
            -101,
            -89,
            -73,
            -57,
            -47,
            -35,
            -26,
            -22,
        ]
    )
    w = np.array(
        [
            31.9,
            33.5,
            34.45,
            34.95,
            35.15,
            34.8,
            34.5,
            33.75,
            33.4,
            33.6,
            34.2,
            35.2,
            36.8,
            38.9,
            39.1,
            38.0,
            35.1,
            29.0,
        ]
    )
    n = 112
    u = 2 * pi * np.arange(n) / n
    x = w[:, None] * np.sin(u)
    d = 10.0 + 1.9 * fade(z, -150, -86)[:, None] + w[:, None] * np.cos(u) * 1.07
    pos = vec(x, d, z[:, None])
    shade = fade(z, -142, -88)[:, None]
    color1 = color("ffebde", "ce897c", 0.64 * shade + 0.18 * fade(d, 32, -30))
    # 아래 절단면을 살짝 둥글리고 수평으로 닫는다.
    fs = strips(len(z), n, True).tolist()
    fs.extend([list(range(n))[::-1], list(range(n * (len(z) - 1), n * len(z)))])
    return pos.reshape(-1, 3), fs, color1.reshape(-1, 3), {}
