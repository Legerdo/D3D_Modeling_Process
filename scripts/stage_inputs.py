"""신규 작업의 조립 전용 수치 입력. 정해진 경로 밖의 파일은 계속 모든 단계가 공유한다."""
import os
from pathlib import Path
import sys

from .base import digest, need, safe

DIRECTORY = "assembly_data"


def includes(folder, plan, path, stage):
    if "handoff" not in plan or path.relative_to(folder/"source").parts[0] != DIRECTORY:
        return True
    need(path.suffix.lower() in (".json", ".npz") and path.parent == folder/"source"/DIRECTORY,
         "조립 전용 자료는 source/assembly_data/ 바로 아래의 JSON 또는 NPZ만 허용합니다.")
    safe(folder, path.relative_to(folder), file=True)
    return stage == "assembly"


def selection_key(source):
    # 재사용은 전체 입력과 도구가 일치할 때만 허용한다. 단면이나 정점만 같아서는 부족하다.
    return digest(source)


def observe(folder, plan):
    """배경 작업에서 조형 코드가 조립 전용 자료를 일찍 열면 잘못된 의존 선언을 보고한다."""
    if "handoff" not in plan:
        return lambda stage: None
    directory = safe(folder, "source/"+DIRECTORY).resolve()
    current = [None]

    def check(event, args):
        if current[0] in (None, "assembly") or event not in ("open", "os.listdir", "os.scandir"):
            return
        if not args or not isinstance(args[0], (str, bytes)):
            return
        raw = os.fsdecode(args[0])
        if DIRECTORY in raw.casefold() and Path(raw).resolve().is_relative_to(directory):
            raise ValueError(current[0]+" 단계에서 조립 전용 자료를 읽었습니다. 공통 입력은 source/로 옮기세요.")

    def begin(stage):
        current[0] = stage

    sys.addaudithook(check)
    return begin
