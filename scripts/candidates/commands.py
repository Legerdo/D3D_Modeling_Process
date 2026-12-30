"""감으로 고른 수치를 자동 승인하지 않는다. 작성자가 관찰 후 안을 지정한다."""

import json
import random

from .. import environment, workflow
from ..base import clock, hashes, names, need, next_folder, nonempty, read, safe, sha, token, vector, write
from ..bases.library import SELECTED
from ..plan import ordered, parts, shown
from . import board, gates, policy, registry
from .geometry import alternatives, frame, recipe


def validate_settings(data, *, current=False):
    need(
        isinstance(data, dict)
        and set(data)
        <= ({
            "bounds_m",
            "vertices",
            "fixed",
            "group",
            "context",
            "rings",
            "axes",
            "expressions",
            "up",
            "front",
            "views",
            "hidden_reason",
        } | ({"focus", "options", "attachments", "contact_line", "sections"} if current else set())),
        "알 수 없는 조형 설정",
    )
    if "bounds_m" in data:
        box = data["bounds_m"]
        need(isinstance(box, list) and len(box) == 2, "bounds_m에 최솟값과 최댓값 필요")
        for p in box:
            vector(p, 3, "영역 경계")
        need(all(x < y for x, y in zip(*box)), "영역 크기 오류")
    frame(data.get("up", [0, 0, 1]), data.get("front", [0, -1, 0]))
    if "group" in data:
        nonempty(data["group"], "정점 그룹")
    if "expressions" in data:
        value = data["expressions"]
        need(isinstance(value, dict) and value, "표정 기록은 검사 이름과 사용할 키 목록입니다.")
        names(list(value), "표정 검사")
        for keys in value.values():
            need(
                isinstance(keys, list)
                and keys
                and all(isinstance(k, str) and k for k in keys)
                and len(set(keys)) == len(keys),
                "표정 키 이름 오류",
            )
    rings = data.get("rings", 1)
    need(type(rings) is int and 0 <= rings <= 32, "접합 감쇠 고리는 0~32")
    names(data.get("context", []), "함께 볼 부품")
    if "views" in data:
        names(data["views"], "비교 구도")
        if not data["views"]:
            nonempty(data.get("hidden_reason"), "등록한 원화에서 이 부위가 보이지 않는 이유")
    if "hidden_reason" in data:
        need(data.get("views") == [], "가림 사유는 비교 가능한 구도가 없을 때만 씁니다.")
    return data


def request(folder, plan, args):
    target = token(args.part)
    default = target == "head" and plan["candidates"]["face"]
    profile = args.profile or ("face" if default else "surface")
    obj = args.object
    if not obj and default:
        face = read(folder, "appearance.json")["face_parts"]
        if safe(folder, SELECTED).is_file():
            obj = read(folder, SELECTED)["part"]
        elif len(face) == 1:
            obj = face[0]
        else:
            ids = [v["id"] for v in plan["stages"][0]["parts"]]
            need(len(ids) == 1, "실제 얼굴 바탕을 --object로 지정하세요.")
            obj = ids[0]
    obj = token(obj or target)
    sid = registry.owner(plan, obj)
    need(
        not default or (profile == "face" and sid == "head"), "기본 얼굴은 head 단계의 face 후보가 필요합니다."
    )
    if default:
        bases = set(read(folder, "appearance.json")["face_parts"])
        if safe(folder, SELECTED).is_file():
            bases.add(read(folder, SELECTED)["part"])
        need(not bases or obj in bases, "기본 얼굴 대상은 선정한 소체 또는 등록한 얼굴 부품이어야 합니다.")
    current = "form" in plan
    settings = validate_settings(read(folder, args.settings) if args.settings else {}, current=current)
    active = parts(plan, sid)
    need(set(settings.get("context", [])) <= set(active) - {obj}, "초안의 표시 부품 설정 오류")
    stage = next(s for s in plan["stages"] if s["id"] == sid)
    views = [v for v in plan["views"] if v["pose"] == "rest" and obj in shown(parts(plan), v)]
    preferred = [v["id"] for v in views if v["id"] in stage["views"]]
    if not default and sid == "head" and profile != "face":
        preferred = [v["id"] for v in views if v.get("level") == "doll"] or preferred
    available = [v["id"] for v in views]
    requested = settings.get("views", preferred or available)
    need(
        (requested or settings.get("hidden_reason")) and set(requested) <= set(available),
        "부위가 표시되는 등록 중립 구도 또는 가림 사유를 지정하세요.",
    )
    purpose = args.reason or ("두상 기본 선발, 사선과 중간각의 인상 확인" if default else "")
    req = dict(
        target=target,
        object=obj,
        stage=sid,
        profile=profile,
        settings=settings,
        views=requested,
        directive=nonempty(purpose, "형태를 교정할 이유"),
        recipes={f"cand_{i:02d}": row for i, row in enumerate(alternatives(profile, settings.get("axes")), 1)},
    )
    if current:
        from ..form import contract
        from ..form.shape import prepare, curve_request
        if contract.enhanced(plan):
            req["form_version"] = contract.VERSION
            if profile == "face":
                guide = read(folder, "appearance.json")["cheek"]
                oral = plan["form"]["refinement"]["oral"]
                if default and oral:
                    need(oral["skin"] == obj, "입 주변 대조의 피부와 얼굴 후보 부품을 일치시키세요.")
                req["guide"] = (guide if guide and guide["part"] == obj
                                and not {"up", "front"}.intersection(settings) else None)
        return curve_request(prepare(req))
    return req


