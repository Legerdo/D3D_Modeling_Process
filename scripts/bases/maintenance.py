"""동봉된 기준 소체 재시험과 관리용 재생성. 기존 목록과 작업을 덮어쓰지 않는다."""
import argparse
import hashlib
import os
import shutil
import subprocess
from urllib.request import urlopen

from scripts import environment
from scripts.base import ROOT, hashes, need, next_folder, read, safe, sha, write
from scripts.bases.library import FILES, catalog, passed


def relative(folder):
    return folder.relative_to(ROOT).as_posix()


def blender_worker(module, log, *args):
    return run_bundled("bases/" + module, log, *args)


def run_bundled(module, log, *args):
    """저장소 안의 제작·검증 모듈을 별도 시작 환경으로 실행한다."""
    exe = environment.blender()
    need(exe, "Blender를 찾지 못했습니다.")
    script = safe(ROOT/"scripts", module + ".py", file=True)
    cmd = [exe, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
           "-P", str(script), "--", *args]
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP")}
    with safe(ROOT, relative(log)).open("xb") as stream:
        result = subprocess.run(cmd, env=env, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
    need(result.returncode == 0, "Blender 실행 실패 " + relative(log) + "\n" +
         "\n".join(log.read_text("utf8", errors="replace").splitlines()[-18:]))


def run(folder, out, ids):
    blender_worker("probe", out / "probe.log", relative(folder), relative(out), *ids)
    ok = True
    for key in ids:
        report = read(out, key + ".json")
        good = passed(report)
        print(key, "PASS" if good else "HOLD", "최대 정점 차이", report["max_drift_mm"], "mm",
              "단면 경보", report["section_warnings"], "면 교차", {name: sum(report[name]["crossings"].values())
                                                          for name in ("native", "glb")})
        ok = ok and good
    print("기록", relative(out))
    return ok


def recheck(ids):
    entries = {v["id"]: v for v in catalog()}
    keys = ids or list(entries)
    need(len(set(keys)) == len(keys) and set(keys) <= entries.keys(), "중복 또는 미등록 소체 ID")
    folder = next_folder(safe(ROOT, "projects/_checks/bases"), "check-")
    if not run(safe(ROOT, "bases"), folder, keys):
        return 1
    for key in keys:
        actual = read(folder, key + ".json")
        for name in ("vertices", "triangles", "bones", "keys", "topology"):
            need(actual["native"][name] == entries[key][name], "목록과 다른 소체 " + key)
    return 0


def raw_files(cache, fetch):
    allowed = {"mpfb": "makehumancommunity/mpfb2", "quaternius": "olccamy/CanvasPro"}
    for family, source in read(ROOT, "bases/sources.json").items():
        prefix = source["revision_path"]
        need(prefix.startswith(allowed[family] + "/") and source["license"] == "CC0-1.0", "출처 확인 필요")
        for name, expected in source["sha256"].items():
            rel = prefix + name
            dest = safe(cache, rel)
            if fetch and not dest.exists():
                with urlopen("https://raw.githubusercontent.com/" + rel, timeout=40) as stream:
                    data = stream.read(12 * 1024 * 1024)
                need(hashlib.sha256(data).hexdigest() == expected, "다운로드 해시 불일치 " + name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as stream:
                    stream.write(data)
            need(dest.is_file() and sha(dest) == expected, "원자료 누락·변경 " + name)


def package(models, out):
    from scripts.bases.sheets import gallery, sheet, motion
    import numpy as np

    packets, reports = {}, {}
    index = {"version": 1, "models": {}}
    for key in read(ROOT, "bases/profiles.json"):
        dest = safe(models, key)
        info = read(out, key + ".json")
        need(info["id"] == key and passed(info), key + " 동작 검사 보류")
        with np.load(safe(out, key + ".npz", file=True), allow_pickle=False) as data:
            packets[key] = dict(data)
        reports[key] = info
        write(dest / "probe.json", info)
        sheet(packets[key], info, dest / "wireframe.jpg")
        index["models"][key] = hashes(dest, [dest / name for name in FILES])
    gallery(packets, reports, models / "gallery.jpg")
    motion(packets, models / "hands.jpg")
    motion(packets, models / "expressions.jpg", facial=True)
    names = ["profiles.json", "sources.json", "tuning.json", "gallery.jpg", "hands.jpg", "expressions.jpg"]
    for file in names[:3]:
        with safe(ROOT, "bases/" + file, file=True).open("rb") as src, safe(models, file).open("xb") as dst:
            shutil.copyfileobj(src, dst)
    index["shared"] = hashes(models, [models / f for f in names])
    write(models / "registry.json", index)


def rebuild():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true", help="고정한 CC0 원자료만 내려받기")
    mode.add_argument("--cache", help="이미 받은 원자료 폴더의 프로젝트 상대 경로")
    args = parser.parse_args()
    environment.use_library()
    environment.modules()
    folder = next_folder(safe(ROOT, "projects/_checks/bases"), "rebuild-")
    cache = folder / "source" if args.fetch else safe(ROOT, args.cache)
    raw_files(cache, args.fetch)
    models = folder / "bases"
    blender_worker("make", folder / "make.log", relative(cache), relative(models))
    need(run(models, folder, list(read(ROOT, "bases/profiles.json"))), "부품 동작 검사 보류")
    package(models, folder)
    print("검토용 새 폴더", relative(models))


if __name__ == "__main__":
    rebuild()
