"""후보 차수는 추가만 한다. 최초 관찰과 매 선발의 해시를 활성 대장에 묶는다."""

from pathlib import Path
import re

from ..base import (
    ROOT,
    need,
    nonempty,
    names,
    safe,
    read,
    write,
    digest,
    hashes,
    verify_hashes,
    sha,
    token,
    clock,
)
from ..plan import ordered
from .cli import CLAY, FLAT, PROFILES


def tools():
    from ..form.provenance import shared_tools
    here = Path(__file__).parent
    files = list(here.glob("*.py")) + list((here.parent / "form").glob("*.py")) + [
        ROOT / k
        for k in (
            "pipeline.py",
            "scripts/base.py",
            "scripts/outputs.py",
            "scripts/presentation.py",
            "scripts/environment.py",
            "scripts/deform/metrics.py",
            "scripts/blender/worker.py",
            "scripts/blender/assembly.py",
            "scripts/appearance/shape.py",
            "scripts/appearance/views.py",
            "scripts/appearance/sections.py",
            "scripts/plan.py",
        )
    ]
    files.extend(ROOT / name for name in (
        "scripts/gaze/blender.py", "scripts/gaze/contract.py", "tools/geometry/eyes.py",
    ))
    return digest(hashes(ROOT, files + shared_tools()))


def compatible(saved, current, form_version=None):
    """기존 후보 계약에서만 사용한다. 저장된 버전과 현재 도구를 모두 대조한다."""
    if saved == current:
        return True
    if form_version == "handoff":
        return False
    edition = read(ROOT, "scripts/compatibility/candidates_1_5.json")
    if current == edition.get("handoff"):
        current = edition["portrait"]
        if saved == current:
            return True
    if current == edition.get("portrait"):
        current = edition["after"]
        if saved == current:
            return True
    if form_version == "gaze":
        return False
    if form_version == 2:
        return saved == edition["form_1_7"] and current == edition["after"]
    if form_version == 1:
        return saved == edition["form_1_6"] and current == edition["after"]
    return saved in (edition["before"], edition["form_1_6"], *edition.get("previous", [])) and current == edition["after"]


def epoch(plan):
    if "handoff" in plan:
        return "handoff"
    return "gaze" if "gaze" in plan else plan.get("form", {}).get("version")


def matching_binding(saved, expected, form_version=None):
    if not isinstance(saved, dict) or not compatible(saved.get("tools"), expected["tools"], form_version):
        return False
    return saved == dict(expected, tools=saved["tools"])


def owner(plan, part):
    for s in plan["stages"]:
        if any(q["id"] == part for q in s["parts"]):
            return s["id"]
    raise ValueError("계획에 없는 실제 부품 " + part)


def home(folder, target):
    token(target, "대상")
    root = safe(folder, "candidates")
    if root.exists():
        need(
            not any(q.name != target and q.name.casefold() == target.casefold() for q in root.iterdir()),
            "부위 ID의 대소문자가 다릅니다.",
        )
    return safe(folder, "candidates/" + target)


def registry(folder, plan, target):
    path = home(folder, target)
    reg = read(path, "registry.json")
    need(
        type(reg["version"]) is int and reg["version"] == plan["candidates"]["version"]
        and reg["target"] == target
        and reg["profile"] in PROFILES
        and owner(plan, token(reg["object"])) == reg["stage"]
        and reg["rounds"],
        "부위 대장 오류 " + target,
    )
    if target == "head" and plan["candidates"]["face"]:
        need(reg["profile"] == "face" and reg["stage"] == "head", "두상 기본 안은 얼굴로 비교해야 합니다.")
    return reg


