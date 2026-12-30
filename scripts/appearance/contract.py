"""신규 외관 검사 설정. 입력 잠금 전부터 인계본 검사까지 같은 규칙을 사용한다."""

from ..base import ROOT, need, safe, read, hashes, sha, names, finite, nonempty, vector
from ..plan import parts, shown
from . import shape

REV = 1
FILE = "appearance.json"
STYLES = ("neutral", "anime", "semi_real", "realistic")
ANGLES = tuple(range(0, 360, 45))
FACE = (270, 315, 0, 45, 90)


def defaults():
    return dict(
        version=REV,
        style="neutral",
        fit=shape.defaults(),
        size=768,
        base_parts=[],
        face_parts=[],
        face=None,
        perspective=None,
        extra=[],
        slices=[],
        cheek=None,
        seams=[],
        contacts=[],
        poses=[],
        grounding=None,
        materials=[],
        target_viewer="",
        notes=[],
    )


def tool_hashes(stage):
    paths = [ROOT / "scripts" / p for p in ("plan.py", "reference/inputs.py", "workflow.py")]
    home = ROOT / "scripts" / "appearance"
    if stage == "assembly":
        paths.extend(
            p for p in home.rglob("*") if p.suffix in {".py", ".js", ".mjs", ".json", ".html", ".css", ".hdr"}
        )
    else:
        paths.extend(
            home / s for s in ("contract.py", "shape.py", "proportions.py", "sections.py", "display.py")
        )
    paths.append(ROOT / "scripts/bases/tune.py")
    paths.extend([ROOT / shape.INDEX, ROOT / shape.ARCHIVE])
    return hashes(ROOT, paths)


def _records(entries, label):
    need(isinstance(entries, list) and all(isinstance(q, dict) for q in entries), label + " 배열 필요")
    names([e["id"] for e in entries], label)
    return entries


def _num(value, label, minimum=0.0, positive=False):
    need(finite(value) and (value > minimum if positive else value >= minimum), label + " 수치 오류")


def _indices(values, least, label):
    need(
        isinstance(values, list)
        and len(values) >= least
        and all(type(i) is int and i >= 0 for i in values)
        and len(values) == len(set(values)),
        label + " 정점 번호 오류",
    )


