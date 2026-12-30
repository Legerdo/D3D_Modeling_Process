"""선택한 최종 화면만 독립적인 미리보기로 복사한다. 작업 트리 전체를 가져오지 않는다."""

from pathlib import Path
from urllib.parse import unquote
import json
import re
import shutil
import zipfile

from .base import link, need, read, safe, sha, write


def visible_files(root):
    need(root.is_dir() and not link(root), "Preview 폴더가 없거나 연결 경로입니다.")
    index = {}
    for path in root.rglob("*"):
        need(not link(path), "열람 자료에 연결 파일이 있습니다.")
        name = path.relative_to(root).as_posix()
        if path.is_dir():
            index[name + "/"] = "directory"
        else:
            need(path.is_file(), "일반 파일만 출력할 수 있습니다.")
            index[name] = sha(path)
    return index


def _copy(source, dest, expected=None):
    need(source.is_file() and not link(source), "열람 자료 원본을 확인하세요.")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with source.open("rb") as a, dest.open("xb") as b:
        shutil.copyfileobj(a, b, 1024 * 1024)
    need(sha(dest) == (expected or sha(source)), "열람 자료 해시 불일치 " + dest.name)


def _gallery(folder, dest, meta):
    """승인된 HTML의 그림 목록만 재배치한다. 검사별 중간 캡처는 원래 차수에서 열람한다."""
    source = safe(folder, "comparison.html", file=True)
    need(sha(source) == meta["files"][source.name], "인계한 비교 화면 불일치")
    text = source.read_text("utf8")
    start, delimiter, rest = text.partition("const data=")
    need(delimiter and ";\n" in rest, "지원하지 않는 비교 화면 형식입니다.")
    content, tail = rest.split(";\n", 1)
    record = json.loads(content)
    # 원화 전경은 잠금, 모델 사진은 최종 조립 차수에 기록된 파일만 사용한다.
    locked = read(folder, "review_lock.json")
    stage = safe(folder, meta["exchange"]).parent
    captured = read(stage, "capture.json")["files"]
    prefix = stage.relative_to(folder).as_posix() + "/"
    copied = {}

    def image(url):
        path = unquote(url)
        if not path:
            return ""
        if path in copied:
            return copied[path]
        need(path.endswith(".png"), "비교 이미지 확장자 오류")
        if path.startswith(prefix):
            signature = captured[path[len(prefix) :]]
        else:
            need(
                path.startswith(locked["reference"] + "/") and path.endswith("_subject.png"),
                "허용하지 않은 비교 자료 위치",
            )
            signature = locked["inputs"][path]
        rel = "images/" + f"{len(copied) + 1:04d}.png"
        _copy(safe(folder, path, file=True), dest / rel, signature)
        copied[path] = rel
        return rel

    for view in record["views"].values():
        for key in ("art", "model", "actual", "overlay", "inner", "delta", "restore"):
            view[key] = image(view.get(key, ""))
    for area in record["details"]:
        area["image"] = image(area["image"])
    record["orbit"] = [image(u) for u in record["orbit"]]
    record["thumbs"] = [
        [label, image(url)] for label, url in record["thumbs"] if not label.startswith(("checks/", "exchange/"))
    ]
    payload = json.dumps(record, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    write(dest / "comparison.html", start + delimiter + payload + ";\n" + tail)


def _allowed(name):
    parts = Path(name).parts
    if not parts or any(p in {"", ".", ".."} or p.startswith(".") for p in parts):
        return False
    suffix = Path(name).suffix.lower()
    if len(parts) == 1:
        return suffix in {
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
            ".html",
            ".mp4",
            ".webm",
            ".glb",
            ".blend",
            ".md",
            ".txt",
            ".sha256",
        }
    return (parts[0] == "images" and suffix in {".png", ".jpg", ".jpeg", ".webp"}) or (
        parts[0] == "report" and suffix in {".json", ".txt", ".md", ".html"}
    )


def _extras(folder, dest):
    # 제작자가 명시적으로 묶은 완성 자료만 지원한다. ZIP을 만들거나 압축을 해제하지 않는다.
    source = safe(folder, "Review")
    index = safe(source, "checksums.sha256")
    if index.is_file():
        entries = set()
        for row in index.read_text("utf-8-sig").splitlines():
            digest, separator, name = row.partition("  ")
            need(
                re.fullmatch("[a-fA-F0-9]{64}", digest)
                and separator
                and _allowed(name)
                and name.casefold() not in entries,
                "검토 홈 제출 목록 오류 " + name,
            )
            entries.add(name.casefold())
            _copy(safe(source, name, file=True), safe(dest, "Review/" + name), digest.lower())
        _copy(index, dest / "Review" / index.name)
    for item in folder.glob("*Portable.zip"):
        path = safe(folder, item.name, file=True)
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                if member.is_dir():
                    continue
                key = member.filename.replace(chr(92), "/")
                need(
                    not key.startswith("/")
                    and ":" not in key
                    and ".." not in key.split("/")
                    and (_allowed(key) or _allowed(key.partition("/")[2])),
                    "이동용 묶음에 작업 파일 또는 잘못된 경로가 있습니다.",
                )
        _copy(path, dest / path.name)


def prepare(folder, dest, meta):
    dest.mkdir()
    for key in ("preview.png", "comparison.png", "previews/orbit.mp4"):
        if key in meta["files"]:
            _copy(safe(folder, key, file=True), dest / Path(key).name, meta["files"][key])
    _gallery(folder, dest, meta)
    _extras(folder, dest)
    if "exchange" in meta:
        key = (Path(meta["exchange"]).parent/"appearance/gaze.html").as_posix()
        if key in meta["files"]:
            _copy(safe(folder, key, file=True), dest/"Gaze.html", meta["files"][key])
    mode=meta.get("handoff",{}).get("mode")
    if mode=="active":
        need((dest / "Review/Showroom.html").is_file(), "저장 동작 검토판을 완성한 뒤 수집하세요.")
    if mode!="study" and not (dest / "Review/Showroom.html").exists():
        from .motion_preview import prepare_motion
        prepare_motion(folder, dest, meta)
    return visible_files(dest)
