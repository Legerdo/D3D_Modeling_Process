"""모델 하나에 작업 이력 하나와 최신 인계 사본 한 벌만 노출한다."""

from contextlib import contextmanager, redirect_stdout
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
import io
import json
import os
import shutil

from .base import MODELS, ROOT, model_name, need, projects, read, safe, sha, title_name, write

POINTER = "current.json"
INDEX = "Start.html"
PREVIEW = "Preview"


def grouped(folder):
    return (
        folder.parent.parent == projects()
        and model_name(folder.name) == folder.parent.name
        or folder.parent.name == "work"
        and folder.parent.parent.parent == MODELS
        and model_name(folder.name) == folder.parent.parent.name
    )


def _subject(folder):
    return safe(MODELS, model_name(folder.name))


def _work(subject):
    name = title_name(subject.name)
    need(
        subject.parent == MODELS and name.casefold() not in {"legacy_work", "_checks", "_archive"},
        "예약된 보관함 이름입니다.",
    )
    safe(ROOT, subject.relative_to(ROOT))
    directory = safe(projects(), name)
    marker = safe(directory, "collection.json")
    header = dict(version=1, name=name)
    if marker.exists():
        need(read(directory, marker.name) == header, "다른 이름으로 등록된 보관함입니다.")
    else:
        need(
            not subject.exists() or (subject.is_dir() and not any(subject.iterdir())),
            "기존 사용자 폴더를 덮어쓸 수 없습니다. 다른 대상명을 지정하세요.",
        )
        need(
            not directory.exists() or (directory.is_dir() and not any(directory.iterdir())),
            "미등록 작업 보관함에 파일이 있습니다.",
        )
        write(marker, header)
    return directory


@contextmanager
def _exclusive(work, key):
    # 같은 모델의 파일 교체 중에만 잠근다. 실패한 다른 실행의 잠금은 임의로 지우지 않는다.
    lock = safe(work, "." + key + ".lock")
    with lock.open("x", encoding="utf8") as stream:
        stream.write(str(os.getpid()))
    try:
        yield
    finally:
        lock.unlink()


def allocate(args):
    """기존 등록기는 격리 위치에서 실행한다. 입력 오류가 나도 새 대상 폴더가 남지 않는다."""
    from .reference import inputs

    name = title_name(args.name)
    subject = safe(MODELS, name)
    pending = safe(ROOT, "runtime/transient/init")
    pending.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=pending) as scratch:
        root = safe(ROOT, Path(scratch).relative_to(ROOT))
        stream = io.StringIO()
        original = inputs.MODELS
        # 봉인한 1.4 입력기의 초기 저장 위치만 이 CLI 프로세스에서 잠시 전환한다.
        try:
            inputs.MODELS = root
            with redirect_stdout(stream):
                need(inputs.initialize(args) == 0, "작업 등록 실패")
        finally:
            inputs.MODELS = original
        result = json.loads(stream.getvalue())
        folder = safe(ROOT, result["job"])
        need(folder.parent == root and model_name(folder.name) == name, "임시 작업 위치 불일치")
        for filename, prefix in (
            ("PRODUCTION.md", "../../"),
            ("VALIDATION.md", "../../"),
            ("reference/README.md", "../../../"),
        ):
            path = safe(folder, filename, file=True)
            s = path.read_text("utf8")
            for section in ("docs", "templates"):
                s = s.replace("(" + prefix + section + "/", "(../" + prefix + section + "/")
            write(path, s, replace=True)

        work = _work(subject)
        with _exclusive(work, "init"):
            # 이전 단층·보관 작업과도 ID가 충돌하지 않도록 한다. 기존 작업은 이름을 바꾸지 않는다.
            for n in range(1, 10000):
                key = folder.name + (f"_{n:02d}" if n > 1 else "")
                if any(safe(d, key).exists() for d in (work, MODELS, MODELS / "legacy_work")):
                    continue
                dest = safe(work, key)
                need(folder.parent == root and dest.parent == work and not dest.exists(), "새 작업 번호 충돌")
                folder.rename(dest)
                result.update(
                    job=dest.relative_to(ROOT).as_posix(), id=key, output=subject.relative_to(ROOT).as_posix()
                )
                return dest, result
            raise ValueError("같은 이름의 작업이 너무 많습니다.")