def expand(folder, req, args):
    note = nonempty(args.directive, "추가 방향")
    if getattr(args, "options", None):
        from ..form.shape import append, parse_options
        need(req.get("edition") == 2 and args.count == 1 and args.amount is None and not args.field,
             "--options는 강도·개수·단일 변형 파일과 함께 쓰지 않습니다.")
        return dict(append(req, parse_options(read(folder, args.options))), directive=note)
    need(1 <= args.count <= 12, "한 번에 1~12개 후보를 추가할 수 있습니다.")
    need(args.amount is not None, "--axis에는 --amount가 필요합니다.")
    field = read(folder, args.field) if args.field else None
    recipes = dict(req["recipes"])
    recipe(args.axis, args.amount, field)
    for pieces in range(args.count, args.count + len(recipes) + 1):
        extra = [[recipe(args.axis, args.amount * i / pieces, field)] for i in range(1, pieces + 1)]
        new = [step for step in extra if step not in recipes.values()]
        if len(new) >= args.count:
            for step in new[-args.count :]:
                recipes[f"cand_{len(recipes) + 1:02d}"] = step
            break
    need(len(recipes) == len(req["recipes"]) + args.count, "기존 변형과 겹칩니다. 추가 강도를 바꾸세요.")
    if req.get("edition") == 2:
        from ..form.shape import append
        extra = [(f"{note} · {key}", row) for key, row in recipes.items() if key not in req["recipes"]]
        return dict(append(req, extra), directive=note)
    return dict(req, recipes=recipes, directive=note)


def generate(folder, plan, lock, args, reg, previous):
    from ..stage_inputs import selection_key
    old = None
    reuse = getattr(args, "reuse", False)
    need(not reuse or (args.command == "generate" and not args.restart and "handoff" in plan),
         "--reuse는 신규 인계의 generate에서 --restart와 별도로 사용하세요.")
    if args.command == "expand":
        need(reg, "먼저 generate로 공통 초안을 등록하세요.")
        old, req, _ = registry.record(folder, reg)
        req = expand(folder, req, args)
    else:
        need(reuse or bool(reg) == args.restart, "보관된 부위는 --restart, 신규 부위는 generate로 시작하세요.")
        req = request(folder, plan, args)
    from ..form.shape import curve_request
    curve_request(req)
    fields = {k: req[k] for k in ("object", "target", "stage", "profile")}
    if reg is None:
        reg = dict(version=plan["candidates"]["version"], **fields, rounds=[])
    need(
        all(reg[k] == v for k, v in fields.items()),
        "기존 대장의 부품·유형과 다릅니다. 새 대상 ID를 지정하세요.",
    )
    gates.prior(folder, plan, lock, req["stage"])
    seq = ordered(plan)
    n = seq.index(req["stage"])
    above = registry.selection(folder, plan, seq[n - 1]) if n else {}
    sources = workflow.source_key(folder, plan, req["stage"])
    if "handoff" in plan:
        signature = selection_key(sources)
        if old:
            need(req.get("stage_source") == signature, "공통 초안의 입력이 달라졌습니다. generate --restart로 대조하세요.")
        req["stage_source"] = signature
    if reuse and reg["rounds"]:
        d, saved, decision = registry.record(folder,reg)
        need(decision and decision.get("id"), "미선발 또는 보류 상태입니다. 먼저 후보를 확인하세요.")
        expected = dict(req, prior=registry.binding(above), lock=sha(folder/"review_lock.json"),
                        tools=registry.tools(), labels=saved["labels"], round=saved["round"])
        need(saved == expected, "후보 조건·작업 코드·도구가 달라졌습니다. generate --restart가 필요합니다.")
        return d, reg["rounds"][-1], decision
    directory = registry.home(folder, args.part)
    d = next_folder(directory, "r")
    order = list(req["recipes"])
    random.SystemRandom().shuffle(order)
    req.update(
        round=d.name,
        prior=registry.binding(above),
        lock=sha(folder / "review_lock.json"),
        tools=registry.tools(),
        labels={f"V{i:02d}": k for i, k in enumerate(order, 1)},
    )
    write(d / "request.json", req)
    environment.call_blender("candidates", folder, d)
    need(
        workflow.source_key(folder, plan, req["stage"]) == sources and req["tools"] == registry.tools(),
        "비교 촬영 중 제작 소스·도구 변경",
    )
    workflow.locked(folder)
    samples = read(d, "samples.json")
    if old:
        for cid, card in read(old, "samples.json")["cards"].items():
            need(
                samples["cards"][cid] == card,
                "공통 초안 또는 기존 후보가 변경됐습니다. generate --restart로 다시 비교하세요.",
            )
    board.compare_masks(folder, d, plan, req, samples)
    if "form" in plan:
        from ..form import comparison
        comparison.measure(d, req, samples)
    board.board(folder, d, req)
    files = [
        d / f for f in ("request.json", "samples.json", "surfaces.npz", "alignment.json", "inspection.html")
    ]
    files += list(d.rglob("*.png"))
    if "form" in plan:
        files.append(d / "pairs.json")
    write(d / "seal.json", hashes(d, files))
    row = dict(round=d.name, seal=sha(d / "seal.json"), observed={}, decisions=[])
    draft = dict(seal=row["seal"], reviewer="", baseline="", notes=dict.fromkeys(req["labels"], ""))
    if "form" in plan:
        draft["eligible"] = dict.fromkeys(req["labels"], None)
    write(d / "observation.draft.json", draft)
    reg["rounds"].append(row)
    registry.save(folder, reg, previous)
    return d, row, None


