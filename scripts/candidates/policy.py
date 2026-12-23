"""기존 등록기와 검증기는 바이트 단위로 보존한다. 새 CLI 등록에만 추가 계약을 붙인다."""

import json

from ..base import need, nonempty, read, safe, sha, write

REV = 1


def initialize(args):
    from ..outputs import allocate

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
    plan["candidates"] = dict(version=REV, face=args.kind == "character", reason="")
    write(folder / "reference_manifest.json", manifest, replace=True)
    registration["manifest"] = sha(folder / "reference_manifest.json")
    write(folder / "source_analysis/registration.json", registration, replace=True)
    write(folder / "plan.json", plan, replace=True)
    result["candidates"] = plan["candidates"]
    result["next"] += " 잠금 후 얼굴 기본 선발과 형태 교정은 docs/CANDIDATES.md를 따르세요."
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def enabled(folder):
    manifest = read(folder, "reference_manifest.json")
    plan = read(folder, "plan.json")
    if "candidates" not in manifest and "candidates" not in plan:
        need(not safe(folder, "candidates").exists(), "기존 계약에 후보를 추가하려면 새 작업을 여세요.")
        return False
    rule = plan.get("candidates")
    need(
        type(manifest.get("candidates")) is int
        and manifest["candidates"] == REV
        and isinstance(rule, dict)
        and set(rule) == {"version", "face", "reason"}
        and type(rule["version"]) is int
        and rule["version"] == REV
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
