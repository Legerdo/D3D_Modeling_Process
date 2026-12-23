"""공용화 점검. 자동 이동·삭제·스테이징은 하지 않는다."""

from collections import Counter
import ast
import os
from pathlib import Path
import re
import shutil
import subprocess

from scripts.base import ROOT, link, need, nonempty, read, safe, sha, token

CATALOG = "tools/catalog.json"
HISTORY = "references/intake.json"
SOURCE = {
    ".py",
    ".pyx",
    ".sh",
    ".ps1",
    ".psm1",
    ".cmd",
    ".bat",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".c",
    ".cpp",
    ".cc",
    ".cxx",
    ".hpp",
    ".h",
    ".go",
    ".rs",
    ".glsl",
    ".ipynb",
    ".lua",
    ".cs",
}
PRIVATE = {"models", "projects", "runtime", ".work", "output", "tmp"}
CACHE = {"node_modules", ".git", "site-packages", "__pycache__", ".venv", "npm-cache"}
AREAS = ("scripts", "tools", "references", "templates", "tests", "bases", "standards")


def catalog():
    obj = read(ROOT, CATALOG)
    need(obj["version"] == 1, "도구 대장 형식 오류")
    items = obj["entries"]
    need(isinstance(items, list) and items, "공용 도구 목록이 비었습니다.")
    by_id = {}
    for row in items:
        key = token(row["id"], "공용 도구 ID")
        need(key not in by_id, "도구 ID 중복 " + key)
        for field in ("purpose", "input", "output", "origin", "use", "check"):
            nonempty(row[field], key + " " + field)
        paths = row["paths"]
        need(isinstance(paths, list) and paths and len(paths) == len(set(paths)), key + " 등록 경로 오류")
        for path in paths:
            need(
                isinstance(path, str)
                and path.split("/")[0] not in PRIVATE
                and not path.startswith("docs/audit/"),
                key + " 개인 자료를 공용 출처로 지정할 수 없습니다.",
            )
            item = safe(ROOT, path)
            need(item.is_file() or item.is_dir(), "등록한 도구나 출처가 없습니다. " + path)
        by_id[key] = row
    return by_id


def tracked(root=ROOT):
    if not (root / ".git").exists():
        return None
    need(shutil.which("git"), "Git 관리 여부를 확인할 실행기가 없습니다.")
    raw = subprocess.run(["git", "ls-files", "--cached", "-z"], cwd=root, capture_output=True, check=True)
    return {p.decode("utf8") for p in raw.stdout.split(b"\0") if p}


def registered(path, owners):
    return any(p.as_posix() in owners for p in [path, *path.parents])


def local_inputs(source):
    """임시 절대 경로와 등록하지 않은 캐시 리터럴 탐지. 동적 연결은 재현 시험으로 검증한다."""
    allowed = {"appearance-engine", "appearance", "deformation"}
    unknown = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ["syntax"]
    for value in ast.walk(tree):
        if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
            continue
        text = value.value.replace(chr(92), "/")
        # 경로가 포함된 메시지나 문서 문자열을 실제 파일 리터럴로 오인하지 않는다.
        if text.casefold() == "c:/program files":
            continue
        if re.match(r"(?i)^[a-z]:/|^/(?:Users|home|tmp)/", text):
            unknown.add("absolute")
        if text.startswith(("./.work/", ".work/")):
            sub = text.removeprefix("./").split("/")[1]
            if sub and sub not in allowed:
                unknown.add(sub)
        if re.match(r"^(?:tmp|output)/.+", text):
            unknown.add(text.split("/")[0])
    return sorted(unknown)


def _source_files():
    for name in AREAS:
        area = safe(ROOT, name)
        for base, dirs, files in os.walk(area, followlinks=False):
            dirs[:] = [k for k in dirs if k not in CACHE]
            for item in [*dirs, *files]:
                need(not link(Path(base) / item), "공용 도구 폴더에 연결 경로가 있습니다.")
            for filename in files:
                p = Path(base) / filename
                if p.suffix.lower() not in (".pyc", ".pyo"):
                    yield p.relative_to(ROOT)


