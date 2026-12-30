"""등록, 제작, 표정 검사, 열람 화면이 공유하는 눈의 기준과 구동 범위."""

from ..base import finite, names, need, nonempty, token, vector

SIDES = ("L", "R")
REV = 1


def defaults():
    """신규 작업의 시작값. 좌표와 가동각은 잠그기 전에 실제 작업에 맞춘다."""
    return dict(
        version=REV, mode="rigid", head="head", limits_deg=dict(left=14, right=14, up=8, down=8),
        eyes={k: dict(part="Globe_" + k, bone="Sight_" + k, iris_xz_m=None, shape="sphere") for k in SIDES},
        skin=["BodyBase"],
        lids={"BodyBase": {k: dict(blink=["Blink_" + k], up="Lift_" + k, down="Lower_" + k) for k in SIDES}},
    )


def active(plan):
    return plan.get("gaze", {}).get("mode") == "rigid"


def registration(manifest, plan):
    if "gaze" not in manifest:
        need("gaze" not in plan, "기존 등록에 시선을 덧붙일 수 없습니다. 새 작업에 등록하세요.")
        return
    g = plan.get("gaze")
    need(type(manifest["gaze"]) is int and manifest["gaze"] == REV and manifest["rig"]
         and manifest["kind"] == "character" and isinstance(g, dict)
         and type(g.get("version")) is int and g["version"] == REV, "가동 안구 최초 등록이 다릅니다.")


def validate(g, parts=None, joints=None):
    need(isinstance(g, dict) and type(g.get("version")) is int and g["version"] == REV,
         "가동 안구 형식 오류")
    if g.get("mode") == "fixed":
        need(set(g) == {"version", "mode", "reason"}, "고정 눈은 version, mode, reason만 등록하세요.")
        nonempty(g["reason"], "가동 안구를 적용하지 않는 이유")
        return
    need(g.get("mode") == "rigid" and set(g) == set(defaults()), "가동 안구 계획의 필드를 확인하세요.")
    head = nonempty(g["head"], "머리 본")
    limits = g["limits_deg"]
    need(isinstance(limits, dict) and set(limits) == {"left", "right", "down", "up"}
         and all(finite(v) and 0 < v < 90 for v in limits.values()), "시선 방향별 양의 각도(90° 미만)를 지정하세요.")
    eyes = g["eyes"]
    need(isinstance(eyes, dict) and set(eyes) == set(SIDES), "L, R 양쪽 안구가 필요합니다.")
    skin = set(names(g["skin"], "눈 주위 피부", 1))
    for side, eye in eyes.items():
        need(isinstance(eye, dict) and set(eye) == {"part", "bone", "shape", "iris_xz_m"}
             and eye["shape"] in ("sphere", "profile"), side + " 안구 형태 오류")
        token(eye["part"], "안구")
        nonempty(eye["bone"], "시선 본")
        vector(eye["iris_xz_m"], 2, side + " 정면의 홍채 중심 [X, Z] 미터")
        if joints is not None:
            test = joints["joints"].get(eye["bone"], {})
            need(test.get("mode") == "rigid" and eye["part"] in test.get("witness", []),
                 side + " 안구를 해당 시선 본의 rigid 검사 witness에 넣으세요.")
            for axis, lo, hi in (([0, 0, 1], "left", "right"), ([1, 0, 0], "up", "down")):
                need(any(a.get("vector") == axis and a["limit"][0] <= -limits[lo]
                         and a["limit"][1] >= limits[hi] for a in test.get("axes", [])),
                     side + " 시선 범위가 관절 시험 축 또는 한계와 다릅니다.")
    l, r = (eyes[k] for k in SIDES)
    need(l["iris_xz_m"][0] > r["iris_xz_m"][0], "정면에서 캐릭터 L은 화면의 오른쪽입니다.")
    globes = {l["part"], r["part"]}
    need(len(globes) == 2 and len({head, l["bone"], r["bone"]}) == 3 and not skin & globes,
         "양안·머리 본 또는 실제 피부가 중복됩니다.")
    lids = g["lids"]
    need(isinstance(lids, dict) and lids and not set(lids) & globes, "눈꺼풀 구동 부품을 확인하세요.")
    follow = set()
    for part, routes in lids.items():
        token(part)
        need(isinstance(routes, dict) and routes and set(routes) <= set(SIDES), "눈꺼풀 좌우 지정 오류")
        used = set()
        for side, row in routes.items():
            need(isinstance(row, dict) and set(row) in ({"blink"}, {"blink", "up", "down"}),
                 "눈꺼풀은 감기 또는 감기와 상하 추종을 지정하세요.")
            keys = row["blink"]
            need(isinstance(keys, list) and keys, "눈 감기 키를 움직이는 순서대로 지정하세요.")
            if "up" in row:
                keys = [*keys, row["up"], row["down"]]
                if part in skin:
                    follow.add(side)
            for h in keys:
                nonempty(h, "눈꺼풀 표정 키")
                need(h not in used, part + "의 표정 키를 두 용도에 중복 지정했습니다.")
                used.add(h)
    need(follow == set(SIDES), "양쪽 실제 피부의 위·아래 눈꺼풀 추종을 등록하세요.")
    if parts is not None:
        need(required(g) <= set(parts), "안구·피부·눈꺼풀은 두상 단계의 실제 부품을 지정하세요.")


