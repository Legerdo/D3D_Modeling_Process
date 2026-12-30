"""히토리의 안검 고리와 입 둘레를 바탕의 두 구멍에 직접 잇는다. 외부 카메라에서 -Y 앞."""

from math import pi

import numpy as np

from .meridian import Section, bell, color, fade, interp, mix, vec

SPEECH = ["JawOpen", "Smile", "Press", "Pull", "Purse", "Forward", "Cheek"]


def strips(n, m, loop=False, reverse=False):
    i = np.arange((n - 1) * m).reshape(n - 1, m)
    j = np.roll(i, -1, axis=1)
    if not loop:
        i, j = i[:, :-1], j[:, :-1]
    f = np.stack([i, j, j + m, i + m], axis=2).reshape(-1, 4)
    return f[:, ::-1] if reverse else f


def around(start, end, center, size):
    upper = (
        [(i, start) for i in range(center, center + size)]
        + [(center + size, k) for k in range(start, end)]
        + [(i, end) for i in range(center + size, center, -1)]
    )
    low = [(2 * center - i, k) for i, k in upper]
    return upper + [(center, end)] + low[:0:-1]


def walk(n):
    v = np.linspace(0.0, 1.0, n + 1)
    return 0.11 * v + 0.89 * (0.5 - 0.5 * np.cos(pi * v))


def joint(a, b):
    return np.concatenate([a, b[-2:0:-1]], axis=0)


def bridge(x, sides, rev):
    return np.stack([x, np.roll(x, -1), np.roll(sides, -1), sides], axis=1)[:, :: -1 if rev else 1]


def fan(inner, outer, v, power=1.84):
    n = len(outer) // 2
    ix = (-np.arange(2 * n)) % (2 * n)
    # 두 경로가 우선 위아래로 열리게 하고, 안쪽 폭은 그 다음에 넓힌다.
    mean = (inner + inner[:, ix]) * 0.5
    orig = (outer + outer[ix]) * 0.5
    t = v**power
    return mix(mean, orig[None, :], t) + mix(inner - mean, (outer - orig)[None, :], v**0.92)


def corners(x, z, iy, ox):
    n = x.shape[1] // 2
    for j in [0, n]:
        ids = [j + 1, (j - 1) % (n * 2)]
        tangent = (iy[0, j] - np.mean(iy[0, ids])) / (ox[0, j] - np.mean(ox[0, ids]))
        line = iy[0, j] + (x[:, j] - ox[0, j]) * np.clip(tangent, -1.27, 1.27) * (
            1.0 - fade(abs(iy[0, ids[0]] - iy[0, ids[1]]), 0.03, 0.26)
        )
        z[:, j] = mix(line, z[:, j], fade(np.arange(len(x)), 1.0, 6.0))
    return z


def softplus(a, b, eps):
    return (a + b + np.sqrt((a - b) ** 2 + eps**2)) * 0.5


def stretch(x, d, z, key):
    a = np.abs(x)
    c = fade(d, 10.0, 92.0)
    if key == "JawOpen":
        weight = fade(z, -47.0, -106.0) * fade(a, 77.0, 20.0) * c
        z = z - 5.55 * weight
        d = d - 1.75 * weight
    elif key == "Cheek":
        zh = bell(a, 43.0, 24.0) * bell(z, -40.0, 13.0) * c
        d = d + 1.2 * zh
        z = z + 1.72 * zh
    elif key == "Smile":
        amount = bell(a, 41.0, 21.0) * bell(z, -50.0, 16.0) * c
        d = d + 0.79 * amount
        z = z + 1.75 * amount
    elif key == "Pull":
        x = x + 0.019 * x * bell(a, 26.0, 22.0) * bell(z, -63.0, 15.0) * c
    elif key == "Forward":
        d = d + 2.8 * bell(x, 0.0, 39.0) * bell(z, -86.0, 29.0) * c
    elif key == "Purse":
        d = d + 2.52 * bell(x, 0.0, 27.0) * bell(z, -69.0, 16.0) * c
    elif key == "Press":
        d = d - 0.41 * bell(x, 0.0, 24.0) * bell(z, -68.0, 12.0) * c
    return vec(x, d, z)


