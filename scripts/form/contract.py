"""처음 등록한 참고 자료와 실측의 쓰임을 조형 뒤에 뒤집을 수 없게 한다."""

from ..base import finite, names, need, nonempty, vector, token

VERSION = 2
CANDIDATES = 2
INPUTS = ("illustration", "measured")
ACTIONS = ("blink", "smile", "open")
EXTRA = {"press": "입술 압박", "pucker": "입술 오므림", "corner": "입꼬리 당김",
         "cheek": "볼 올림", "thrust": "턱 내밀기", "grip": "손 쥐기", "toe": "발가락 굽힘"}


def source_types(kind, count, requested=None):
    modes = requested or ["illustration" if kind == "character" else "measured"]
    need(len(modes) in (1, count) and all(m in INPUTS for m in modes),
         "원본 수만큼 --input-kind를 지정하거나 전체에 한 번만 지정하세요.")
    return modes * count if len(modes) == 1 else list(modes)


def defaults(modes, *, version=VERSION):
    data = dict(
        version=version,
        sources=list(modes),
        observations=[],
        expressions={},
        closures=[],
        body=dict(mode="hidden", reason="", weights={}, supports=[]),
        protected=[],
        bands=[],
        holdout=dict(yaw=52.5, elevation=-7.5),
    )
    if version == VERSION:
        data["refinement"] = dict(anchors=[], proposals=[], regions=[], pivots=[], oral=None)
    return data


def enhanced(plan):
    return plan.get("form", {}).get("version") == VERSION


def registration(manifest, plan):
    rev = manifest.get("candidates")
    need(isinstance(plan.get("candidates", {}), dict), "후보 계약 형식 오류")
    if rev != CANDIDATES:
        need("form" not in manifest and "form" not in plan, "구형 작업의 조형 계약 변경")
        need(plan.get("candidates", {}).get("version") != CANDIDATES, "최초 후보 계약 누락")
        return
    form, initial = plan.get("form"), manifest.get("form")
    need(type(rev) is int and manifest.get("version") == 3 and manifest.get("appearance") == 1
         and type(plan.get("candidates", {}).get("version")) is int
         and plan["candidates"]["version"] == CANDIDATES, "후보 표식 불일치")
    need(isinstance(initial, dict) and set(initial) == {"version", "sources"}
         and type(initial["version"]) is int and initial["version"] in (1, VERSION)
         and isinstance(form, dict) and type(form.get("version")) is int
         and form["version"] == initial["version"], "조형 계약 버전 누락 또는 변경")
    modes = initial["sources"]
    need(isinstance(modes, list) and len(modes) == len(manifest["sources"])
         and all(m in INPUTS for m in modes) and form.get("sources") == modes,
         "등록한 원본의 참고·실측 구분이 바뀌었습니다. 새 작업으로 시작하세요.")


def illustration(plan, view):
    return "form" in plan and plan["form"]["sources"][view["image"] - 1] == "illustration"


def indices(items, title, minimum=1):
    need(isinstance(items, list) and len(items) >= minimum
         and all(type(i) is int and i >= 0 for i in items) and len(set(items)) == len(items),
         title + " 정점 번호가 비었거나 중복·범위 오류가 있습니다.")
    return items


def records(rows, title):
    need(isinstance(rows, list) and all(isinstance(x, dict) for x in rows), title + " 배열 필요")
    names([row["id"] for row in rows], title)
    return rows


