"""Blender에서 평가한 정점과 실제 면 목록을 직교 투영해 와이어프레임 도면을 만든다."""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scripts.bases.sections import unit

PAPER = "#f5f8fa"
DARK = "#122b42"
MUTED = "#4d687b"
ACCENT = "#00776f"
SS = 3
NAMES = {"human_male": "Male", "human_female": "Female", "human_child": "Child",
         "hero_male": "Hero male", "hero_female": "Hero female"}


@lru_cache(maxsize=20)
def font(size, bold):
    for name in (["segoeuib.ttf", "DejaVuSans-Bold.ttf"] if bold else ["segoeui.ttf", "DejaVuSans.ttf"]):
        try:
            return ImageFont.truetype(name, size * SS)
        except OSError:
            pass
    return ImageFont.load_default(size * SS)


class Sheet:
    def __init__(self, w, h):
        self.size = w, h
        self.paper = Image.new("RGB", (w * SS, h * SS), PAPER)
        self.ink = ImageDraw.Draw(self.paper)

    def label(self, x, y, string, size, color=DARK, bold=False, anchor="lm"):
        self.ink.text((x * SS, y * SS), string, font=font(size, bold), fill=color, anchor=anchor)

    def box(self, x, y, w, h, color):
        self.ink.rectangle((x * SS, y * SS, (x + w) * SS, (y + h) * SS), fill=color)

    def draw(self, packet, box, view=(0, -1, 0), up=(0, 0, 1), center=None, span=None,
             frame="rest", edges=1, used=None, paper=PAPER):
        x, y, w, h = box
        view = unit(np.array(view))
        right = unit(np.cross(up, view))
        basis = np.stack([right, np.cross(view, right), view])
        v = packet[frame]
        xyz = v @ basis.T
        if center is None:
            mid = (xyz.min(0) + xyz.max(0)) * .5
            scale = min(w / np.ptp(xyz[:, 0]), h / np.ptp(xyz[:, 1])) * .965
        else:
            mid = basis @ center
            scale = h / span
        xy = (xyz[:, :2] - mid[:2]) * [scale, -scale] + [w / 2, h / 2]
        faces = packet["faces"]
        pos = xyz[faces]
        normals = np.cross(pos[:, 1] - pos[:, 0], pos[:, -1] - pos[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-12)
        valid = np.ones(len(faces), dtype=bool)
        if used is not None:
            valid &= used
        valid &= (xy[faces].max(axis=1) >= 0).all(axis=1) & (xy[faces].min(axis=1) <= [w, h]).all(axis=1)
        # 큰 면부터 축약하지 않고, 원래 면 경계를 그대로 투영한다. 이 도면은 육안 참조용이다.
        visible = np.flatnonzero(valid)
        order = visible[np.argsort(pos[visible, :, 2].mean(axis=1))]
        key = np.maximum(0, normals @ unit(np.array([-.44, .56, .78])))
        light = .70 + .20 * key + .12 * np.clip(normals[:, 2], 0, 1)
        tints = np.array([[229, 235, 241], [136, 198, 218], [134, 161, 192], [91, 218, 194]])
        colors = np.minimum(255, light[:, None] * tints[packet["materials"]]).astype(int)
        layer = Image.new("RGB", (w * SS, h * SS), paper)
        pen = ImageDraw.Draw(layer)
        xy = np.rint(xy * SS).astype(int)
        for i in order:
            poly = tuple(xy[faces[i]].ravel().tolist())
            pen.polygon(poly, fill=tuple(colors[i].tolist()), outline="#26445a" if edges else None,
                        width=edges or 1)
        self.paper.paste(layer, (x * SS, y * SS))

    def save(self, path):
        image = self.paper.resize(self.size, Image.Resampling.LANCZOS)
        image.save(path, quality=94, subsampling=0, optimize=True)


def sheet(packet, report, path):
    stats = report["native"]
    ident = report["id"]
    quads = packet["faces"].shape[1] == 4
    banner = "MPFB   /   QUAD CAGE" if quads else "QUATERNIUS   /   TRIANGLE MESH"
    page = Sheet(2080, 1580)
    page.box(0, 0, 2080, 118, DARK)
    page.label(50, 56, "D3D", 38, "#63dfc7", True)
    page.label(161, 56, NAMES[ident] + "   /   " + banner, 30, "white", True)
    page.label(2022, 43, f"{stats['vertices']:,} vertices    /    {stats['faces']:,} faces", 25, "white", True, "rm")
    page.label(2022, 79, f"{stats['bones']} bones    /    {len(stats['keys'])} expression keys", 21, "#bdd1e3", False, "rm")
    for x, full_width, title, view in [(35, 780, "Front", (0, -1, 0)), (845, 390, "Profile", (1, 0, 0)),
                                       (1265, 780, "Back", (0, 1, 0))]:
        height = 806 if quads else 708
        page.draw(packet, (x, 143 + (818 - height) // 2, full_width, height), view, edges=1)
        page.label(x + full_width / 2, 969, title, 25, MUTED, True, "mm")
    page.box(42, 1012, 1996, 2, "#c8dade")
    v = packet["rest"]
    height = np.ptp(v[:, 2])
    hand = packet["hand_l"]
    index = packet["index_01_l"]
    pinky = packet["pinky_01_l"]
    finger = packet["middle_03_l"]
    wrist = unit(finger - hand)
    normal = unit(np.cross(wrist, pinky - index))
    elbow = packet["lowerarm_l"]
    knee = packet["calf_l"]
    neck = packet["neck_01"]
    centers = v[packet["faces"]].mean(axis=1)
    head = (packet["head"] if quads else packet["Head"]).copy()
    head[2] = height * (.923 if quads else .931)
    head[1] = (head[1] + neck[1]) * .5
    parts = [
        ("Face", head, .194, (.13, -1, .05), (0, 0, 1), "rest", None),
        ("Fingers", .41 * hand + .59 * finger, np.linalg.norm(finger - hand) * 1.56 / height,
         normal + wrist * .1, wrist, "rest", np.linalg.norm(centers - hand, axis=1) < height * .16),
        ("Elbow", elbow, .185, unit(np.cross(elbow - packet["upperarm_l"], [0, -1, 0])),
         unit(packet["upperarm_l"] - elbow), "bend_100", packet["elbow_faces"]),
        ("Knee", knee, .215, (1, .15, .05), (0, 0, 1), "bend_100", centers[:, 0] > 0),
    ]
    for i, (label, mid, scale, camera, up, state, mask) in enumerate(parts):
        x = 42 + i * 507
        page.draw(packet, (x, 1050, 474, 406), camera, up, mid, height * scale,
                  frame=state, edges=2, used=mask, paper="#e6eef3")
        page.label(x, 1500, label, 28, DARK, True)
        page.label(x + 474, 1502, "BENT" if state == "bend_100" else "REST", 19, ACCENT, True, "rm")
    page.save(path)


def gallery(packets, reports, path):
    keys = list(packets)
    page = Sheet(1800, 712)
    page.box(0, 0, 1800, 95, DARK)
    page.label(42, 46, "D3D    /    Base meshes", 34, "white", True)
    page.label(1756, 48, "CC0     /     BLEND  +  GLB", 23, "#78e7d2", True, "rm")
    for x, w, text in [(32, 972, "MAKEHUMAN  MPFB     /     QUADS  +  FACIAL SHAPES"),
                       (1030, 738, "QUATERNIUS     /     GAME MESHES")]:
        page.box(x, 127, w, 43, "#deeaef")
        page.label(x + 14, 148, text, 18, MUTED, True)
    x = 32
    for i, name in enumerate(keys):
        w = 324 if i < 3 else 369
        height = 404 if name != "human_child" else 331
        page.draw(packets[name], (x + 2, 590 - height, w - 4, height))
        page.label(x + w / 2, 622, NAMES[name], 26, DARK, True, "mm")
        stats = reports[name]["native"]
        page.label(x + w / 2, 661, f"{stats['triangles']:,} tris   /   {stats['bones']} bones",
                   18, MUTED, False, "mm")
        x += w + (26 if i == 2 else 0)
    page.save(path)


def motion(packets, path, facial=False):
    """정점 수가 같은 소체의 중립·중간·끝 변형을 고정 구도로 나란히 둔다."""
    keys = [k for k, v in packets.items() if not facial or "Blink_L_100" in v]
    states = ([("Neutral", "rest"), ("Left eyelid", "Blink_L_100"),
               ("Jaw open", "JawOpen_100"), ("Smile", "Smile_100")] if facial else
              [("Rest", "rest"), ("Half curl", "curl_050"), ("Full test angle", "curl_100")])
    width, height = (356, 332) if facial else (408, 300)
    w = 230 + len(states) * width
    page = Sheet(w, 142 + len(keys) * height)
    page.box(0, 0, w, 76, DARK)
    page.label(32, 36, "D3D    /    " + ("Expression keys" if facial else "Finger motion"), 28, "white", True)
    page.label(w - 32, 37, "BLENDER    /    EVALUATED MESH", 18, "#79e7d2", True, "rm")
    for i, (title, frame) in enumerate(states):
        page.label(207 + width * (i + .5), 104, title, 21, ACCENT, True, "mm")
        for j, key in enumerate(keys):
            data = packets[key]
            y = 130 + j * height
            if not i:
                page.label(26, y + height / 2, NAMES[key], 23, DARK, True)
            h = np.ptp(data["rest"][:, 2])
            if facial:
                view, up = (.24, -1., 0), (0, 0, 1)
                mid = data["head"].copy()
                mid[2] = h * (.924 if key == "human_child" else .935)
                span, active = .161 * h, None
            else:
                base = data["hand_l"]
                tip = data["middle_03_l"]
                up = unit(tip - base)
                spread = unit(data["pinky_01_l"] - data["index_01_l"])
                normal = unit(np.cross(up, spread))
                view = normal * .38 - spread * .84 + up * .19
                length = np.linalg.norm(tip - base)
                mid = .55 * base + .45 * tip - normal * length * .13
                span = length * 1.76
                centers = data["rest"][data["faces"]].mean(axis=1)
                active = np.linalg.norm(centers - base, axis=1) < .16 * h
            page.draw(data, (207 + i * width, y, width - 10, height - 10), view, up, mid,
                      span, frame, edges=1 if facial else 2, used=active, paper="#e6eef3")
    page.save(path)
