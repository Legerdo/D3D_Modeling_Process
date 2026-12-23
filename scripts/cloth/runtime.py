"""확인한 라이브러리만 별도 Python 경로에 설치한다. 제작 코드·Blender에는 로드하지 않는다."""
import argparse
import os
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen

from ..base import ROOT, safe, read, sha, need, next_folder, hashes, verify_hashes, write, digest


def lock():
    return read(ROOT, "scripts/cloth/solver.lock.json")


def runtime_root():
    return safe(ROOT, "runtime/cloth-engine")


def verify(bundle, gpu=False):
    pinned = lock()
    need(set(pinned["files"]) == {x.relative_to(bundle).as_posix() for x in bundle.rglob("*") if x.is_file()},
         "의상 해석기 구성 변경")
    verify_hashes(bundle, {p: info["sha256"] for p, info in pinned["files"].items()})
    if gpu:
        package = safe(bundle.parent, "gpu")
        meta = read(bundle.parent, "wheels.json")
        need(meta["abi"] == sys.implementation.cache_tag and
             meta["requirements"] == sha(safe(ROOT, "scripts/cloth/webgpu.txt", file=True)),
             "WebGPU 환경이 달라졌습니다. cloth-setup --webgpu로 별도 설치하세요.")
        verify_hashes(package, meta["files"])
        need(set(meta["files"]) == {p.relative_to(package).as_posix() for p in package.rglob("*") if p.is_file()},
             "WebGPU 설치 폴더가 달라졌습니다.")


def selected(gpu=False):
    folder = runtime_root()
    need((folder / "current.json").is_file(), "선택 기능입니다. 먼저 python pipeline.py cloth-setup을 실행하세요.")
    info = read(folder, "current.json")
    need(info["lock"] == digest(lock()), "고정 버전이 달라졌습니다. cloth-setup을 다시 실행하세요.")
    need(not gpu or info["webgpu"], "WebGPU를 쓰려면 cloth-setup --webgpu를 실행하세요.")
    bundle = safe(folder, info["path"] + "/lib")
    verify(bundle, gpu)
    return bundle


def setup(webgpu=False, offline=None):
    """네트워크 사용은 이 명령에서만 허용한다. 중단 시 직전 설치는 유지한다."""
    spec = lock()
    home = runtime_root()
    if (home / "current.json").is_file():
        try:
            selected(webgpu)
            print("프로젝트 전용 의상 솔버가 준비돼 있습니다.")
            return
        except (OSError, ValueError, KeyError):
            pass
    target = next_folder(home, "lib-")
    lib = target / "lib"
    source = Path(offline).resolve(strict=True) if offline else None
    for rel, meta in spec["files"].items():
        dest = safe(lib, rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = "https://raw.githubusercontent.com/sagwl96/nedo-cloth/" + spec["commit"] + "/" + rel
        with (safe(source, rel, file=True).open("rb") if source else urlopen(url, timeout=40)) as remote:
            data = remote.read(meta["bytes"] + 1)
        need(len(data) == meta["bytes"], "의상 솔버 파일의 길이가 다릅니다. " + rel)
        with dest.open("xb") as f:
            f.write(data)
        need(sha(dest) == meta["sha256"], "의상 솔버 파일이 등록본과 다릅니다. " + rel)
    if webgpu:
        where = target / "gpu"
        req = safe(ROOT, "scripts/cloth/webgpu.txt", file=True)
        cmd = [sys.executable, "-I", "-B", "-m", "pip", "install", "--isolated", "--disable-pip-version-check",
               "--no-cache-dir", "--no-input", "--no-deps", "--require-hashes", "--only-binary=:all:",
               "--target", str(where), "--no-compile", "-r", str(req)]
        if source:
            cmd += ["--no-index", "--find-links", str(source)]
        subprocess.run(cmd, cwd=target, check=True)
        write(target / "wheels.json", dict(abi=sys.implementation.cache_tag, requirements=sha(req),
              files=hashes(where, [p for p in where.rglob("*") if p.is_file()])))
    verify(lib, webgpu)
    write(home / "current.json", {"path": target.name, "lock": digest(spec), "webgpu": webgpu}, replace=True)
    print("NeDO Cloth", spec["release"], "CPU", "+ WebGPU" if webgpu else "", target.relative_to(ROOT))


def solve(folder, backend):
    selected(backend == "webgpu")
    entry = safe(ROOT, "scripts/cloth/worker.py", file=True)
    command = [sys.executable, "-I", "-B", str(entry), folder.relative_to(ROOT).as_posix(), backend]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    with (folder / "solver.log").open("xb") as stream:
        result = subprocess.run(command, cwd=ROOT, env=env, stderr=subprocess.STDOUT, stdout=stream)
    if result.returncode:
        tail = (folder / "solver.log").read_text("utf8", errors="replace").splitlines()[-12:]
        raise ValueError("의상 계산 실패. " + str(folder) + "\n" + "\n".join(tail))
    return read(folder, "result.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--webgpu", action="store_true")
    cli.add_argument("--offline")
    setup(**vars(cli.parse_args()))
