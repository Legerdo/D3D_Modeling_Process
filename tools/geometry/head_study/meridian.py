"""이 연구용 두상에 맞춘 단면과 발화 설계. 눈 중심 높이를 0, 얼굴 앞쪽을 깊이 양수로 둔 mm."""

from math import pi

import numpy as np

# 높이별 측면 폭, 옆머리 위치, 뒤통수와 얼굴 앞면 깊이. 기준점 간격만 공유한다.
# fmt: off
LEVEL = [
    -108, -107, -104, -99, -92, -84, -76, -68, -60,
    -52, -43, -33, -24, -13, 0, 15, 32, 48,
    66, 82, 100, 118, 132, 144, 153, 157, 158,
]
# fmt: on


def record(width, temple, back, front, style):
    return np.array((width, temple, back, front), float), style


# fmt: off
DESIGNS = {
    "Cameo": record(
        [
            0, 6.6, 15, 27, 40, 52, 62, 68, 72,
            75, 78, 81, 83, 86, 89.5, 92, 95, 97,
            96.5, 93, 86, 75, 61, 44, 26, 11, 0,
        ],
        [
            101, 99.5, 95, 87, 79, 70, 60, 52, 45,
            39, 32, 26, 22, 18, 15, 13, 12, 11,
            10, 10, 10, 10, 10, 10, 11, 11, 11,
        ],
        [
            101, 94, 81, 67, 49, 27, 10, -5, -17,
            -29, -41, -53, -62, -70, -77, -84, -89, -92,
            -91, -87, -81, -70, -56, -40, -21, -3, 11,
        ],
        [
            101, 104, 106.1, 107.5, 109, 111, 113, 114.4, 116.3,
            117.5, 118, 118, 117.8, 117, 117, 119, 122, 123.5,
            122, 118, 111, 98, 81, 61, 40, 24, 11,
        ],
        {
            "round": 0.31,
            "nose": 11.8,
            "root": 6.8,
            "muzzle": 0.56,
            "apple": 1.5,
            "r": 40.2,
            "cx": 42.9,
            "cd": 70.9,
            "inner": 21.0,
            "outer": 73.0,
            "lid": 21.0,
            "under": 15.6,
            "tilt": -2.3,
            "iris": (15.15, 19.5),
            "mouth": 16.7,
            "smirk": 2.65,
            "lip": -68.5,
        },
    ),
    "Petal": record(
        [
            0, 10.2, 23, 35, 47, 57, 65, 70.5, 74.6,
            78, 81, 84, 86, 88, 90, 92, 94.5, 95,
            94, 91, 85, 74.5, 61, 43, 25, 11, 0,
        ],
        [
            94, 92, 88, 82, 74, 65, 58, 50, 44,
            38, 32, 26, 21, 18, 15, 14, 13, 12,
            12, 12, 13, 14, 15, 15, 15, 15, 15,
        ],
        [
            94, 86, 76, 62, 45, 26, 8, -5, -17,
            -31, -43, -54, -64, -74, -83, -90, -94, -95,
            -94, -91, -83, -71, -55, -36, -15, 2, 15,
        ],
        [
            94, 97, 99.9, 101.7, 103.8, 105.5, 106.9, 107.9, 108.8,
            109.4, 110.1, 110.8, 111.4, 112.6, 114, 116.9, 119, 120.4,
            119.9, 116.9, 110.5, 99, 84, 65, 43, 27, 15,
        ],
        {
            "round": 0.40,
            "nose": 9.4,
            "root": 7.4,
            "muzzle": 0.70,
            "apple": 2.25,
            "r": 40.65,
            "cx": 43.0,
            "cd": 67.4,
            "inner": 21.8,
            "outer": 72.7,
            "lid": 22.0,
            "under": 15.8,
            "tilt": -2.9,
            "iris": (15.45, 19.9),
            "mouth": 16.3,
            "smirk": 2.15,
            "lip": -66.4,
        },
    ),
    "Reed": record(
        [
            0, 7.4, 16.5, 26, 37, 48, 57, 63.6, 68.9,
            73.8, 78, 81, 84, 86.1, 88, 90, 92, 93.7,
            93, 90.6, 84, 73, 61, 46, 27, 12, 0,
        ],
        [
            102, 101, 98, 92, 83, 74, 63, 52, 44,
            37, 31, 24, 20, 16, 14, 13, 12, 12,
            12, 12, 12, 12, 13, 13, 14, 14, 14,
        ],
        [
            102, 95, 83, 66, 45, 24, 8, -6, -18,
            -31, -43, -54, -62, -71, -80, -87, -91, -93,
            -92, -88, -81, -68, -53, -36, -15, 1, 14,
        ],
        [
            102, 104.7, 107, 108.3, 108.6, 109, 110.3, 111.8, 112.6,
            113.4, 114.6, 115.1, 115, 114.8, 115.6, 118, 121, 122.2,
            121.3, 118, 111.7, 99.4, 84, 66, 45, 28, 14,
        ],
        {
            "round": 0.265,
            "nose": 13.8,
            "root": 7.2,
            "muzzle": 0.91,
            "apple": 2.10,
            "r": 39.95,
            "cx": 43.5,
            "cd": 68.7,
            "inner": 22.0,
            "outer": 71.8,
            "lid": 20.5,
            "under": 14.2,
            "tilt": -0.1,
            "iris": (14.9, 19.25),
            "mouth": 15.6,
            "smirk": 1.8,
            "lip": -69.3,
        },
    ),
    "Pearl": record(
        [
            0, 8.6, 19, 31, 43, 54, 62, 67, 71,
            74.1, 77.8, 81, 83.8, 86, 88.7, 91.4, 94.3, 95.6,
            94.6, 91.4, 85.7, 74.5, 60.8, 44, 25.8, 11.5, 0,
        ],
        [
            97.5, 96, 92, 85, 76, 66, 57, 49, 43,
            37, 31, 25, 20.5, 17.7, 15.5, 14.8, 14, 13,
            12, 11.5, 11.5, 12, 12, 12, 12, 12, 12,
        ],
        [
            97.5, 90, 78, 63, 44, 25, 8, -6, -19,
            -32, -44, -56, -65, -74, -81.3, -87.5, -91.8, -94,
            -93, -89, -82, -69, -54, -36, -16, 0, 12,
        ],
        [
            97.5, 101.0, 103.8, 105.3, 106.2, 106.8, 108.45, 109.9, 110.8,
            111.7, 112.5, 113.2, 113.9, 114.9, 116, 118.2, 121, 122,
            121, 117.6, 110.6, 98.5, 82.3, 63, 42, 25.6, 12,
        ],
        {
            "round": 0.35,
            "nose": 11.0,
            "root": 7.9,
            "muzzle": 0.80,
            "apple": 1.64,
            "r": 40.5,
            "cx": 43.1,
            "cd": 69.2,
            "inner": 21.4,
            "outer": 72.8,
            "lid": 21.4,
            "under": 15.2,
            "tilt": -1.9,
            "iris": (15.3, 19.8),
            "mouth": 16.35,
            "smirk": 2.25,
            "lip": -67.5,
        },
    ),
}
# fmt: on