def record(folder, reg, row=None):
    row = row or reg["rounds"][-1]
    name = row["round"]
    need(re.fullmatch("r[0-9]{4}", name), "후보 차수 오류")
    d = safe(home(folder, reg["target"]), name)
    need(sha(safe(d, "seal.json", file=True)) == row["seal"], "후보 근거 목록 변경")
    seal = read(d, "seal.json")
    need(
        {
            "request.json",
            "samples.json",
            "surfaces.npz",
            "alignment.json",
            "inspection.html",
            "proxy_0.png",
            "proxy_90.png",
        }
        <= set(seal),
        "후보 근거 필수 파일 누락",
    )
    verify_hashes(d, seal)
    req = read(d, "request.json")
    count = len(req["recipes"])
    keys = {f"cand_{i:02d}" for i in range(1, count + 1)}
    labels = {f"V{i:02d}" for i in range(1, count + 1)}
    samples = read(d, "samples.json")
    cards = samples["cards"]
    current = reg["version"] == 2
    if current:
        from ..form import comparison
        need(req.get("edition") == 2 and "pairs.json" in seal and set(req["intents"]) == keys,
             "후보의 부위별 근거 누락")
        manifest = read(folder, "reference_manifest.json")
        version = manifest["form"]["version"]
        need(req.get("form_version", 1) == version, "후보의 최초 조형 계약이 다릅니다.")
        need(compatible(req["tools"], tools(), epoch(manifest)) or row is not reg["rounds"][-1],
             "후보 도구가 바뀌었습니다. 새 비교를 시작하세요.")
        if version == 2 and req["profile"] == "face":
            guide = read(folder, "appearance.json")["cheek"]
            expected = guide if guide and guide["part"] == req["object"] and not (
                {"up", "front"} & req["settings"].keys()) else None
            need("guide" in req and req["guide"] == expected, "후보의 얼굴 단면 기준이 다릅니다.")
    else:
        need("edition" not in req, "구형 후보의 버전 불일치")
    need(
        count >= 4
        and set(req["recipes"]) == set(cards) == set(req["labels"].values()) == keys
        and set(req["labels"]) == labels
        and req["recipes"]["cand_01"] == [],
        "후보군, 공통 초안 또는 표시 ID 누락",
    )
    for label, candidate in req["labels"].items():
        expected = {f"{label}/clay_{yaw}.png" for yaw in CLAY}
        expected.update(f"{label}/flat_{yaw}.png" for yaw in FLAT)
        expected.update(f"{label}/ref_{v}.png" for v in req["views"])
        expected.update(f"{label}/pose_{p}.png" for p in cards[candidate]["crossings"] if p != "rest")
        need(expected <= set(seal), "후보 관찰 구도 누락 " + label)
    need(
        req["round"] == name
        and all(req[k] == reg[k] for k in ("target", "object", "stage", "profile"))
        and req["lock"] == sha(folder / "review_lock.json"),
        "후보의 조형 부위나 잠금 변경",
    )
    if row["observed"]:
        verify_hashes(d, row["observed"])
        need(set(row["observed"]) == {"observation.json", "comparison.html"}, "최초 관찰 누락")
        validate_observation(read(d, "observation.json"), req, row)
    if current:
        comparison.check_pairs(d, req, samples)
    decision = None
    for i, key in enumerate(row["decisions"], 1):
        path = f"decision-{i:04d}.json"
        need(row["observed"] and sha(safe(d, path, file=True)) == key, "후보 판정 변경")
        decision = read(d, path)
        need(
            decision["observed"] == row["observed"]
            and decision["seal"] == row["seal"]
            and decision["action"] in ("hold", "select", "swap"),
            "후보 판정과 근거 불일치",
        )
        nonempty(decision["reason"], "선발 또는 보류 사유")
        choice = decision["id"]
        if decision["action"] == "hold":
            need(choice is None, "보류 상태에 선택 ID가 있습니다.")
        else:
            if current:
                comparison.qualify(d, req, row, decision["qualification"], choice)
            need(
                choice in req["recipes"] and cards[choice]["valid"],
                "부적합하거나 누락된 후보 선택",
            )
    return d, req, decision