class Sculpt(Section):
    def __init__(self, kind):
        super().__init__(kind)
        self.Z = np.r_[
            [-107.94, -107.68, -107.25, -106.65, -105.9, -105, -104, -102.8, -101.4, -100, -98, -96, -94],
            np.arange(-92, 104, 2),
            np.arange(104, 152, 2),
            152.0,
            154.0,
            155.5,
            156.5,
            157.2,
            157.65,
            157.91,
        ]
        self.S = 320
        z = self.Z[:, None]
        theta = np.arange(-160, 160, dtype=float)[None, :] * pi / 160
        self.half = 160
        width = interp(z, self.table)[0]
        x = width * np.sin(theta)
        d = self.profile(x, z, np.cos(theta))
        self.shell = vec(x, d, z)
        self.lattice = self.shell.reshape(-1, 3)
        i, k = np.meshgrid(np.arange(len(self.Z) - 1), np.arange(-160, 160), indexing="ij")
        u = i * self.S + k + 160
        v = i * self.S + (k + 1 + 160) % self.S
        self.mesh = np.stack([u, v, v + self.S, u + self.S], axis=2)

        def row(z):
            return int(np.nonzero(self.Z == z)[0][0])

        self.patches = []
        keep = np.ones_like(u, bool)
        for s in (1, -1):
            self.patches.append((s, self.path([(a, t * s) for a, t in around(4, 60, row(-4), 18)])))
            keep &= ~(
                (k >= min(4 * s, 60 * s)) & (k < max(4 * s, 60 * s)) & (i >= row(-40)) & (i < row(32))
            )
        self.patches.append((0, self.path(around(-26, 26, row(-66), 11))))
        keep &= ~((k >= -26) & (k < 26) & (i >= row(-88)) & (i < row(-44)))
        self.keep = keep
        self.build_topology()

    def path(self, v):
        return np.array([i * self.S + k + 160 for i, k in v], dtype=int)

    def caps(self):
        g = np.arange(self.S)
        f = np.roll(g, -1)
        n = len(self.lattice)
        last = n - self.S
        return np.vstack(
            (np.stack([f, g, 0 * g + n], axis=1), np.stack([g + last, f + last, 0 * g + n + 1], axis=1))
        )

    def build_topology(self):
        used, tri = np.unique(self.mesh[self.keep].ravel(), return_inverse=True)
        n = len(used)
        self.original = used
        self.source = np.vstack(
            [self.lattice[used], [[0, self.table[1, 0], -108], [0, self.table[1, -1], 158]]]
        )
        index = np.full(len(self.lattice) + 2, -1)
        index[used] = np.arange(n)
        index[-2:] = np.arange(n, n + 2)
        self.idx = index
        self.faces = tri.reshape(-1, 4).tolist() + index[self.caps()].tolist()
        self.slices = {}
        start = n + 2
        for s, border in self.patches:
            m = len(border)
            count = 20 if s else 16
            ext = np.arange(start, start + count * m).reshape(count, m)
            self.slices[s] = slice(start, start + count * m)
            patch_faces = strips(count, m, True)
            # 선단은 주변 띠로 퍼지는 쪽 대각선으로 고정한다.
            for i, f in enumerate(patch_faces):
                if i % (m // 2) == m // 2 - 1 and i < 2 * m:
                    for tri in [f[[0, 1, 3]], f[[1, 2, 3]]]:
                        self.faces.append((start + tri[:: (-1 if s < 0 else 1)]).tolist())
                else:
                    self.faces.append((start + f[:: (-1 if s < 0 else 1)]).tolist())
            self.faces.extend(bridge(ext[-1], index[border], s < 0).tolist())
            start += count * m
        assert min(min(a) for a in self.faces) >= 0

    def eye(self, s, outer, shut=0.0, look=0.0, joy=False):
        m = len(outer) // 2
        t = walk(m)
        e = self.s
        x, z1 = self.line(t, True, shut, look, joy)
        _, z0 = self.line(t, False, shut, look, joy)
        x = joint(x, x)[None, :] * s
        z = joint(z1, z0)[None, :]
        h = np.linspace(0.0, 1.0, 21)[:-1, None]
        # 안쪽은 조밀하게 두고 눈꼬리·양 끝과 이마 사이를 연속적인 띠로 잇는다.
        v = 0.38 * h + 0.62 * h**1.42
        xx = fan(x, outer[:, 0], v)
        zz = corners(xx, fan(z, outer[:, 2], v, 1.19), z, x)
        face = self.profile(xx, zz)
        rho = (xx - s * e["cx"]) ** 2 + zz * zz
        shell = e["cd"] + np.sqrt(np.maximum((e["r"] + 0.58) ** 2 - rho, 0.0))
        rim = shell[0:1, :]
        # 바깥 판까지 구를 연장하지 않는다. 눈 가장자리에서 피부까지 거리에 따라 깊이만 원복한다.
        delta = face[0:1, :] - rim
        dist = np.sqrt((xx - x) ** 2 + (zz - z) ** 2)
        stroke = 0.5 + 0.5 * np.cos(pi * np.arange(2 * m) / m)
        border = (
            (fade(stroke, 0.74, 0.97) + fade(stroke, 0.28, 0.06))
            if "time" in self.s
            else np.zeros_like(stroke)
        )
        radius = 11.2 * (1.0 - border) + self.s.get("outerwidth", 3.0) * border
        blend = 1.0 - np.exp(-((dist / radius) ** 1.47)) * fade(v, 0.84, 0.42)
        blend = np.maximum(blend, fade(v, 0.0, self.s.get("time", 0.52)) * border)
        d = face - delta * (1.0 - blend)
        d = softplus(d, shell, 0.12 + 1.25 * blend)
        d = mix(d, face, fade(v, 0.72, 1.0))
        if "shelf" in e:
            # 눈꺼풀의 외면과 안쪽 말림을 분리해 눈 안쪽의 움푹한 그림자를 줄인다.
            cut = e["shelf"]
            if self.kind == "Shell":
                # 내안각은 작은 곡률로 구체 쪽으로 말고 바깥은 관자놀이로 길게 잇는다.
                cut = cut + 5.75 * fade(abs(x), 56.0, 24.0) + 1.1 * fade(abs(x), 68.0, 47.0)
            local = np.minimum(np.maximum(delta, 0.0), cut)
            strip = face - local * np.exp(-((dist / 8.8) ** 1.5)) * fade(v, 0.91, 0.48)
            strip = softplus(strip, shell, 0.44)
            # 접촉선은 구면 위에 보존하고 뚜껑 두께를 도입한다.
            d = mix(shell, strip, fade(v, 0.0, e.get("rimtime", 0.092)))
            d = mix(d, face, fade(v, 0.81, 1.0))
        return vec(xx, d, zz)

    def rim(self, key):
        n = 74
        t = walk(n)
        x, up, low = self.speech(t, key)
        upper = vec(x, self.oral_depth(x, up, key), up)
        lower = vec(x, self.oral_depth(x, low, key), low)
        return upper, lower

    def mouth(self, outer, key):
        a, b = self.rim(key)
        inside = joint(a, b)
        base = inside[None, :, :]
        v = np.linspace(0, 1, 17)[:-1, None]
        v = 0.25 * v + 0.75 * v**1.4
        x = fan(base[..., 0], outer[:, 0], v)
        z = corners(x, fan(base[..., 2], outer[:, 2], v), base[..., 2], base[..., 0])
        d = self.oral_depth(x, z, key)
        d += 0.19 * bell(v, 0.082, 0.07) * (1.0 - np.minimum(1.0, (np.abs(x) / 25.0) ** 2))
        # 입의 두 끝은 상하가 만난다. 마지막 열은 두개 단면과 접선을 맞춘다.
        correction = outer[:, 1] - self.oral_depth(outer[:, 0], outer[:, 2], key)
        d += correction[None, :] * fade(v, 0.35, 1.0)
        return vec(x, d, z)

    def anatomy(self):
        base = self.source
        patches = {}
        for s, border in self.patches:
            outer = self.lattice[border]
            patches[s] = self.eye(s, outer) if s else self.mouth(outer, None)
        neutral = np.vstack([base] + [q.reshape(-1, 3) for q in patches.values()])
        keys = {}
        for s, border in self.patches[:2]:
            suffix = "_L" if s > 0 else "_R"
            for k, shut, look in eyelids():
                target = neutral.copy()
                q = self.eye(s, self.lattice[border], shut, look, k == "JoyFold")
                if k == "JoyFold":
                    q = patches[s] + q - self.eye(s, self.lattice[border], 1.0, 0.0)
                target[self.slices[s]] = q.reshape(-1, 3)
                keys[k + suffix] = target
        for key in SPEECH:
            target = stretch(*neutral.T, key)
            outer = target[self.idx[self.patches[2][1]]]
            target[self.slices[0]] = self.mouth(outer, key).reshape(-1, 3)
            for s, border in self.patches[:2]:
                ring = self.slices[s]
                d = target[ring] - neutral[ring]
                target[ring] = (
                    neutral[ring] + d * fade(np.arange(20).repeat(len(border)), 3.0, 18.0)[:, None]
                )
            keys[key] = target
        x, d, z = neutral.T
        rgb = self.complexion(x, d, z)
        for s in (-1, 1):
            sl = self.slices[s]
            band = np.arange(20).repeat(184)
            rgb[sl] = color(rgb[sl], "e09990", 0.32 * bell(band, 0.0, 2.4))
        sl = self.slices[0]
        shade = bell(np.arange(16).repeat(148), 0.0, 2.18) * 0.47
        rgb[sl] = color(rgb[sl], "dc797e", shade)
        return neutral, self.faces, rgb, keys

    def outline(self):
        # 독립 외곽은 열린 눈과 입을 가로지르는 선 없이 반대 면만 보인다.
        points = np.vstack([self.lattice, self.source[-2:]])
        x, d, z = points.T
        v = self.shell
        a = np.roll(v, -1, axis=1) - np.roll(v, 1, axis=1)
        b = np.gradient(v, axis=0)
        n = -np.cross(a, b).reshape(-1, 3)
        n = np.vstack(
            [n / np.maximum(1.0e-12, np.linalg.norm(n, axis=1, keepdims=True)), [[0, 0, -1.0], [0, 0, 1.0]]]
        )
        offset = (
            0.80
            + 0.24 * fade(z, -50.0, -105.0)
            - 0.54 * bell(x, 0, 15) * bell(z, -48, 37) * fade(d, 60.0, 100.0)
        )
        if self.kind == "Shell":
            # 코끝 가까이 실루엣 보조선을 완만히 감쇠한다.
            offset = mix(
                offset,
                0.04,
                fade(abs(x), 17.0, 7.0)
                * fade(d, 69.0, 98.0)
                * fade(z, -69.0, -52.0)
                * fade(z, -3.0, -18.0),
            )
        pts = points + offset[:, None] * n
        if self.kind == "Shell":
            # 둥근 눈 가장자리를 사선에서 가로막지 않게 외곽선용 뒷면을 안으로 물린다.
            guard = (
                fade(abs(x), 7.0, 21.0)
                * fade(abs(x), 81.0, 66.0)
                * fade(abs(z + 2.0), 31.0, 9.0)
                * fade(d, 41.0, 82.0)
            )
            pts[:, 1] -= guard * 10.6
        f = self.mesh.reshape(-1, 4)[:, ::-1].tolist() + self.caps()[:, ::-1].tolist()
        coloring = color("673f40", "4e3337", fade(z, 0.0, 123.0))
        if self.kind == "Shell":
            coloring = color(
                coloring,
                "bb7667",
                0.89
                * fade(abs(x), 18.0, 6.0)
                * fade(d, 69.0, 98.0)
                * fade(z, -69.0, -52.0)
                * fade(z, -3.0, -13.0),
            )
        return pts, f, coloring, {k: stretch(*pts.T, k) for k in SPEECH}


def eyelids():
    return [
        ("Blink25", 0.25, 0.0),
        ("Blink50", 0.5, 0.0),
        ("Blink75", 0.75, 0.0),
        ("Blink", 1.0, 0.0),
        ("FollowUp", 0.0, 1.0),
        ("FollowDown", 0.0, -1.0),
        ("JoyFold", 1.0, 0.0),
    ]
