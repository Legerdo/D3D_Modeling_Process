"""승인 도구 설치와 촬영 환경을 분리한다. 모델 파일을 네트워크로 전송하지 않는다."""

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from urllib.request import urlopen

from ..base import ROOT, safe, sha, read, write, digest, need, next_folder, link

SOURCE = ROOT / "scripts" / "appearance"
LUT = (
    "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Renderer/"
    "e7d11c9d02c747783915334ddb3927bc3891e24b/assets/images/lut_sheen_E.png"
)
LUT_HASH = "4750d5900c74dce10850824dbddfd1e58d1f6b17bdba2ee2e3d8ac7706c8efdc"


def studio():
    """고정된 넓은 주광·반사판·약한 후광을 Radiance RGBE로 수치화한다."""
    result = bytearray(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 48 +X 96\n")
    for j in range(48):
        el = math.pi * (0.5 - (j + 0.5) / 48)
        values = []
        for i in range(96):
            yaw = math.tau * ((i + 0.5) / 96 - 0.5)
            x, y, z = math.cos(el) * math.cos(yaw), math.sin(el), math.cos(el) * math.sin(yaw)
            key = 4.6 * max(0.0, -0.52 * x + 0.63 * y + 0.57 * z) ** 9
            fill = 1.18 * max(0.0, 0.85 * x + 0.25 * y + 0.46 * z) ** 6
            rim = 3.0 * max(0.0, 0.12 * x + 0.41 * y - 0.9 * z) ** 14
            rgb = [
                0.34 + key + fill * 0.85 + rim * 0.8,
                0.36 + key * 0.95 + fill * 0.9 + rim * 0.94,
                0.41 + key * 0.88 + fill + rim,
            ]
            _, exponent = math.frexp(max(rgb))
            values.append([int(math.ldexp(c, 8 - exponent)) for c in rgb] + [exponent + 128])
        result.extend([2, 2, 0, 96])
        for channel in zip(*values, strict=True):
            result.extend([96, *channel])
    return bytes(result)


def lock_id():
    return digest(
        [
            sha(SOURCE / "package.json"),
            sha(SOURCE / "package-lock.json"),
            LUT_HASH,
            hashlib.sha256(studio()).hexdigest(),
        ]
    )


def tree(folder):
    items = {}
    for p in sorted(folder.rglob("*")):
        need(not link(p), "렌더러에 연결 파일이 있습니다.")
        if p.is_file():
            items[p.relative_to(folder).as_posix()] = sha(p)
    return digest(items)


def selected():
    home = safe(ROOT, ".work/appearance-engine")
    need(
        (home / "current.json").is_file(), "python -B pipeline.py render-setup으로 로컬 렌더러를 준비하세요."
    )
    rec = read(home, "current.json")
    folder = safe(home, rec["folder"])
    need(
        rec["lock"] == lock_id() and folder.is_dir() and tree(folder) == rec["tree"],
        "렌더러 파일 변경. render-setup으로 다시 준비하세요.",
    )
    need(
        sha(folder / "lut.png") == LUT_HASH and (folder / "studio.hdr").read_bytes() == studio(),
        "렌더러 조명 파일이 다릅니다.",
    )
    return folder, rec


def clean_env():
    return {
        k: v
        for k, v in os.environ.items()
        if k.upper() not in {"NODE_OPTIONS", "NODE_PATH", "PLAYWRIGHT_BROWSERS_PATH", "NODE_EXTRA_CA_CERTS"}
    }


def setup(offline=None):
    home = safe(ROOT, ".work/appearance-engine")
    if (home / "current.json").is_file():
        try:
            selected()
            print("고정한 외부 렌더러가 준비되어 있습니다.")
            return
        except (OSError, ValueError, KeyError):
            pass
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    need(npm and shutil.which("node"), "Node.js와 npm이 필요합니다.")
    path = next_folder(home, "r")
    for f in ("package-lock.json", "package.json"):
        shutil.copyfile(safe(SOURCE, f, file=True), path / f)
    if offline:
        pack = Path(offline).resolve(strict=True)
        source_cache = safe(pack, "npm-cache")
        need(source_cache.is_dir(), "오프라인 npm-cache가 없습니다.")
        need(not any(link(p) for p in source_cache.rglob("*")), "오프라인 캐시 안에 링크가 있습니다.")
        cache = next_folder(home, "offline-cache-")
        shutil.copytree(source_cache, cache, dirs_exist_ok=True)
        blob = safe(pack, "lut.png", file=True).read_bytes()
    else:
        cache = safe(home, "npm-cache")
        with urlopen(LUT, timeout=45) as r:
            blob = r.read(100000)
    need(hashlib.sha256(blob).hexdigest() == LUT_HASH, "Khronos LUT 해시 불일치")
    (path / "lut.png").write_bytes(blob)
    (path / "studio.hdr").write_bytes(studio())
    args = [
        npm,
        "ci",
        "--ignore-scripts",
        "--no-audit",
        "--no-fund",
        "--no-bin-links",
        "--no-update-notifier",
        "--cache",
        str(cache),
    ]
    if offline:
        args.append("--offline")
    subprocess.run(args, cwd=path, check=True, env=clean_env(), timeout=360)
    deps = read(SOURCE, "package.json")["dependencies"]
    for name, v in deps.items():
        need(read(path, "node_modules/" + name + "/package.json")["version"] == v, "설치 버전 오류 " + name)
    write(home / "current.json", dict(folder=path.name, tree=tree(path), lock=lock_id()), replace=True)
    print("프로젝트 전용 외부 검사 준비 완료", path.relative_to(ROOT))


def browser():
    custom = os.environ.get("D3D_BROWSER")
    if custom:
        p = Path(custom).resolve(strict=True)
        need(p.is_file(), "D3D_BROWSER는 Chromium 계열 실행 파일이어야 합니다.")
        return str(p)
    options = [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge")]
    if os.name == "nt":
        for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            for rel in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
                options.append(str(Path(os.environ.get(key, "")) / rel))
    options.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    p = next((x for x in options if x and Path(x).is_file()), None)
    need(p, "D3D_BROWSER에 Chromium 계열 실행 파일을 지정하세요.")
    return p


def invoke(request, timeout=360):
    folder, rec = selected()
    node = shutil.which("node")
    need(node, "로컬 GLB 검수에는 Node.js가 필요합니다.")
    exe = browser()
    backend = os.environ.get("D3D_RENDER_BACKEND", "default")
    need(backend in ("default", "d3d11", "swiftshader", "vulkan"), "지원하지 않는 렌더러 백엔드")
    args = dict(request, browser=exe, backend=backend, engine=str(folder))
    p = subprocess.run(
        [node, str(SOURCE / "driver.mjs")],
        input=json.dumps(args).encode(),
        capture_output=True,
        timeout=timeout,
        env=clean_env(),
        cwd=ROOT,
    )
    need(p.returncode == 0, "외부 GLB 검사 중단 " + p.stderr.decode("utf8", "replace")[-1600:])
    result = json.loads(p.stdout)
    env = result["environment"]
    env.update(
        version=1,
        engine_sha256=rec["tree"],
        package=read(SOURCE, "package.json")["dependencies"],
        hdri_sha256=sha(folder / "studio.hdr"),
        lut_sha256=LUT_HASH,
        browser_sha256=sha(exe),
        driver_sha256=sha(SOURCE / "driver.mjs"),
        requested=backend,
    )
    result["environment_id"] = digest(env)
    return result


def doctor():
    try:
        info = invoke(dict(action="doctor"), timeout=60)
        return dict(ready=True, **info)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as e:
        return dict(ready=False, reason=str(e))
