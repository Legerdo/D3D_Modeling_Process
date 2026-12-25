"""초안에 고정한 좌표에서 부위별 가설을 구성한다. 비교값은 미적 비율이 아니다."""

import numpy as np

from ..base import need, nonempty, token
from .contract import indices

FACE_OPTIONS = (
    ("입꼬리 깊이와 입술 받침", (("lip_arc", .46), ("oral_depth", .16))),
    ("아래 볼에서 옆면으로 넘어가는 위치", (("cheek_roll", .48), ("lip_arc", .16))),
    ("턱 폭과 앞면의 균형", (("jaw_width", .34), ("chin_plane", .35), ("oral_depth", -.12))),
)
SECTION_OPTIONS = (
    ("옆볼로 넘어가는 면을 완만하게", (("cheek_curve", .68),)),
    ("입선의 너비를 두고 받침을 얕게", (("lip_support", .70),)),
    ("옆볼과 입 주변을 함께 조금씩", (("cheek_curve", .40), ("lip_support", .42))),
)


def parse_options(options):
    from ..candidates.geometry import recipe
    need(isinstance(options, list) and 1 <= len(options) <= 12, "추가할 구조 해석은 1~12개입니다.")
    result = []
    for option in options:
        need(isinstance(option, dict) and set(option) == {"intent", "steps"}, "각 안에 intent와 steps가 필요합니다.")
        text = nonempty(option["intent"], "후보 해석").strip()
        steps = option["steps"]
        need(isinstance(steps, list) and steps, "변형 조합을 지정하세요.")
        checked = []
        for step in steps:
            need(isinstance(step, dict) and set(step) <= {"axis", "amount", "field"}, "후보 조합 형식 오류")
            checked.append(recipe(step["axis"], step["amount"], step.get("field")))
        result.append((text, checked))
    return result


def append(req, options):
    recipes, intents = dict(req["recipes"]), dict(req["intents"])
    for title, row in options:
        need(title not in intents.values() and row not in recipes.values(), "기존 후보의 해석 또는 조합이 중복됩니다.")
        key = f"cand_{len(recipes) + 1:02d}"
        intents[key] = title
        recipes[key] = row
    return dict(req, recipes=recipes, intents=intents)


def prepare(req):
    from ..candidates.geometry import recipe
    cfg = req["settings"]
    face = req["profile"] == "face"
    # 과거의 눈·볼 두 축을 명시해도 실제 판독 과제가 눈 영역으로 넓어지면 안 된다.
    focus = cfg.setdefault("focus", "lower_face" if face else "region")
    if isinstance(focus, list):
        indices(focus, "판독 영역", 3)
    else:
        need(focus == "region" or (face and focus == "lower_face"), "focus는 region, lower_face 또는 정점 배열입니다.")
    members = {req["object"]}
    need(isinstance(cfg.get("attachments", []), list), "부속 대응은 배열입니다.")
    if "contact_line" in cfg:
        indices(cfg["contact_line"], "공통 입선", 3)
    for item in cfg.get("attachments", []):
        need(isinstance(item, dict) and set(item) <= {"part", "role", "surface", "max_mm", "mode", "reason"},
             "부속 대응 설정 오류")
        part = token(item["part"])
        need(part in cfg.get("context", []) and part not in members, "함께 표시하는 부속을 한 번만 지정하세요.")
        members.add(part)
        nonempty(item["role"], "부속의 용도")
        mode = item.get("mode", "follow")
        need(mode in ("follow", "line", "fixed"), "부속은 지지면이나 접촉선을 따르거나 고정해야 합니다.")
        if mode == "line":
            need("contact_line" in cfg and "surface" not in item, "공통 입선과 지지면을 구분해 지정하세요.")
        if mode == "fixed":
            nonempty(item.get("reason"), "부속을 고정할 이유")
            need(not ({"surface", "max_mm"} & set(item)), "고정 부속에 이동 범위를 지정할 수 없습니다.")
        else:
            from ..base import finite
            need(finite(item.get("max_mm")) and item["max_mm"] > 0, "부속과 기준면의 최대 거리(mm)가 필요합니다.")
            if "surface" in item:
                indices(item["surface"], "부속 지지면", 3)
    if "contact_line" in cfg:
        need(any(r.get("mode") == "line" for r in cfg.get("attachments", [])), "공통 입선을 쓰는 부속이 없습니다.")
    req = dict(req, edition=2, intents={"cand_01": "공통 초안"})
    if "options" in cfg:
        need("axes" not in cfg, "axes와 options 중 하나만 사용하세요.")
        options = parse_options(cfg["options"])
        need(len(options) >= 3, "원형 외에 세 가지 이상의 구조 해석이 필요합니다.")
    elif face and "axes" not in cfg:
        preset = SECTION_OPTIONS if req.get("form_version") == 2 else FACE_OPTIONS
        options = [(label, [recipe(k, s) for k, s in steps]) for label, steps in preset]
    else:
        options = [(title, row) for title, row in zip(("첫 축", "둘째 축", "두 축의 조합"),
                                                      list(req["recipes"].values())[1:], strict=True)]
    return append(dict(req, recipes={"cand_01": []}), options)