def check(require_git=False):
    records = catalog()
    manifest = {name for r in records.values() for name in r["paths"]}
    git = tracked()
    need(git is not None or not require_git, "Git 작업 트리가 필요합니다.")
    actual = set(_source_files())
    for key in manifest:
        path = safe(ROOT, key)
        if path.is_file():
            actual.add(Path(key))
    unlisted = sorted(p.as_posix() for p in actual if not registered(p, manifest))
    missing = sorted(p.as_posix() for p in actual if git is not None and p.as_posix() not in git)
    prohibited = []
    dependencies = {}
    for path in actual:
        if path.parts[0] in ("scripts", "tools", "pipeline.py") and path.suffix == ".py":
            raw = local_inputs((ROOT / path).read_text("utf8"))
            if raw:
                dependencies[path.as_posix()] = raw
    if git is not None:
        for path in sorted(git):
            if path == "models/.gitkeep":
                continue
            if path.split("/")[0] in PRIVATE or path.startswith("docs/audit/") or set(path.split("/")) & CACHE:
                prohibited.append(path)
            if not safe(ROOT, path).is_file():
                missing.append(path)
            if path.split("/")[0] in ("scripts", "tools", "references") and Path(path).suffix.lower() in {
                ".whl",
                ".dll",
                ".so",
                ".exe",
                ".blend",
                ".glb",
                ".zip",
                ".pyc",
            }:
                prohibited.append(path)
    history = read(ROOT, HISTORY)
    fingerprints = set()
    for item in history["groups"]:
        need(set(item["replaced_by"]) <= records.keys() and item["replaced_by"], "이관 대상 ID 누락")
        nonempty(item["reason"], "이관 판단")
        for key in item["reviewed"]:
            need(re.fullmatch("[0-9a-f]{64}", key) and key not in fingerprints, "이관 지문 중복·오류")
            fingerprints.add(key)
    integrity = []
    for location, expected in read(ROOT, "references/retained.json")["files"].items():
        file = safe(ROOT, location, file=True)
        need(
            location in manifest or registered(Path(location), manifest), "등록되지 않은 보존 자료 " + location
        )
        if sha(file) != expected:
            integrity.append(location)
    return dict(
        passed=not (unlisted or missing or prohibited or integrity or dependencies),
        entries=len(records),
        checked=len(actual),
        git_index=git is not None,
        unregistered=unlisted,
        missing_or_untracked=missing,
        private_in_index=prohibited,
        changed_reference=integrity,
        temporary_inputs=dependencies,
        reviewed_legacy=len(fingerprints),
    )


def _local_files(root):
    if not root.is_dir():
        return []
    # 외부 라이브러리 복사본에서 수만 개 파일을 열지 않도록 파일명부터 선별한다.
    if shutil.which("rg"):
        result = subprocess.run(
            ["rg", "--files", "--hidden", "--no-ignore", "--null", "--", str(root)],
            capture_output=True,
            check=False,
        )
        need(result.returncode in (0, 1), "로컬 파일명 열람 실패")
        return [Path(p.decode("utf8")) for p in result.stdout.split(b"\0") if p]
    items = []
    for home, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [n for n in dirs if not link(Path(home) / n)]
        items.extend(Path(home) / f for f in files)
    return items


def scan(roots, history, models=False):
    """허용된 옛 실험은 내용이 같을 때만 분류한다. 신규 소스는 수동 판독 전 자동 면제하지 않는다."""
    reviewed = {digest_: g["id"] for g in history["groups"] for digest_ in g["reviewed"]}
    seen = Counter()
    unknown = []
    for root in roots:
        if not root.exists():
            continue
        files = _local_files(root)
        paths = {f.relative_to(root) for f in files}
        copies = {p.parent for p in paths if p.name == "pipeline.py" and p.parent / "scripts/base.py" in paths}
        for path in sorted(paths):
            name = path.as_posix()
            if path.suffix.lower() not in SOURCE | {".md", ".html"}:
                continue
            if root.name == "_checks" and path.suffix in {".html", ".md"}:
                seen["rendered_report"] += 1
                continue
            if CACHE.intersection(path.parts) or path.parts[0] in {
                "appearance-engine",
                "cloth-engine",
                "python",
            }:
                seen["dependency"] += 1
                continue
            if root.name in (".work", "runtime") and name.startswith(
                (
                    "fit-studio-v1/scipy/",
                    "toolchain/fit/",
                    "implementation-20261223/format/",
                    "quality-review-01/markdown/",
                )
            ):
                seen["dependency"] += 1
                continue
            if any(p in copies for p in path.parents) and path.name != "before-defect.py":
                seen["checkout"] += 1
                continue
            if (
                path.suffix == ".html"
                and path.name in ("inspection.html", "comparison.html", "report.html", "index.html")
                and (name.startswith("appearance/") or name.startswith("deformation/"))
            ):
                seen["rendered_report"] += 1
                continue
            full = safe(root, path, file=True)
            tag = reviewed.get(sha(full))
            if tag:
                seen[tag] += 1
            else:
                unknown.append((Path(root.name) / path).as_posix())
    report = dict(classified=dict(sorted(seen.items())), needs_review=unknown, passed=not unknown)
    if models:
        report["job_dependencies"] = job_dependencies()
        report["unexpected_output_code"] = output_code()
        if report["unexpected_output_code"] or any(
            "/source/" in k and not k.startswith("models/legacy_work/") for k in report["job_dependencies"]
        ):
            report["passed"] = False
    return report


def job_dependencies():
    """검토용 조사다. 모델별 예전 연구 스크립트에서 공용화할 의존 후보를 찾는다."""
    deps = {}
    for key in ("models", "projects"):
        root = safe(ROOT, key)
        for file in sorted(_local_files(root)):
            if file.suffix.lower() not in SOURCE or CACHE.intersection(file.parts):
                continue
            rel = file.relative_to(root)
            if rel.parts[0] in ("_checks", "_archive") or file.stat().st_size > 2_000_000:
                continue
            body = safe(root, rel, file=True).read_text("utf8", errors="replace")
            tags = sorted(set(re.findall(r"\.work[/\\]+([a-zA-Z0-9_-]+)", body)))
            if tags:
                deps[key + "/" + rel.as_posix()] = tags
    return deps


def output_code():
    root = safe(ROOT, "models")
    return sorted(
        p.relative_to(root).as_posix()
        for p in _local_files(root)
        if p.relative_to(root).parts[0] != "legacy_work"
        and p.suffix.lower() in SOURCE | {".whl", ".dll", ".exe", ".so", ".pyd", ".dylib"}
    )
