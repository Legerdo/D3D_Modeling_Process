"""기존 작업과 새 작업이 같은 폴더에 있어도 이전 도구 집합만 정확히 대응한다."""

from pathlib import Path

from ..base import ROOT, hashes, read


def shared_tools():
    return [ROOT / "tools/geometry" / name for name in (
        "projection.py", "curves.py", "adjustments.py",
    )]


def sources():
    files = list(Path(__file__).parent.glob("*.py"))
    files.extend((ROOT / "scripts/candidates").glob("*.py"))
    files.extend(ROOT / p for p in (
        "pipeline.py", "scripts/base.py", "scripts/environment.py",
        "scripts/validation/gallery.py", "templates/comparison.html",
        "scripts/appearance/views.py", "scripts/appearance/sections.py",
    ))
    return hashes(ROOT, files + shared_tools())


def previous_tools(current):
    """새로 편입한 파일은 서명이 맞을 때만 이전 집합에서 제외한다."""
    pair = read(ROOT, "scripts/compatibility/source_1_6.json")
    result = dict(current)
    touched = pair.keys() & current.keys()
    if not touched:
        return None
    for key in touched:
        item = pair[key]
        if current[key] != item["current"]:
            return None
        if item["previous"] is None:
            del result[key]
        else:
            result[key] = item["previous"]
    return result


def same_source(plan, saved, current):
    if saved == current:
        return True
    # 제작 소스·추가 데이터·파일 집합에는 호환 예외를 두지 않는다.
    if (not isinstance(saved, dict) or set(saved) != set(current)
            or saved["job_files"] != current["job_files"] or not isinstance(saved["tools"], dict)):
        return False
    if "form" in plan:
        return plan["form"].get("version") == 1 and saved["tools"] == previous_tools(current["tools"])
    pair = read(ROOT, "scripts/compatibility/source_1_5.json")
    # 일부분만 신구 파일이 뒤섞인 경우에도 같은 버전으로 처리하지 않는다.
    keys = set(pair) & current["tools"].keys()
    if not keys:
        return False
    expected = dict(current["tools"])
    if any(expected[k] != pair[k]["current"] for k in keys):
        expected = previous_tools(expected)
        if not expected or any(expected.get(k) != pair[k]["current"] for k in keys):
            return False
        if saved["tools"] == expected:
            return True
    expected.update({k: pair[k]["previous"] for k in keys})
    return saved["tools"] == expected