def curve_request(req):
    from ..candidates.cli import CURVE_AXES
    used = any(step["axis"] in CURVE_AXES for row in req["recipes"].values() for step in row)
    if used or "sections" in req["settings"]:
        from tools.geometry.curves import DEFAULT_SECTIONS, section_table
        need(used and req.get("form_version") == 2 and req["profile"] == "face",
             "곡면 단면은 1.7 얼굴 후보에 단면 축과 함께 사용하세요.")
        cfg = req["settings"]
        cfg["sections"] = section_table(cfg.get("sections", DEFAULT_SECTIONS)).tolist()
    return req


def local(region, p):
    # W와 H는 모델 자체에 등록한 홍채의 중심선 거리와 눈~입 높이다.
    pts = p @ region.frame
    center, half = region.center, region.half
    guide = region.guide
    if guide:
        width = guide["iris_dx_m"]
        height = guide["eye_z_m"] - guide["mouth_z_m"]
        x0, z0 = guide["mid_x_m"], guide["mouth_z_m"]
    else:
        width, height = half[0] * .47, half[2] * .43
        x0, z0 = center[0], center[2] - half[2] * .46
    x = (pts[:, 0] - x0) / width
    z = (pts[:, 2] - z0) / height
    forward = (center[1] - pts[:, 1]) / half[1]
    return x, z, forward, width, height


def focus_mask(region, settings):
    focus = settings["focus"]
    if isinstance(focus, list):
        from ..candidates.geometry import index_mask
        mask = index_mask(len(region.xyz), focus, "판독 영역")
        need(region.mask[mask].all(), "판독 영역이 조형 영역을 벗어났습니다.")
    elif focus == "lower_face":
        x, z, f, _, _ = local(region, region.xyz)
        mask = region.mask & (abs(x) <= 1.1) & (z >= -.72) & (z <= .18) & (f > .20)
    else:
        mask = region.mask.copy()
    need(np.count_nonzero(mask & (region.gain > 0)) >= 3, "해석을 비교할 가동점이 부족합니다. focus와 얼굴 기준을 확인하세요.")
    return mask


def direction(region, p, axis):
    x, z, front, w, h = local(region, p)
    delta = np.zeros_like(p, dtype=float)

    def fade(t):
        return np.maximum(0., 1. - t * t) ** 3

    def patch(lateral, width, level, radius):
        return fade((abs(x) - lateral) / width) * fade((z - level) / radius)

    if axis in ("cheek_curve", "lip_support"):
        from tools.geometry.curves import curve_shift, DEFAULT_SECTIONS
        delta[:, 1] = w * curve_shift(region.sections or DEFAULT_SECTIONS, x, z, front, axis)
        return delta @ region.frame.T
    if axis == "lip_arc":
        # 입 양끝을 돌아 들어가게 하고 중앙과 양옆에 부드럽게 연결한다.
        delta[:, 1] = .085 * w * patch(.41, .42, .0, .34)
    elif axis == "oral_depth":
        delta[:, 1] = .065 * w * patch(0, .74, -.04, .40)
    elif axis == "cheek_roll":
        # 바깥쪽으로 넘어가는 지점만 옮긴다. 전체 가로 폭과 최대 돌출을 구별한다.
        delta[:, 1] = .095 * w * (patch(.72, .54, -.045, .49) - .42 * patch(1.16, .44, .02, .51))
    elif axis == "jaw_width":
        delta[:, 0] = .11 * w * x * patch(.56, .78, -.46, .46)
    elif axis == "chin_plane":
        delta[:, 1] = .07 * h * (patch(0, .81, -.56, .49) - .25 * patch(0, .55, -.23, .21))
    else:
        raise ValueError("알 수 없는 얼굴 조형 축")
    # 눈가와 목 뒤에서 변위와 일차 변화가 모두 사라지게 한다.
    t = np.clip(front * 2, 0, 1)
    return (delta * (t * t * (3 - 2 * t))[:, None]) @ region.frame.T