def smooth(x):
    t = np.clip(x, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def fade(x, a, b):
    return smooth((x - a) / (b - a))


def bell(x, c, w):
    return np.exp(-(((x - c) / w) ** 2))


def mix(a, b, t):
    return a + (b - a) * t


def vec(x, d, z):
    return np.stack(np.broadcast_arrays(x, d, z), axis=-1)


def coords(v):
    return np.asarray(v) * np.array([0.001, -0.001, 0.001])


def pigment(rgb):
    return np.array(list(bytes.fromhex(rgb)), float) / 255.0 if isinstance(rgb, str) else np.asarray(rgb)


def color(a, b, w):
    return mix(pigment(a), pigment(b), np.asarray(w)[..., None])


def interp(z, table):
    knots = np.array(LEVEL, dtype=float)
    step = np.diff(knots)
    slope = np.diff(table, axis=1) / step
    tangent = np.empty_like(table)
    tangent[:, 1:-1] = (slope[:, :-1] * step[1:] + slope[:, 1:] * step[:-1]) / (step[1:] + step[:-1])
    tangent[:, 0] = slope[:, 0] * 1.5
    tangent[:, -1] = slope[:, -1] * 1.5
    k = np.clip(np.searchsorted(knots, z, side="right") - 1, 0, len(step) - 1)
    s = np.clip((z - knots[k]) / step[k], 0, 1)
    return mix(table[:, k], table[:, k + 1], smooth(s)) + step[k] * s * (1 - s) * (
        (1 - s) * tangent[:, k] - s * tangent[:, k + 1]
    )


class Section:
    def __init__(self, kind):
        self.kind = kind
        self.table, self.s = DESIGNS[kind]

    def detail(self, x, z):
        a = np.abs(x)
        s = self.s
        nose = s["nose"] * bell(x, 0, s["root"]) * (bell(z, -30.7, 9.35) + 0.34 * bell(z, -21, 16.0))
        nose += 0.88 * bell(x, 0, 11.0) * bell(z, -39, 10.0)
        pad = (
            s["muzzle"]
            * bell(x, 0, 23.4)
            * (bell(z, s["lip"] + 2.9, 4.6) + 0.66 * bell(z, s["lip"] - 3.2, 3.9))
        )
        fullness = s["apple"] * bell(a, 42.0, 25.0) * bell(z, -33.0, 22.0)
        return (nose + pad + fullness) * fade(z, -107.0, -92.0)

    def profile(self, x, z, cosine=None):
        w, m, b, f = interp(z, self.table)
        c = cosine if cosine is not None else np.sqrt(np.maximum(0.0, 1 - (x / np.maximum(w, 1.0e-3)) ** 2))
        bias = self.s["round"] * fade(z, -101.0, -28.0) * fade(z, 140.0, 70.0)
        front = m + (f - m) * c * (1 + bias * (1 - c * c)) + self.detail(x, z) * fade(c, 0, 0.35)
        back = m + (m - b) * c
        # 두개 측면의 접선 속도를 앞뒤에서 맞춘다.
        span = ((m - b) + (f - m) * (1 + bias)) * 0.5
        front += c * (span - (f - m) * (1 + bias)) * (1 - c) ** 3
        back += c * (span - (m - b)) * (1 + c) ** 3
        val = np.where(c >= 0, front, back)
        e = self.s
        r = e["r"] + (1.25 if self.kind in ("Portrayal", "Mask", "Shell") else 1.8)
        rho = (np.abs(x) - e["cx"]) ** 2 + z * z
        orb = e["cd"] + np.sqrt(np.maximum(r * r - rho, 0.0))
        if self.kind in ("Portrayal", "Mask", "Shell"):
            val = val - 2.4 * bell(np.abs(x), 36.0, 25.0) * bell(z, 0.0, 32.0) * fade(c, 0.1, 0.4)
            if "shelf" in e:
                val -= 6.2 * bell(np.abs(x), 42.5, 19.6) * bell(z, -0.5, 31.0) * fade(c, 0.0, 0.37)
                val += 0.95 * bell(np.abs(x), 9.0, 11.0) * bell(z, -4.0, 24.0) * fade(c, 0.04, 0.56)
            if self.kind == "Shell":
                val -= 3.2 * bell(np.abs(x), 25.0, 12.4) * bell(z, 2.0, 22.0) * fade(c, 0.13, 0.56)
                val -= 1.3 * bell(np.abs(x), 54.0, 26.0) * bell(z, 0.0, 26.0) * fade(c, 0.13, 0.56)
                val += 0.63 * bell(x, 0.0, 13.0) * bell(z, -84.0, 7.0) * fade(c, 0.18, 0.5)
            val += (
                bell(x, 0, 22.4)
                * (-1.05 * bell(z, -56.0, 5.0) + 0.69 * bell(z, -66.0, 3.0) - 0.82 * bell(z, -74.0, 4.0))
                * fade(c, 0.2, 0.6)
            )
            return val + fade(c, 0.0, 0.25) * fade(rho, r * r, (r - 3) ** 2) * 0.5 * (
                (orb - val) + np.sqrt((orb - val) ** 2 + 9)
            )
        dist = np.maximum(0.0, orb - val)
        raise_ = np.where(
            rho < r * r,
            (dist + np.sqrt((orb - val) ** 2 + 9.0) - np.abs(orb - val)) * 0.5 + dist * 0.5,
            0.0,
        )
        return val + raise_ * fade(c, 0.0, 0.25) * fade(rho, r * r, (r - 3) ** 2)

    def complexion(self, x, d, z):
        a = np.abs(x)
        rgb = color("ffecdf", "f3c2b2", 0.32 * fade(a, 53.0, 102.0) + 0.48 * fade(d, 54.0, -45.0))
        rgb = color(rgb, "f6a196", 0.40 * bell(a, 48.0, 21.0) * bell(z, -29.0, 13.5) * fade(d, 30.0, 80.0))
        rgb = color(rgb, "ea928c", 0.29 * bell(a, 0, 9.0) * bell(z, -32.0, 6.0) * fade(d, 74.0, 100.0))
        rgb = color(
            rgb, "dd9590", 0.20 * bell(z, self.s["lip"] - 5, 4.3) * bell(x, 0, 12) * fade(d, 65.0, 95.0)
        )
        rgb = color(rgb, "dc958a", 0.26 * bell(z, 20.0, 9.0) * bell(a, 43.0, 26.0) * fade(d, 46.0, 94.0))
        return color(rgb, "d59084", 0.42 * fade(z, -84.0, -114.0) * fade(d, 96.0, 43.0))

    def line(self, t, upper, shut=0.0, look=0.0, joy=False):
        # 장축 눈매의 측면 길이를 줄이고 아래쪽 외안각은 부드럽게 내린다.
        e = self.s
        x = mix(e["inner"], e["outer"], t)
        cycle = np.maximum(0.0, np.sin(t * pi))
        end = -3.05 + e["tilt"] * (t - 0.25)
        arc = cycle**0.665
        closed = end + (5.9 if joy else -1.32) * cycle**1.38
        if upper:
            opened = end + e["lid"] * arc * (1.08 - 0.16 * t) + look * (3.75 if look > 0 else 2.9) * cycle
        else:
            opened = (
                end - e["under"] * arc * (0.96 + 0.08 * t) + look * (1.42 if look > 0 else 2.45) * cycle
            )
        return x, mix(opened, closed, shut)

    def speech(self, t, key):
        u = 2 * t - 1
        a = np.abs(u)
        v = 1 - u * u
        active = lambda label: float(key == label)
        smile = active("Smile")
        opening = active("JawOpen")
        tense = active("Press")
        pull = active("Pull")
        purse = active("Purse")
        x = u * (self.s["mouth"] + 3.38 * smile + 3.4 * pull - 0.63 * tense - 6.4 * purse - 0.31 * opening)
        arc = self.s["smirk"] * (a**1.85 - 0.26)
        z = (
            self.s["lip"]
            + arc
            + smile * (5.35 * u * u - 0.15)
            + pull * (2.1 * u * u - 0.24)
            - 0.72 * tense * v
            - 1.46 * purse * u * u
        )
        separation = opening * (12.4 * v**0.78)
        return (
            x,
            z + 0.03 * fade(v, 0, 0.10) + separation * 0.22,
            z - 0.03 * fade(v, 0, 0.10) - separation * 0.78,
        )

    def oral_depth(self, x, z, key):
        a = np.abs(x)
        q = self.profile(x, z)
        amount = {
            "JawOpen": -0.85,
            "Smile": 0.06,
            "Press": -0.34,
            "Pull": -0.20,
            "Purse": 2.52,
            "Forward": 2.8,
            "Cheek": 1.08,
        }.get(key, 0)
        w = (
            bell(x, 0.0, 34.0) * bell(z, -68.0, 17.0)
            if key != "Forward"
            else bell(x, 0, 36.0) * bell(z, -85.0, 28.0)
        )
        if key == "Cheek":
            w = bell(a, 42.0, 25.0) * bell(z, -43.0, 15.0)
        return q + amount * w


def finish_profile():
    table, settings = DESIGNS["Cameo"]
    w, t, b, f = table.copy()
    z = np.asarray(LEVEL, float)
    # 볼 하단 폭은 원안과 맞추고 아랫입술 밑은 작고 완만한 오목면으로 받친다.
    w += 2.08 * bell(z, -18, 40) + 2.30 * bell(z, -98, 7) * fade(z, -108, -103)
    t += 12.5 * bell(z, -9, 45)
    b[:9] = [101, 90, 74, 56, 34, 18, 6, -6, -17]
    f += -1.2 * bell(z, -76, 5) + 0.53 * bell(z, -91, 8) - 0.83 * bell(z, -53, 7)
    f -= 1.44 * bell(z, -8.0, 27.0)
    t += 0.5 * bell(z, -66, 22)
    e = dict(
        settings,
        r=38.7,
        cx=40.8,
        cd=61.85,
        time=0.355,
        outer=72.2,
        inner=21.35,
        round=0.391,
        nose=10.9,
        muzzle=1.07,
    )
    return np.array([w, t, b, f]), e


DESIGNS["Portrayal"] = finish_profile()


def mask_profile():
    table, e = finish_profile()
    return table, dict(e, shelf=1.15, rimtime=0.080, cd=62.0, cx=40.0, r=38.35, outer=71.9)


DESIGNS["Mask"] = mask_profile()


def shell_profile():
    table, e = mask_profile()
    return table, dict(
        e,
        shelf=1.56,
        rimtime=0.093,
        cd=61.66,
        cx=39.35,
        r=38.0,
        outer=71.4,
        inner=21.0,
        lid=20.95,
        under=15.70,
        tilt=-1.92,
        iris=(15.33, 19.38),
        nose=10.6,
        root=7.1,
    )


DESIGNS["Shell"] = shell_profile()
