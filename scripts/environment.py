"""호스트 경로를 저장하지 않고 새 위치에서 도구를 찾는다."""
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import sysconfig

from .base import ROOT, safe, need, next_folder, read, write, sha


def library():
    key = sys.implementation.cache_tag+"-"+sysconfig.get_platform()
    return safe(ROOT, "runtime/python/"+key)


def use_library():
    p = library()
    if (p/"selected.json").exists():
        name = read(p, "selected.json")["folder"]
        d = safe(p, name)
        need(d.is_dir(), "이 위치에서 python pipeline.py setup을 실행하세요.")
        sys.path.insert(0, str(d))


def setup(wheels=None):
    """프로젝트와 현재 Python ABI에만 적용되는 설치. 시스템 pip나 셸 프로필을 바꾸지 않는다."""
    source = safe(ROOT, "requirements.txt", file=True)
    env = library()
    if (env/"selected.json").exists():
        last = read(env, "selected.json")
        if last.get("requirements") == sha(source) and safe(env, last["folder"]).is_dir():
            try:
                modules()
                print("이미 준비되어 있습니다.")
                return
            except (ImportError, OSError, ValueError):
                pass
    folder = next_folder(env, "lib-")
    command = [sys.executable, "-B", "-m", "pip", "install", "--disable-pip-version-check",
               "--no-cache-dir", "--no-compile", "--only-binary=:all:", "--target", str(folder)]
    if wheels:
        d = Path(wheels).resolve(strict=True)
        need(d.is_dir(), "wheel 폴더를 지정하세요.")
        command += ["--no-index", "--find-links", str(d)]
    command += ["-r", str(source)]
    subprocess.run(command, check=True, cwd=ROOT)
    test = "import sys;sys.path.insert(0,sys.argv[1]);import numpy,PIL;from PIL import Image"
    subprocess.run([sys.executable, "-I", "-B", "-c", test, str(folder)], check=True)
    write(env/"selected.json", {"folder":folder.name, "requirements":sha(source)}, replace=True)
    print("프로젝트의 runtime/python에 필요한 패키지를 준비했습니다.")


def modules():
    try:
        import numpy
        from PIL import Image
        return {"numpy":numpy.__version__, "pillow":Image.__version__}
    except (ImportError, OSError) as e:
        raise ValueError(f"이미지 패키지를 불러오지 못했습니다. python pipeline.py setup을 실행하세요. {e}") from e


def blender():
    custom = os.environ.get("D3D_BLENDER")
    if custom:
        need(Path(custom).is_file(), "D3D_BLENDER 실행 파일 경로를 확인하세요.")
        return str(Path(custom).resolve())
    b = shutil.which("blender")
    if b:
        return b
    if sys.platform == "win32":
        d = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))/"Blender Foundation"
        def version(p):
            return tuple(int(g) for g in re.findall(r"\d+", p.parent.name))
        found = sorted(d.glob("Blender */blender.exe"), key=version)
        if found:
            return str(found[-1])
    elif sys.platform == "darwin":
        p = Path("/Applications/Blender.app/Contents/MacOS/Blender")
        if p.is_file():
            return str(p)
    return None


def doctor():
    result = {"python":platform.python_version(), "os":platform.system(), "pip":bool(importlib.util.find_spec("pip")),
              "images":{}, "blender":None, "video_optional":shutil.which("ffmpeg") is not None}
    try:
        result["images"] = modules()
    except ValueError as exc:
        result["setup"] = str(exc)
    b = blender()
    if b:
        p = subprocess.run([b,"--version"], text=True, encoding="utf8", errors="replace",
                           capture_output=True, timeout=45)
        lines = p.stdout.splitlines()
        if p.returncode == 0 and lines and lines[0].startswith("Blender "):
            result["blender"] = lines[0]
    if not result["blender"]:
        result["hint"] = "Blender를 설치하거나 D3D_BLENDER에 실행 파일 위치를 지정하세요."
    result["ready"] = bool(result["blender"] and result["images"])
    from .appearance.runtime import doctor as appearance_doctor
    result["appearance"] = appearance_doctor()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ready"] else 1


def call_blender(task, directory, folder, *args, blend=None):
    b = blender()
    need(b, "Blender를 찾지 못했습니다. D3D_BLENDER에 실행 파일 경로를 지정하세요.")
    command = [b,"-b","--factory-startup","--disable-autoexec"]
    if blend:
        command.append(str(safe(directory, blend.relative_to(directory), file=True)))
    worker = "fit_probe.py" if task in ("fit_native","fit_glb") else "worker.py"
    entry = safe(ROOT, "scripts/blender/"+worker, file=True)
    if task == "candidates" or (task == "stage" and "candidates" in read(directory, "plan.json")):
        entry = safe(ROOT, "scripts/candidates/worker.py", file=True)
    command += ["--python-exit-code","1","-P",str(entry),"--",task,directory.name,
                folder.relative_to(directory).as_posix(),*args]
    env = dict(os.environ)
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
        env.pop(key, None)
    log = safe(folder, task+".log")
    print("Blender",task,folder.relative_to(directory),flush=True)
    with log.open("xb") as stream:
        result = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        tail = log.read_text("utf8",errors="replace").splitlines()[-18:]
        raise ValueError("Blender 실패. "+str(log)+"\n"+"\n".join(tail))