def _names(name):
    return (name + ".blend", name + ".glb", INDEX)


def _current(subject, directory):
    path = safe(directory, POINTER)
    if not path.exists():
        return None
    item = read(directory, POINTER)
    need(
        item["version"] in (1, 2)
        and model_name(item["job"]) == subject.name
        and set(item["files"]) == set(_names(subject.name)),
        "최신 출력 대장 오류",
    )
    source = safe(directory, item["job"])
    need(sha(safe(source, "delivery.json", file=True)) == item["delivery"], "인계 대장과 작업 ID를 확인하세요.")
    files = read(source, "delivery.json")["files"]
    need(all(item["files"][k] == files[k] for k in _names(subject.name)[:2]), "이전 인계본과 사본 기록 불일치")
    return item


def _checked_delivery(folder):
    meta = read(folder, "delivery.json")
    for name in _names(model_name(folder.name))[:2]:
        need(meta["files"].get(name) == sha(safe(folder, name, file=True)), "인계 원본 불일치 " + name)
    return meta


def verify_visible(folder):
    if not grouped(folder):
        return
    subject = _subject(folder)
    current = _current(subject, folder.parent)
    if not current or current["job"] != folder.name:
        return
    meta = _checked_delivery(folder)
    for name in _names(subject.name):
        actual = sha(safe(subject, name, file=True))
        need(
            actual == current["files"][name] and (name == INDEX or actual == meta["files"][name]),
            "최신 사본이 변경됐습니다. 수정본을 보관한 뒤 collect로 복구하세요. " + name,
        )

    if current["version"] == 2:
        from .presentation import visible_files

        need(
            visible_files(safe(subject, PREVIEW)) == current["preview"],
            "완성된 비교·열람 자료가 변경되었습니다.",
        )


def _page(folder, meta, staged):
    from string import Template

    name = _subject(folder).name
    template = Template(safe(ROOT, "templates/model-home.html", file=True).read_text("utf8"))
    links = []

    def add(path, label):
        if safe(staged, path).is_file():
            css = ' class="primary"' if not links else ""
            links.append(f'<a{css} href="{quote(path)}">{escape(label)}</a>')

    add("Preview/Review/Start.html", "검토 홈 열기")
    add("Preview/Review/Showroom.html", "전신 동작 · 3D로 보기")
    if (staged / "Preview/Review/report/motion.json").is_file():
        report = read(staged, "Preview/Review/report/motion.json")
        if report.get("hands",{}).get("mode") == "preview":
            links.append('<a href="Preview/Review/Showroom.html#hands">손가락 시범</a>')
            links.append('<a href="Preview/Review/Showroom.html#grip">파지 시범</a>')
    add("Preview/Review/Motion.mp4", "저장 동작 발췌 영상")
    add("Preview/movement.mp4", "동작 영상")
    add("Preview/Gaze.html", "3D 시선과 표정")
    add("Preview/comparison.html", "원화 비교")
    for ext, title in (("glb", "GLB 교환 파일"), ("blend", "Blender 편집 파일")):
        links.append(f'<a download href="{quote(name + "." + ext)}">{title}</a>')
    add("Preview/Review/Portrait.html", "얼굴 전후 비교")
    add("Preview/orbit.mp4", "회전 영상")
    add("Preview/comparison.png", "비교표")
    for p in sorted((staged / PREVIEW).glob("*Portable.zip")):
        add("Preview/" + p.name, "이동용 묶음")
    scope = meta["scope"]
    label = "등록 구도 검증" if scope["scope"] != "limited" else "부분 검증"
    if scope.get("missing"):
        label += " · " + ", ".join(scope["missing"]) + " 미확인"
    if meta.get("handoff"):
        role=meta["handoff"]
        label += " · "+("BLEND·GLB 저장 동작 7종" if role["mode"]=="active" else
                        ("화면 시범" if role["mode"]=="preview" else "부분 연구")+" · "+role["reason"])
    return template.substitute(
        name=escape(name.replace("_", " ")),
        job=escape(folder.name),
        date=escape(meta["created"][:10]),
        scope=escape(label),
        links="".join(links),
        preview="Preview/preview.png",
    )


