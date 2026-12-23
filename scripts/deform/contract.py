"""검사 설정과 가동 표본. 작업별 기준은 원화와 함께 잠근다."""
import re
from ..base import digest, finite, need, nonempty, read, safe, token

FILE = "deformation.json"
REV = 1
MODES = ("native", "glb")


def defaults():
    return dict(version=REV, min_length_mm=1., min_change_mm=1.,
                length_ratio=[.6, 1.65], area_ratio=[.5, 2.], side_tolerance_mm=.05, side_weight_max=1e-6,
                pairs=[], coupled=[], layers=[])


def automatic(profile):
    """명확한 좌우 말단 이름만 추천한다. 나머지는 보존한 관절표에서 직접 지목한다."""
    known = re.compile(r"(lowerarm|forearm|elbow|calf|knee|shin|wrist|hand|foot|ankle|ball|"
                       r"(index|middle|ring|thumb|pinky)[_.-]?\d*)[_.-](l|left)$", re.I)
    table = profile["joints"]
    ids = {k.casefold(): k for k in table}
    for k, spec in table.items():
        m = known.fullmatch(k)
        if not m or spec["mode"] != "skin":
            continue
        other = k[:m.start(3)] + ("r" if len(m[3]) == 1 else "right")
        key = ids.get(other.casefold())
        if key and table[key]["mode"] == "skin":
            yield tuple(sorted((k, key)))


def pairs(config, profile):
    result = set(automatic(profile))
    named = set()
    for field in ("pairs", "coupled"):
        entries = config[field]
        need(isinstance(entries, list), field + " 목록 오류")
        for item in entries:
            need(isinstance(item, dict) and set(item) == {"bones", "reason"}, field + " 항목 오류")
            nonempty(item["reason"], "분리 또는 연동 근거")
            ab = item["bones"]
            need(isinstance(ab, list) and len(ab) == 2 and ab[0] != ab[1] and
                 all(isinstance(b, str) and b in profile["joints"] and
                     profile["joints"][b].get("bands") for b in ab), "좌우 관절·단면을 확인하세요.")
            pair = tuple(sorted(ab))
            need(pair not in named, "좌우 관절쌍 중복")
            named.add(pair)
            if field == "pairs":
                result.add(pair)
            else:
                need(pair in result, "자동 분리 쌍에 한해 연동 근거를 등록하세요.")
                result.remove(pair)
    return sorted(result)


def validate(config, profile):
    need(isinstance(config, dict) and set(config) == set(defaults()) and
         type(config["version"]) is int and config["version"] == REV, "변형 검사 설정 항목 또는 버전 오류")
    for name in ("min_length_mm", "min_change_mm", "side_tolerance_mm"):
        need(finite(config[name]) and config[name] >= 0, name + "은 음수가 될 수 없습니다.")
    need(finite(config["side_weight_max"]) and 0 <= config["side_weight_max"] < 1, "직접 가중치 허용 범위 오류")
    for name in ("length_ratio", "area_ratio"):
        r = config[name]
        need(isinstance(r, list) and len(r) == 2 and all(map(finite, r)) and 0 < r[0] < 1 < r[1],
             name + "은 1 양쪽의 양수 두 개로 지정하세요.")
    joints = profile["joints"]
    bands = profile.get("bands", {})
    for k, spec in joints.items():
        if spec["mode"] == "skin":
            need(spec.get("bands") and all(b in bands for b in spec["bands"]), "단면 누락 " + k)
    pairs(config, profile)
    need(isinstance(config["layers"], list), "layers는 추가 표면 목록입니다.")
    ids = set()
    for entry in config["layers"]:
        need(isinstance(entry, dict) and set(entry) == {"mesh", "bones"}, "추가 표면의 mesh와 bones 필요")
        mesh = token(entry["mesh"])
        names = entry["bones"]
        need(mesh not in ids and isinstance(names, list) and names and
             all(isinstance(n, str) and n in joints for n in names) and len(set(names)) == len(names),
             mesh + " 부품 중복 또는 연결할 시험 본 오류")
        ids.add(mesh)
    return config


def frozen(folder, plan, inputs=None):
    enabled = plan.get("deformation") == REV
    if inputs is not None:
        need(enabled == (FILE in inputs), "변형 검사 등록과 잠금이 다릅니다.")
    if not enabled:
        return []
    cfg = validate(read(folder, FILE), read(folder, "joints.json"))
    declared = {v["id"] for stage in plan["stages"] for v in stage["parts"]}
    need(all(v["mesh"] in declared for v in cfg["layers"]), "미등록 변형 검사 부품")
    return [safe(folder, FILE, file=True)]


def scenarios(config, profile):
    """한 번의 평가로 같은 자세의 모든 관심 영역을 잰다."""
    mirrors = {}
    for a, b in pairs(config, profile):
        for fixed, moving in ((a, b), (b, a)):
            mirrors.setdefault(moving, []).append(fixed)
    layers = config["layers"]
    for bone, spec in profile["joints"].items():
        areas = ["band/" + k for k in spec.get("bands", [])]
        areas.extend("layer/" + v["mesh"] for v in layers if bone in v["bones"])
        fixed = mirrors.get(bone, [])
        if not areas and not fixed:
            continue
        for axis in spec["axes"]:
            for deg in axis["sample"]:
                yield dict(kind="axis", name=axis["id"], bone=bone, sample=deg,
                           vector=axis["vector"], regions=areas, fixed=fixed)
    for clip in profile.get("clips", []):
        areas = ["band/" + k for k in clip.get("bands", list(profile.get("bands", {})))]
        areas.extend("layer/" + v["mesh"] for v in layers)
        if areas:
            count = clip.get("samples")
            need(type(count) is int and count >= 2, "변형 검사용 클립에는 samples를 지정하세요.")
            for idx in range(count):
                yield dict(kind="clip", name=clip["id"], sample=idx, count=count, regions=areas, fixed=[])


def context(plan, manifest, config, profile):
    return {"rules": digest(config), "references": [q["sha256"] for q in manifest["sources"]],
            "views": digest([{k: v.get(k) for k in ("id", "image", "camera", "pose", "crop")}
                             for v in plan.get("views", [])]),
            "bands": {k: digest(d) for k, d in profile.get("bands", {}).items()}}
