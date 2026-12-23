"""설치와 컴파일의 입력은 Git에 두고, 다시 만들 수 있는 결과만 캐시에 둔다."""

import importlib
import platform
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from scripts import environment
from scripts.base import ROOT, need, next_folder, read, safe, sha, write

HOME = "runtime/toolchain"
NATIVE = "tools/geometry/raster.cpp"
EXTRA = "tools/geometry/requirements.txt"
LOCK = "references/python-wheels.json"
TARGET = sys.implementation.cache_tag + "-" + sysconfig.get_platform()
LIBRARY = "camera" + (".dll" if sys.platform == "win32" else ".dylib" if sys.platform == "darwin" else ".so")


def sources(cache=None, fetch=False):
    """동봉 소체·프로필을 대조하고 요청할 때만 원자료를 추가 확인한다."""
    from scripts.bases import library, maintenance
    from scripts.appearance import shape

    families = read(ROOT, "bases/sources.json")
    target = shape.catalog()
    report = dict(
        bases=len(list(library.catalog())),
        shape_targets=len(target["targets"]),
        source_files=sum(len(group["sha256"]) for group in families.values()),
        raw_verified=False,
    )
    if cache or fetch:
        where = Path(cache).resolve(strict=True) if cache else safe(ROOT, HOME + "/sources")
        if fetch:
            need(not cache, "외부 보관본에는 쓰지 않습니다.")
        maintenance.raw_files(where, fetch)
        report["raw_verified"] = True
    return report


def path(kind):
    need(kind in ("fit", "native"), "추가 도구 종류 오류")
    return safe(ROOT, f"{HOME}/{kind}/{TARGET}")


def selected(kind):
    parent = path(kind)
    marker = safe(parent, "selected.json")
    if not marker.exists():
        return None
    info = read(parent, "selected.json")
    name = NATIVE if kind == "native" else EXTRA
    need(
        info["source"] == sha(safe(ROOT, name, file=True)) and info["target"] == TARGET,
        f"{kind} 제작 기준이 바뀌었습니다. python -B -m tools setup --{kind} --rebuild",
    )
    out = safe(parent, info["folder"])
    need(out.is_dir(), f"{kind} 설치 폴더가 없습니다.")
    if kind == "native":
        binary = safe(out, LIBRARY, file=True)
        need(sha(binary) == info["binary"], "가속 라이브러리 해시 불일치")
        return binary
    need(safe(out, "scipy/__init__.py", file=True).is_file(), "SciPy 설치본 누락")
    return out


def use_fit():
    extra = selected("fit")
    need(extra, "깊이 보간에는 python -B -m tools setup --fit 이 필요합니다.")
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))
    scipy = importlib.import_module("scipy")
    need(
        Path(scipy.__file__).resolve().is_relative_to(extra)
        and "scipy==" + scipy.__version__ == (ROOT / EXTRA).read_text("utf8").strip(),
        "프로젝트 전용 SciPy 파일과 버전이 다릅니다.",
    )
    return scipy


def verify_wheels(wheels, include_fit):
    """확인한 플랫폼의 고정 파일만 허용한다. 다른 환경은 pip의 해당 ABI 선택을 사용한다."""
    lock = read(ROOT, LOCK)
    tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    if lock["tag"] != f"{tag}-{tag}-{sysconfig.get_platform().replace('-', '_')}":
        return
    for item in lock["files"]:
        if not include_fit and item["name"].startswith("scipy-"):
            continue
        file = safe(wheels, item["name"], file=True)
        need(
            file.stat().st_size == item["bytes"] and sha(file) == item["sha256"],
            "설치 파일 크기·해시 불일치 " + file.name,
        )


def wheelhouse(offline, include_fit):
    if offline:
        folder = Path(offline).resolve(strict=True)
        need(folder.is_dir(), "설치 파일 폴더를 지정하세요.")
    else:
        folder = safe(ROOT, HOME + "/wheels")
        folder.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable,
            "-B",
            "-m",
            "pip",
            "download",
            "--disable-pip-version-check",
            "--no-cache-dir",
            "--only-binary=:all:",
            "--no-deps",
            "--dest",
            str(folder),
            "-r",
            str(ROOT / "requirements.txt"),
        ]
        if include_fit:
            command.extend(["-r", str(ROOT / EXTRA)])
        subprocess.run(command, cwd=ROOT, check=True, timeout=480)
    verify_wheels(folder, include_fit)
    return folder