def validate(cfg, plan, joints=None):
    need(isinstance(cfg, dict) and set(cfg) == set(defaults()), "appearance.json 항목을 확인하세요.")
    need(type(cfg["version"]) is int and cfg["version"] == REV, "외관 검사 형식 오류")
    need(
        cfg["style"] in STYLES and type(cfg["size"]) is int and 256 <= cfg["size"] <= 2048,
        "스타일 또는 촬영 크기 오류",
    )
    shape.validate(cfg)
    need(not shape.active(cfg) or plan["kind"] == "character", "체형 지정은 사람형에서만 지원합니다.")
    catalog = parts(plan)

    def part(key):
        need(key in catalog, f"외관 검사 대상 부품 누락 {key}")

    for key in ("base_parts", "face_parts"):
        for name in names(cfg[key], key):
            part(name)
    need(
        isinstance(cfg["target_viewer"], str)
        and cfg["target_viewer"] == cfg["target_viewer"].strip()
        and isinstance(cfg["notes"], list),
        "외부 뷰어와 메모를 확인하세요.",
    )
    need(plan.get("wardrobe") or not cfg["base_parts"], "착장이 없으면 소체를 별도로 지정하지 않습니다.")
    states, _ = selection(plan, cfg)
    if "gaze" in plan:
        from ..gaze.contract import bind
        bind(plan, states, joints)
    refinement = plan.get("form", {}).get("refinement")
    if refinement:
        oral = refinement["oral"]
        if oral and cfg["cheek"]:
            need(cfg["cheek"]["part"] == oral["skin"], "입 주변 분리 사진과 안면 단면의 피부 부품이 다릅니다.")
        for region in refinement["regions"]:
            if region["action"] == "body":
                need(region["part"] in states.get("base", ()), "소체 전환을 확인할 부품이 가려졌습니다.")
    for s in cfg["notes"]:
        nonempty(s, "외관 메모")
    if cfg["face"] is not None:
        vector(cfg["face"]["center_m"], 3, "얼굴 중심")
        _num(cfg["face"]["span_m"], "얼굴 구도", positive=True)
    if cfg["perspective"] is not None:
        cam = cfg["perspective"]
        _num(cam["distance_m"], "원근 거리", positive=True)
        need(
            finite(cam["vfov_deg"]) and 1 <= cam["vfov_deg"] < 170 and cam["side"] in (-45, 45),
            "원근 시야각·방위 오류",
        )
    for view in _records(cfg["extra"], "추가 구도"):
        need(
            finite(view["yaw"]) and finite(view["elevation"]) and abs(view["elevation"]) < 90,
            "방위와 고도 오류",
        )
    for section in _records(cfg["slices"], "단면"):
        part(section["part"])
        vector(section["center_m"], 3, "단면 내부 기준점")
        if "step_mm" in section:
            _num(section["step_mm"], "이웃 단면 간격", positive=True)
    if cfg["cheek"] is not None:
        face = cfg["cheek"]
        part(face["part"])
        for k in ("mouth_z_m", "eye_z_m", "mid_x_m", "iris_dx_m"):
            need(finite(face[k]), "얼굴 단면 기준 오류")
        need(face["eye_z_m"] > face["mouth_z_m"] and face["iris_dx_m"] > 0, "눈선·입·홍채 상대 위치 오류")
    if cfg["grounding"] is not None:
        check = cfg["grounding"]
        need(finite(check["plane_m"]), "접지면 오류")
        _num(check["tolerance_mm"], "접지 허용치")
        for name in names(check["parts"], "지지 부품", 1):
            part(name)
    for m in _records(cfg["materials"], "재질 의도"):
        part(m["part"])
        need(
            m["alpha"] in ("OPAQUE", "MASK", "BLEND") and type(m["double_sided"]) is bool,
            "알파와 뒷면 조건 오류",
        )
    used = set()
    for s in _records(cfg["seams"], "이음"):
        need(s["kind"] in ("continuous", "gap") and type(s["closed"]) is bool, "이음 유형 오류")
        for end in ("a", "b"):
            part(s[end]["part"])
            _indices(s[end]["vertices"], 3 if s["closed"] else 2, "이음 양쪽")
        need(
            s["a"]["part"] != s["b"]["part"] or not set(s["a"]["vertices"]) & set(s["b"]["vertices"]),
            "같은 이음 정점을 양쪽에 쓸 수 없습니다.",
        )
        _num(s["max_mm"], "이음 최대")
        _num(s.get("min_mm", 0), "이음 최소")
        need(s.get("min_mm", 0) <= s["max_mm"], "이음 간격 역전")
    for c in _records(cfg["contacts"], "접촉"):
        names(c["parts"], "접촉 쌍", 2)
        need(len(c["parts"]) == 2, "접촉은 부품 두 개")
        a, b = c["parts"]
        part(a)
        part(b)
        pair = tuple(sorted((a, b)))
        need(pair not in used, "접촉 쌍 중복")
        used.add(pair)
        if "reach" in c:
            need("form" in plan and c["reach"], "접촉 거리 표본은 1.6 이후 작업에 지정합니다.")
            for item in _records(c["reach"], "필수 접촉"):
                fields = {"id", "points", "surface", "at", "min_mm", "max_mm"}
                need(set(item) == fields or (refinement and set(item) == fields | {"purpose"}),
                     "접촉 지점·상대 면·동작 표본·거리 범위를 지정하세요.")
                _indices(item["points"], 1, "접촉점")
                _indices(item["surface"], 3, "접촉면")
                _num(item["min_mm"], "최소 접촉 거리")
                _num(item["max_mm"], "최대 접촉 거리")
                if "purpose" in item:
                    need(item["purpose"] in ("touch", "clearance", "thickness")
                         and (item["purpose"] == "touch" or item["min_mm"] > 0),
                         "접촉, 양의 이격 또는 두께를 구분하세요.")
                need(item["max_mm"] >= item["min_mm"] and isinstance(item["at"], list)
                     and item["at"] and all(isinstance(x,str) for x in item["at"])
                     and len(set(item["at"])) == len(item["at"]), "접촉 표본이나 거리 범위 오류")
        if "allow" in c:
            zone = c["allow"]
            need(
                isinstance(zone, dict)
                and set(zone) <= set(c["parts"]) | {"why", "poses"}
                and not set(c["parts"]) & {"poses", "why"},
                "접촉 제한 항목 오류",
            )
            for name in c["parts"]:
                _indices(zone[name], 3, "고정부 " + name)
            nonempty(zone["why"], "접촉 예외 사유")
            if "poses" in zone:
                tags = zone["poses"]
                need(
                    isinstance(tags, list)
                    and tags
                    and all(isinstance(t, str) and t for t in tags)
                    and len(set(tags)) == len(tags),
                    "접촉 허용 자세 지정 오류",
                )
    for pose in _records(cfg["poses"], "복합 동작"):
        need(pose["id"] not in ("rest", "clothing"), "동작 이름 중복")
        sequence = pose["samples"]
        need(
            isinstance(sequence, list)
            and 4 <= len(sequence) <= 241
            and sequence[0] == sequence[-1] == 0
            and 1 in sequence
            and all(finite(x) and 0 <= x <= 1 for x in sequence)
            and any(0 < x < 1 for x in sequence),
            "복합 동작에는 중립·중간·끝·복귀가 필요합니다.",
        )
        need(pose.get("rotations") or pose.get("morphs"), "동작 대상 누락")
        if "shots" in pose:
            _indices(pose["shots"], 0, "촬영할 동작 표본")
            need(all(i < len(sequence) for i in pose["shots"]), "동작 촬영 표본 번호 초과")
        if "camera" in pose:
            cam = pose["camera"]
            vector(cam["center_m"], 3, "동작 촬영 중심")
            _num(cam["span_m"], "동작 촬영 폭", positive=True)
            need(
                finite(cam["yaw"]) and finite(cam["elevation"]) and abs(cam["elevation"]) < 90,
                "동작 촬영 방위와 고도 오류",
            )
        if "parts" in pose:
            for label in names(pose["parts"], "동작 촬영 부품", 1):
                part(label)
        need(
            all(
                isinstance(pose.get(k, []), list) and all(isinstance(r, dict) for r in pose.get(k, []))
                for k in ("rotations", "morphs")
            ),
            "동작 설정은 배열입니다.",
        )
        seen = set()
        for m in pose.get("morphs", []):
            need(set(m) == {"part", "key", "value"}, "복합 모프는 두 형식의 같은 부품·키에 적용합니다.")
            part(m["part"])
            nonempty(m["key"], "모프 이름")
            need(("m", m["part"], m["key"]) not in seen, "동작 표정 중복")
            seen.add(("m", m["part"], m["key"]))
            need(finite(m["value"]) and 0 <= m["value"] <= 1, "모프 계수 범위 오류")
        for rot in pose.get("rotations", []):
            need(("r", rot["bone"], rot["axis"]) not in seen, "동작 축 중복")
            seen.add(("r", rot["bone"], rot["axis"]))
            axes = (joints or {}).get("joints", {}).get(rot["bone"], {}).get("axes", [])
            axis = next((a for a in axes if a["id"] == rot["axis"]), None)
            need(
                axis is not None
                and finite(rot["degrees"])
                and axis["limit"][0] <= rot["degrees"] <= axis["limit"][1],
                "등록하지 않은 축 또는 동작 범위 초과 " + rot["bone"],
            )
    return cfg