def validate_observation(data, req, row):
    need(data["seal"] == row["seal"] and set(data["notes"]) == set(req["labels"]), "관찰표 차수·후보 불일치")
    nonempty(data["reviewer"], "검토자")
    if req.get("edition") == 2:
        eligible = data.get("eligible")
        need(isinstance(eligible, dict) and set(eligible) == set(req["labels"])
             and all(type(x) is bool for x in eligible.values()), "각 안의 정형감과 마감 가능성을 eligible에 true/false로 적으세요.")
    for title, text in [("초안의 비례·보호점 확인", data["baseline"]), *data["notes"].items()]:
        need(len(nonempty(text, title).strip()) >= 8, title + "의 곡면·인상·가동 차이를 구체적으로 적으세요.")


def save(folder, reg, previous):
    path = home(folder, reg["target"]) / "registry.json"
    need((sha(path) if path.exists() else None) == previous, "다른 작업이 부위 대장을 변경했습니다.")
    write(path, reg, replace=previous is not None)


def decide(folder, reg, row, d, req, prior, args):
    need(row["observed"], "먼저 최초 관찰을 작성하고 observe로 고정하세요.")
    choice = getattr(args, "id", None)
    if args.command != "hold":
        selected = prior and prior["id"]
        need(
            bool(selected) == (args.command == "swap"),
            "최초 선발은 select, 이미 선발한 안의 교체는 swap입니다.",
        )
        need(choice in req["recipes"] and choice != selected, "새로 선발할 후보 번호를 확인하세요.")
        need(read(d, "samples.json")["cards"][choice]["valid"], "붕괴·교차 등 결함이 있는 후보입니다.")
    reason = nonempty(args.reason, "판정 사유").strip()
    need(len(reason) >= 8, "비교한 차이와 채택 또는 보류 사유를 구체적으로 적으세요.")
    event = dict(
        action=args.command,
        id=choice,
        reason=reason,
        seal=row["seal"],
        observed=row["observed"],
        created=clock(),
    )
    if req.get("edition") == 2 and args.command != "hold":
        from ..form.comparison import qualify
        evidence = read(d, "qualification.draft.json")
        qualify(d, req, row, evidence, choice)
        event["qualification"] = evidence
    dest = d / f"decision-{len(row['decisions']) + 1:04d}.json"
    write(dest, event)
    row["decisions"].append(sha(dest))


def targets(folder, plan):
    root = safe(folder, "candidates")
    ids = (
        []
        if not root.exists()
        else [
            p.name
            for p in sorted(root.iterdir())
            if p.is_dir() and safe(root, p.name + "/registry.json").exists()
        ]
    )
    names(ids, "조형 대상")
    return {k: registry(folder, plan, k) for k in ids}


def selection(folder, plan, stop, *, verify_history=False):
    ids = ordered(plan)
    active = ids[: ids.index(stop) + 1]
    regs = targets(folder, plan)
    if plan["candidates"]["face"] and "head" in active:
        need(
            "head" in regs,
            "두상 후보가 없습니다. 공통 초안 작성 뒤 candidate generate 작업ID --part head 를 실행하세요.",
        )
    result = {}
    for name, reg in regs.items():
        if reg["stage"] not in active:
            continue
        if verify_history:
            for row in reg["rounds"][:-1]:
                record(folder, reg, row)
        d, req, decision = record(folder, reg)
        need(
            decision and decision["id"],
            name + " 선발 전 또는 전부 보류 상태입니다. candidate compare 또는 expand를 진행하세요.",
        )
        need(
            compatible(req["tools"], tools(), epoch(plan)),
            name + " 후보 도구가 변경되었습니다. generate --restart로 다시 비교하세요.",
        )
        cid = decision["id"]
        result[name] = dict(
            request=req,
            choice=cid,
            proof=sha(d.parent / "registry.json"),
            sample=read(d, "samples.json")["cards"][cid],
        )
    for name, item in result.items():
        start = ids.index(item["request"]["stage"])
        upstream = {k: v for k, v in result.items() if v["request"]["stage"] in ids[:start]}
        need(
            matching_binding(item["request"]["prior"], binding(upstream), epoch(plan)),
            name + "의 앞 단계 선택이 변경됐습니다. 앞 단계 검토 후 generate --restart로 다시 비교하세요.",
        )
    return result


def binding(selections):
    return dict(version=1, tools=tools(), selections={k: s["proof"] for k, s in selections.items()})