def validate(form, plan, views, parts):
    need(set(form) == set(defaults([], version=form["version"])), "plan.form 항목을 확인하세요.")
    if form["closures"]:
        from .lips import validate as validate_lips
        validate_lips(form["closures"], parts)
    need(isinstance(form["closures"], list), "입술 접촉 등록은 배열입니다.")
    for row in records(form["observations"], "관찰 대상"):
        need(set(row) <= {"id", "view", "kind", "note", "xy", "feature", "end"} and row["view"] in views
             and row["kind"] in ("line", "turn", "contact", "occluded", "identity"),
             "구도별 관찰 종류 또는 구도 오류")
        nonempty(row["note"], "관찰 근거")
        if "feature" in row or "end" in row:
            token(row["feature"], "관찰선 이름")
            need(row["kind"] == "line" and "xy" in row and "end" in row and row["xy"] != row["end"],
                 "비교할 가시선 양끝을 지정하세요.")
        for field in ("xy", "end"):
            if field not in row:
                continue
            w, h = views[row["view"]]["crop"][2:]
            x, y = vector(row[field], 2, "관찰 위치")
            need(0 <= x < w and 0 <= y < h, "영역을 벗어난 관찰 위치")
    active = set()
    expressions = form["expressions"]
    allowed = set(ACTIONS) | (set(EXTRA) if enhanced(plan) else set())
    need(isinstance(expressions, dict) and set(expressions) <= allowed, "표정 용도 오류")
    for action, mapping in expressions.items():
        need(isinstance(mapping, dict) and mapping and set(mapping) <= set(parts), action + " 부속 오류")
        for part, keys in mapping.items():
            need(isinstance(keys, list) and keys, part + " 표정 키 목록 오류")
            for key in keys:
                nonempty(key, part + " 표정 키")
                need((part, key) not in active, "같은 키를 두 번 적용할 수 없습니다.")
                active.add((part, key))
    body = form["body"]
    need(isinstance(body, dict) and set(body) == set(defaults([])["body"])
         and body["mode"] in ("same", "hidden", "morph") and isinstance(body["reason"], str),
         "소체는 same, hidden 또는 morph로 지정하세요.")
    morph = body["mode"] == "morph"
    if plan["wardrobe"]:
        nonempty(body["reason"], "소체 전환 또는 가림 해제만 가능한 이유")
    if body["mode"] != "hidden":
        need(plan["wardrobe"], "착장이 없는 경우 소체 전환을 지정하지 않습니다.")
    weights = body["weights"]
    need(isinstance(weights, dict) and set(weights) <= set(parts) and bool(weights) == morph,
         "실제 소체 전환에 필요한 부품과 키를 확인하세요.")
    for part, values in weights.items():
        need(isinstance(values, dict) and values, "소체 키가 비었습니다.")
        for key, val in values.items():
            nonempty(key, "소체 키")
            need(finite(val) and 0 <= val <= 1 and (part, key) not in active, "소체와 표정의 키 또는 계수 오류")
    support = names(body["supports"], "소체 지지 부품")
    need(set(support) <= set(parts) and (not support or morph), "소체 지지 부품 오류")
    for row in records(form["protected"], "소체 전환 보호"):
        need(set(row) == {"id", "part", "vertices", "max_mm"} and morph and row["part"] in parts
             and finite(row["max_mm"]) and row["max_mm"] >= 0, "보호점 부품과 최대 변위 확인")
        indices(row["vertices"], "소체 전환 보호")
    for row in records(form["bands"], "국소 단면"):
        need(set(row) == {"id", "part", "rings", "axis", "front"} and row["part"] in parts,
             "국소 단면 부품과 축 확인")
        need(isinstance(row["rings"], list) and len(row["rings"]) >= 2, "단면은 인접한 두 고리 이상")
        for ring in row["rings"]:
            indices(ring, "단면 고리", 3)
        from ..candidates.geometry import frame
        frame(row["axis"], row["front"])
    other = form["holdout"]
    if enhanced(plan):
        from .refinement import validate as validate_refinement
        validate_refinement(plan, views, parts)
    need(isinstance(other, dict) and set(other) == {"yaw", "elevation"} and finite(other["yaw"])
         and finite(other["elevation"]) and abs(other["elevation"]) < 90, "최종 별도 확인 구도 오류")
    if plan["candidates"]["face"]:
        from ..candidates.cli import CLAY
        used = {(v["camera"]["yaw"] % 360, v["camera"]["elevation"]) for v in views.values()
                if v["pose"] == "rest"}
        used.update((a % 360, 0) for a in CLAY)
        need((other["yaw"] % 360, other["elevation"]) not in used, "선발에서 사용하지 않은 확인 구도를 지정하세요.")


def coverage(plan):
    by_mode = {m: [v["id"] for v in plan["views"] if plan["form"]["sources"][v["image"] - 1] == m]
               for m in INPUTS}
    return dict(**by_mode, dimensions="registered" if by_mode["measured"] else "not_measured",
                body=plan["form"]["body"]["mode"] if plan.get("wardrobe") else "single")


def questions(plan, sid):
    if "form" not in plan:
        return {}
    questions = {}
    if "illustration" in plan["form"]["sources"]:
        questions["form/likeness"] = "원작의 개성을 어디에서 지켰고 작화 차이는 어떻게 해석했습니까?"
    if plan["candidates"]["face"] and sid in ("head", "assembly"):
        questions["form/face"] = "양쪽 45°와 60°에서 눈매·입 양끝·아래 볼·턱 밑이 같은 인상으로 이어집니까?"
        questions["form/finish"] = "선발 이유와 부속의 닫힘·움직임이 마감 및 현재 단계에도 남아 있습니까?"
        if enhanced(plan):
            questions["form/face"] = "정면과 양쪽 45°·60°의 입 옆 곡면과 턱 경사, 중립 입술과 힘줄 때의 차이를 어떻게 보았습니까?"
    if plan["kind"] == "character" and sid in ("body", "assembly"):
        questions["form/volume"] = "흉곽과 골반, 손바닥·엄지, 발등·앞발과 접지 중 확인한 형태와 한계는 무엇입니까?"
        if enhanced(plan):
            questions["form/volume"] = "골격과 살집, 손 체형과 잡기, 앞발과 지지를 구분해 확인한 범위와 미확인은 무엇입니까?"
    if sid == "assembly":
        if plan["candidates"]["face"]:
            questions["form/holdout"] = "선발에 쓰지 않은 방향과 가능한 복합 동작에서 처음 보이는 차이는 무엇입니까?"
        if plan["wardrobe"]:
            questions["form/body"] = "착장과 가림 해제, 실제 소체·지지 높이와 얼굴 보호 범위를 구분했습니까?"
        if plan["form"]["bands"]:
            questions["form/bands"] = "지정 단면의 인접 폭·두께와 형태의 전환을 확인했습니까?"
    return questions