def install_fit(wheels):
    folder = next_folder(path("fit"), "lib-")
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-index",
            "--no-cache-dir",
            "--no-deps",
            "--no-compile",
            "--only-binary=:all:",
            "--find-links",
            str(wheels),
            "--target",
            str(folder),
            "-r",
            str(ROOT / EXTRA),
        ],
        cwd=ROOT,
        check=True,
        timeout=360,
    )
    environment.use_library()
    script = (
        "import sys;sys.path.insert(0,sys.argv[1]);from scripts.environment import use_library;"
        "use_library();sys.path.insert(0,sys.argv[2]);import scipy;from scipy import ndimage;"
        "from scipy.spatial import cKDTree;from scipy.interpolate import PchipInterpolator;"
        "assert 'scipy=='+scipy.__version__==sys.argv[3];print('SciPy',scipy.__version__)"
    )
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            script,
            str(ROOT),
            str(folder),
            (ROOT / EXTRA).read_text("utf8").strip(),
        ],
        check=True,
        timeout=90,
    )
    write(
        path("fit") / "selected.json",
        dict(target=TARGET, source=sha(ROOT / EXTRA), folder=folder.name),
        replace=True,
    )


def build_native():
    compiler = shutil.which("g++") or shutil.which("clang++")
    need(compiler, "C++17 컴파일러가 없습니다. 가속 없이 NumPy 경로를 사용할 수 있습니다.")
    out = next_folder(path("native"), "build-")
    target = out / LIBRARY
    flags = ["-std=c++17", "-O3", "-ffp-contract=off", "-shared"]
    flags += ["-static"] if sys.platform == "win32" else ["-fPIC"]
    source = safe(ROOT, NATIVE, file=True)
    subprocess.run([compiler, *flags, str(source), "-o", str(target)], cwd=out, check=True, timeout=180)
    from .geometry.projection import selfcheck

    selfcheck(target)
    version = subprocess.run(
        [compiler, "--version"], capture_output=True, text=True, errors="replace", check=True, timeout=15
    ).stdout.splitlines()[0]
    write(
        path("native") / "selected.json",
        dict(
            target=TARGET,
            source=sha(source),
            binary=sha(target),
            folder=out.name,
            compiler=version,
            flags=flags,
        ),
        replace=True,
    )
    print("직교 투영 가속 검증 완료", target.relative_to(ROOT))


def setup(args):
    wheels = wheelhouse(args.wheels, args.fit)
    environment.use_library()
    environment.setup(wheels)
    environment.use_library()
    if args.fit:
        if args.rebuild or not (path("fit") / "selected.json").exists():
            install_fit(wheels)
        print("보간", use_fit().__version__)
    if args.native:
        if args.rebuild or not (path("native") / "selected.json").exists():
            build_native()
        from .geometry.projection import selfcheck

        selfcheck(selected("native"))
    print("공용 계산 준비 완료", platform.python_version(), environment.modules())


def restore(args):
    """새 체크아웃을 위한 일괄 준비. 기존 작업과 사용자의 전역 설정은 건드리지 않는다."""
    from scripts.appearance import runtime as renderer
    from scripts.cloth import runtime as cloth
    from argparse import Namespace

    offline = Path(args.offline).resolve(strict=True) if args.offline else None
    build = bool(shutil.which("g++") or shutil.which("clang++"))
    fit = sys.version_info >= (3, 12)
    setup(Namespace(wheels=offline / "wheels" if offline else None, fit=fit, native=build, rebuild=False))
    renderer.setup(offline / "renderer" if offline else None)
    cloth.setup(webgpu=args.webgpu, offline=offline / "cloth" if offline else None)
    cloth.selected(args.webgpu)
    info = renderer.doctor()
    need(info["ready"], "외부 촬영 준비 실패 " + str(info.get("reason", info)))
    need(environment.blender(), "기본 모델링은 Blender가 필요합니다.")
    sources()
    print(
        "설치와 검증 완료",
        "SciPy" if fit else "보간 미설치",
        "투영 가속" if build else "NumPy 투영",
        "WebGPU 설치" if args.webgpu else "CPU 원단",
    )