def pose_frames(cfg):
    frames = {}
    for pose in cfg["poses"]:
        samples = pose["samples"]
        middle = min((i for i, x in enumerate(samples) if 0 < x < 1), key=lambda i: abs(samples[i] - 0.5))
        for i in pose.get("shots", [0, middle, samples.index(1.0), len(samples) - 1]):
            frames[pose["id"] + "/" + str(i)] = pose
    return frames


def contact_poses(config, cloth):
    ids = {"rest"} | {q["id"] for q in config["poses"]}
    ids.update("clothing/" + q["id"] for q in cloth.get("poses", []) if q.get("rotations") or q.get("morphs"))
    for rule in config["contacts"]:
        need(set(rule.get("allow", {}).get("poses", [])) <= ids, "접촉 예외 자세가 등록되지 않았습니다.")
        labels = {"rest"} | {s for s in ids if s.startswith("clothing/")}
        labels.update(row["id"] + "/" + str(i) for row in config["poses"] for i in range(len(row["samples"])))
        for item in rule.get("reach", []):
            need(set(item["at"]) <= labels, "실제 접촉을 확인할 자세·표본을 지정하세요.")


def frozen(folder, plan, inputs=None):
    cfg = read(folder, FILE)
    if inputs is not None:
        need(inputs.get(FILE) == sha(safe(folder, FILE, file=True)), "외관 검사 설정이 잠금과 다릅니다.")
    joints = read(folder, "joints.json") if plan["rig"] else None
    validate(cfg, plan, joints)
    if shape.active(cfg):
        from ..bases.library import SELECTED

        selected = read(folder, SELECTED)["model"]
        need(
            selected["family"] == "mpfb" and selected["topology"] == shape.catalog()["topology"],
            "hm08 소체를 먼저 등록하세요.",
        )
    old = read(folder, "clothing.json") if plan["wardrobe"] else {}
    contact_poses(cfg, old)
    if "form" in plan and plan["wardrobe"]:
        body = plan["form"]["body"]
        base = set(selection(plan, cfg)[0]["base"])
        need((set(body["weights"]) | set(body["supports"]) | {r["part"] for r in plan["form"]["protected"]}) <= base,
             "소체 표시 부품에 실제 전환 키·지지점·보호점의 부품을 포함하세요.")
    if plan["wardrobe"]:
        limited = {frozenset(r["parts"]) for r in cfg["contacts"]}
        need(
            all(frozenset([r["a"], r["b"]]) in limited for r in old.get("allowed_contacts", [])),
            "허용 접촉 부품쌍은 contacts에서 검사 범위를 명시하세요.",
        )
    return [folder / FILE]


def selection(plan, cfg):
    """공통 투영에 쓸 표시 목록. 원화에 등록한 앞면의 표시 조건을 우선한다."""
    catalog = parts(plan)

    def level(name):
        v = next(
            (v for v in plan["views"] if v.get("level", "look") == name and v["direction"] == "front"), None
        )
        if v is None:
            v = next((v for v in plan["views"] if v.get("level", "look") == name), None)
        return shown(catalog, v) if v else []

    full = sorted(catalog)
    base = cfg["base_parts"] or level("doll")
    if not base and plan["kind"] == "character":
        base = sorted(parts(plan, "body"))
    if not base and plan.get("wardrobe"):
        base = sorted(parts(plan, plan["stages"][0]["id"]))
    states = {"worn": full}
    if plan.get("wardrobe"):
        need(base and set(base) < set(full), "착장과 구분되는 base_parts를 등록하세요.")
        states = {"base": sorted(base), **states}
    return states, sorted(cfg["face_parts"] or level("head"))