def required(g):
    return set(g["skin"]) | set(g["lids"]) | {v["part"] for v in g["eyes"].values()}


def bind(plan, states, joints):
    g = plan["gaze"]
    validate(g, joints=joints)
    if not active(plan):
        return
    need(all(required(g) <= set(parts) for parts in states.values()),
         "시선 검사 부품은 소체와 착장에 모두 표시하세요.")
    declared = plan["form"]["expressions"]
    for part, routes in g["lids"].items():
        keys = {h for row in routes.values() for h in row["blink"]}
        keys.update(v for row in routes.values() for k, v in row.items() if k != "blink")
        last = {row["blink"][-1] for row in routes.values()}
        need(set(declared.get("blink", {}).get(part, [])) == last,
             part + "의 form.expressions.blink에는 좌우 완전 감기 키만 등록하세요.")
        for role, mapping in declared.items():
            if role != "blink":
                need(not (keys & set(mapping.get(part, ()))), part + "의 시선과 표정 키가 중복됩니다.")
        need(not keys & set(plan["form"]["body"]["weights"].get(part, {})), "시선과 소체 키 중복")


def drive(g, horizontal=0., vertical=0., blink=0.):
    """화면 오른쪽·위가 양수다. 감기는 인접 단계 두 개만 섞어 누적 변형을 피한다."""
    need(all(finite(v) for v in (horizontal, vertical, blink)) and 0 <= blink <= 1, "시선 또는 감기 입력 오류")
    bounds = g["limits_deg"]
    x = min(bounds["right"], max(-bounds["left"], horizontal))
    y = min(bounds["up"], max(-bounds["down"], vertical))
    follow = abs(y) / bounds["up" if y > 0 else "down"]
    result = {}
    for part, routes in g["lids"].items():
        values = result[part] = {}
        for row in routes.values():
            n = len(row["blink"])
            for i, key in enumerate(row["blink"], 1):
                values[key] = max(0., 1. - abs(n * blink - i))
            if "up" in row:
                amount = follow * max(0., 1. - n * blink)
                values[row["up"]] = amount if y > 0 else 0.
                values[row["down"]] = amount if y < 0 else 0.
    return x, y, result


def sweep(g):
    """중립·축·대각의 끝에서 감기 키의 중간도 포함한다. 마지막은 중립 복귀다."""
    b = g["limits_deg"]
    for x in (-b["left"], -b["left"] / 2, 0, b["right"] / 2, b["right"]):
        for y in (-b["down"], -b["down"] / 2, 0, b["up"] / 2, b["up"]):
            yield x, y, 0.
    steps = {i / 8 for i in range(1, 9)}
    for routes in g["lids"].values():
        for row in routes.values():
            count = len(row["blink"]) * 2
            steps.update(i/count for i in range(1, count+1))
    for x in (-b["left"], 0, b["right"]):
        for y in (-b["down"], 0, b["up"]):
            for w in sorted(steps):
                yield x, y, w
    yield 0., 0., 0.
