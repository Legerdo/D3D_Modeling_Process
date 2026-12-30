"""현재 공용 소스의 독립 복구 시험. 작업 중인 저장소의 인덱스와 개인 자료는 복사하지 않는다."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.base import ROOT, need, safe, sha, link
from tools import preservation


def bundle(path):
    from scripts.appearance.runtime import selected as renderer
    from scripts.cloth.runtime import selected as cloth

    engine, _ = renderer()
    for src, name in ((safe(ROOT, "runtime/toolchain/wheels"), "wheels"),
                      (safe(ROOT, "runtime/appearance-engine/npm-cache"), "renderer/npm-cache"),
                      (cloth(), "cloth")):
        need(src.is_dir() and not any(link(q) for q in src.rglob("*")), "설치 원본 확인 " + name)
        shutil.copytree(src, path/name)
    shutil.copyfile(engine/"lut.png", path/"renderer/lut.png")


def checkout(dest):
    # 현재 트리의 관리 파일과 대장에 속하는 신규 공용 파일만 고른다.
    current = preservation.tracked()
    need(current and Path.cwd().resolve() == ROOT, "프로젝트 Git 루트에서 실행하세요.")
    files = {Path(k) for k in current}
    registered = {s for v in preservation.catalog().values() for s in v["paths"]}
    extra = set(preservation._source_files())
    extra.update(Path(p) for p in registered if (ROOT/p).is_file())
    for p in extra - files:
        need(preservation.registered(p,registered), "대장에 없는 신규 파일 " + str(p))
    files.update(extra)
    for name in sorted(files):
        need(name.parts[0] not in preservation.PRIVATE or name.as_posix()=="models/.gitkeep",
             "개인 경로가 공용 목록에 포함됐습니다.")
        original = safe(ROOT,name,file=True)
        target = safe(dest,name)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(original,target)
        need(sha(original)==sha(target),"사본 불일치 " + str(name))
    return files


def run(offline):
    area = safe(ROOT, "runtime/transient")
    area.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=area, prefix="restore-") as temp:
        work = Path(temp).resolve()
        need(work.parent == area.resolve() and work.is_relative_to(ROOT), "복구 시험 폴더 이탈")
        source = work / "input"
        source.mkdir()
        files = checkout(source)
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_") and
               k.upper() not in {"PYTHONPATH","PYTHONHOME","PYTHONSTARTUP"}}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, PYTHONUTF8="1",
                   PYTHONNOUSERSITE="1", PIP_NO_CACHE_DIR="1")

        def command(folder, *args, capture=False):
            need(folder.resolve().is_relative_to(work), "복구 시험 작업 위치 오류")
            r = subprocess.run(args, cwd=folder, env=env, check=True, timeout=900,
                               encoding="utf-8", errors="replace", stdout=subprocess.PIPE if capture else None)
            return r.stdout

        def git(folder, *args):
            return command(folder, "git", "-c", "core.autocrlf=false", *args)

        git(source, "init", "--quiet")
        git(source, "add", "--", ".")
        target = work / "clean"
        target.mkdir()
        git(source, "checkout-index", "--all", "--prefix=" + target.as_posix() + "/")
        # 체크아웃에서 누락된 파일과 의존성·모델 유입을 모두 거부한다.
        actual = {p.relative_to(target) for p in target.rglob("*") if p.is_file()}
        need(actual == files, "체크아웃 파일 불일치 " + str(actual ^ files))
        need(not (target/"runtime").exists() and not (target/"projects").exists(), "기존 설치나 작업 유입")
        git(target, "init", "--quiet")
        git(target, "add", "--", ".")
        print("검증할 공용 파일", len(files), flush=True)

        def python(*args, capture=False):
            return command(target, sys.executable, "-B", *args, capture=capture)

        python("-m","tools","check","--require-git")
        mode = []
        if offline:
            bundle(work/"packages")
            mode = ["--offline",str(work/"packages")]
        python("-m","tools","restore",*mode)
        info = json.loads(python("pipeline.py","doctor",capture=True))
        need(info["ready"] and info["appearance"]["ready"],"기본 실행과 외관 검사 복구 실패")
        python("pipeline.py","--version")
        python("-m","tools","sources")
        python("-m","unittest","discover","-s","tests")
        python("tests/sculpt_pivots.py")
        python("tests/gaze_smoke.py")
        python("tests/gaze_smoke.py","--face")
        python("-m","tools","scan","--models")
        print("독립 검증 통과",info["blender"],info["appearance"]["environment_id"][:12],flush=True)
    need(not work.exists(), "생성한 시험 사본 정리 실패")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",action="store_true",help="기존 설치의 원본 패키지만 사용")
    run(parser.parse_args().offline)
