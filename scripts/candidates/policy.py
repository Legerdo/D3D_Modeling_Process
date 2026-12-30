"""새 등록에서만 원본별 사용 범위와 후보 판정 버전을 고정한다."""

import json

from ..base import need, nonempty, read, safe, sha, write

from ..form import contract

REV = contract.CANDIDATES


def initialize(args):
    from ..outputs import allocate
    from .. import handoff

    profile = handoff.requested(args)
    modes = contract.source_types(args.kind, len(args.images), getattr(args, "input_kind", None))
    folder, result = allocate(args)
    manifest = read(folder, "reference_manifest.json")
    plan = read(folder, "plan.json")
    registration = read(folder, "source_analysis/registration.json")
    need(
        registration["manifest"] == sha(folder / "reference_manifest.json")
        and not safe(folder, "review_lock.json").exists(),
        "신규 작업 등록 중 변경",
    )
    manifest["candidates"] = REV
    manifest["form"] = dict(version=contract.VERSION, sources=modes)
    plan["form"] = contract.defaults(modes)
    plan["candidates"] = dict(version=REV, face=args.kind == "character", reason="")
    if args.kind == "character" and manifest["rig"]:
        plan["handoff"] = manifest["handoff"] = profile
        result["handoff"] = profile
        if handoff.active(plan):
            result["next"] += " 가동 전신은 일반·이식형 모두 일곱 동작을 저장합니다. source/optics.json과 docs/ACTIVE_DELIVERY.md를 먼저 확인하세요."
        from ..gaze import contract as eyes
        manifest["gaze"] = eyes.REV
        plan["gaze"] = eyes.defaults()
        result["gaze"] = "plan.gaze에서 실제 안구와 눈꺼풀을 등록하거나 고정 사유를 기록하세요. docs/EYES.md"
    write(folder / "reference_manifest.json", manifest, replace=True)
    registration["manifest"] = sha(folder / "reference_manifest.json")
    write(folder / "source_analysis/registration.json", registration, replace=True)
    write(folder / "plan.json", plan, replace=True)
    result["candidates"] = plan["candidates"]
    result["input_kinds"] = modes
    result["next"] += " 전개도와 한 형상, 곡면 후보·소체 전환은 docs/SCULPT.md를 따르세요."
    result["process"] = "1.7"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def enabled(folder):
    manifest = read(folder, "reference_manifest.json")
    plan = read(folder, "plan.json")
    contract.registration(manifest, plan)
    from .. import handoff
    handoff.registration(manifest, plan)
    if "candidates" not in manifest and "candidates" not in plan:
        need(not safe(folder, "candidates").exists(), "기존 계약에 후보를 추가하려면 새 작업을 여세요.")
        return False
    rule = plan.get("candidates")
    need(
        type(manifest.get("candidates")) is int
        and manifest["candidates"] in (1, REV)
        and isinstance(rule, dict)
        and set(rule) == {"version", "face", "reason"}
        and type(rule["version"]) is int
        and rule["version"] == manifest["candidates"]
        and type(rule["face"]) is bool
        and isinstance(rule["reason"], str)
        and manifest.get("appearance") == 1
        and manifest["version"] == 3,
        "신규 후보 계약과 최초 등록이 일치하지 않습니다.",
    )
    need(
        read(folder, "source_analysis/registration.json")["manifest"]
        == sha(folder / "reference_manifest.json"),
        "최초 등록 뒤 후보 계약이 바뀌었습니다.",
    )
    if manifest["kind"] == "character" and not rule["face"]:
        nonempty(rule["reason"], "얼굴이 적용되지 않는 이유")
    need(
        not rule["face"] or manifest["kind"] == "character",
        "다른 유형은 입체 문제가 있는 부위에 --profile face를 지정하세요.",
    )
    return True