def _replace(subject, staged, directory, old):
    # 파일을 덮기 전에 소유권·사용자 변경을 전수 확인한다. 오류가 나면 이동한 항목만 복원한다.
    keys = _names(subject.name)
    pairs = [(staged / k, safe(subject, k)) for k in keys]
    pairs.append((staged / POINTER, safe(directory, POINTER)))
    for _, out in pairs[:-1]:
        if out.exists():
            need(
                old and out.is_file() and sha(out) == old["files"][out.name],
                f"편집한 파일을 보존했습니다. 따로 보관한 후 collect로 다시 정리하세요. {out.name}",
            )
    from .presentation import visible_files

    old_view = safe(subject, PREVIEW)
    if old_view.exists():
        need(
            old and old["version"] == 2 and visible_files(old_view) == old["preview"],
            "편집한 Preview 자료를 보존했습니다. 따로 보관한 뒤 collect를 실행하세요.",
        )
    pairs.insert(0, (staged / PREVIEW, old_view))
    backup = staged / "previous"
    backup.mkdir()
    stored, installed = [], []
    try:
        for src, dest in pairs:
            if dest.exists():
                keep = backup / dest.name
                os.replace(dest, keep)
                stored.append((dest, keep))
            os.replace(src, dest)
            installed.append(dest)
        verify_visible(directory / read(directory, POINTER)["job"])
    except BaseException:
        for dest in reversed(installed):
            os.replace(dest, staged / dest.name)
        for dest, keep in reversed(stored):
            os.replace(keep, dest)
        raise


def collect(folder):
    """승인 원본은 건드리지 않고 검증된 사본과 오프라인 진입 화면을 교체한다."""
    need(grouped(folder), "모델별 작업 보관함에 있는 인계 ID를 지정하세요.")
    subject = _subject(folder)
    need(read(folder, "plan.json")["name"] == subject.name, "보관함과 작업 대상명 불일치")
    from .handoff import active
    if active(read(folder,"plan.json")):
        from .review_package import verify
        verify(folder)
    directory = folder.parent
    subject.mkdir(parents=True, exist_ok=True)
    with _exclusive(directory, "publish"):
        old = _current(subject, directory)
        meta = _checked_delivery(folder)
        with TemporaryDirectory(dir=directory, prefix=".output-") as tmp:
            staged = Path(tmp)
            names = _names(subject.name)
            for name in names[:2]:
                shutil.copyfile(safe(folder, name, file=True), staged / name)
                need(sha(staged / name) == meta["files"][name], "복사본의 해시가 다릅니다. " + name)
            from .presentation import prepare

            preview = prepare(folder, staged / PREVIEW, meta)
            write(staged / INDEX, _page(folder, meta, staged))
            item = dict(
                version=2,
                preview=preview,
                job=folder.name,
                delivery=sha(folder / "delivery.json"),
                files={k: sha(staged / k) for k in names},
            )
            write(staged / POINTER, item)
            _replace(subject, staged, directory, old)
    return dict(job=folder.name, output=subject.relative_to(ROOT).as_posix(), files=[*names, PREVIEW])


def deliver(folder, args, candidates):
    from argparse import Namespace
    from . import workflow
    from .candidates import gates

    def checked():
        return (
            gates.dispatch(folder, Namespace(action="verify"))
            if candidates
            else workflow.status(folder, final=True)
        )

    if args.action == "verify":
        stream = io.StringIO()
        with redirect_stdout(stream):
            rc = checked()
        if not rc:
            from .handoff import active
            if active(read(folder,"plan.json")):
                from .review_package import verify
                verify(folder)
            verify_visible(folder)
        print(stream.getvalue(), end="")
        return rc
    if args.action == "collect":
        stream = io.StringIO()
        with redirect_stdout(stream):
            rc = checked()
        if rc:
            print(stream.getvalue(), end="")
            return rc
        print(json.dumps(collect(folder), ensure_ascii=False, indent=2))
        return 0
    stream = io.StringIO()
    with redirect_stdout(stream):
        rc = gates.dispatch(folder, args) if candidates else workflow.publish(folder, args.video)
    if not rc and grouped(folder):
        from .handoff import active
        if active(read(folder,"plan.json")):
            print("가동본을 작업지에 저장했습니다. movement와 film 후 collect로 한 번만 수집하세요.")
        else:
            collect(folder)
    print(stream.getvalue(), end="")
    return rc