def state(folder, d, row, decision):
    return dict(
        folder=d.relative_to(folder).as_posix(),
        screen="comparison.html" if row["observed"] else "inspection.html",
        next="observation.draft.json → observe"
        if not row["observed"]
        else (
            ("qualification.draft.json에 네 안과 여섯 쌍 비교를 기록한 뒤 select 또는 expand"
             if (d / "qualification.draft.json").is_file() else "select 또는 expand")
            if not decision
            else "expand 또는 select"
            if not decision["id"]
            else "세부 조형과 종속 부품을 검토하고 build"
        ),
        decision=decision["action"] if decision else None,
        selected=decision["id"] if decision else None,
    )


def run(folder, args):
    need(policy.enabled(folder), "기존 작업에 후보를 덧붙이지 않습니다. 새 번호에서 시작하세요.")
    plan, lock = workflow.locked(folder)
    if args.command == "status":
        rows = {}
        for target, reg in registry.targets(folder, plan).items():
            d, _, decision = registry.record(folder, reg)
            rows[target] = dict(
                stage=reg["stage"], object=reg["object"], **state(folder, d, reg["rounds"][-1], decision)
            )
        print(json.dumps(dict(face=plan["candidates"]["face"], targets=rows), ensure_ascii=False, indent=2))
        return 0
    if args.command != "compare":
        need(not safe(folder, "delivery.json").exists(), "인계본 수정은 새 작업 번호에서 하세요.")
    path = registry.home(folder, args.part)
    index = safe(path, "registry.json")
    previous = sha(index) if index.exists() else None
    reg = registry.registry(folder, plan, args.part) if previous else None
    if args.command in ("generate", "expand"):
        d, row, decision = generate(folder, plan, lock, args, reg, previous)
    else:
        need(reg, "등록한 후보가 없습니다. candidate generate를 실행하세요.")
        d, req, decision = registry.record(folder, reg)
        row = reg["rounds"][-1]
        if args.command == "observe":
            need(not row["observed"], "최초 관찰을 이미 고정했습니다.")
            data = read(d, "observation.draft.json")
            registry.validate_observation(data, req, row)
            write(d / "observation.json", dict(data, reviewed=clock()))
            board.board(folder, d, req, revealed=True)
            row["observed"] = hashes(d, [d / "observation.json", d / "comparison.html"])
            if "form" in plan:
                from ..form.comparison import draft
                write(d / "qualification.draft.json", draft(req, row, data))
            registry.save(folder, reg, previous)
        elif args.command in ("select", "hold", "swap"):
            registry.decide(folder, reg, row, d, req, decision, args)
            registry.save(folder, reg, previous)
            _, _, decision = registry.record(folder, reg)
    print(json.dumps(state(folder, d, row, decision), ensure_ascii=False, indent=2))
    return 1 if args.command == "hold" else 0
