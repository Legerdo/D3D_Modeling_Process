"""기존 Blender 프로세스에 접속하지 않고 표준 입력으로 작업 설정만 전달한다."""

import json
import os
import subprocess

from scripts import environment
from scripts.base import ROOT, need, safe, read, sha


def invoke(**request):
    exe = environment.blender()
    need(exe, "Blender 경로를 확인하세요.")
    worker = safe(ROOT, "tools/review/blender.py", file=True)
    cmd = [
        exe,
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "4",
        "--python-exit-code",
        "2",
        "-P",
        str(worker),
    ]
    env = {
        k: v for k, v in os.environ.items() if k.upper() not in {"PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"}
    }
    result = subprocess.run(
        cmd,
        input=json.dumps(request, ensure_ascii=True, allow_nan=False).encode(),
        cwd=ROOT,
        env=env,
        capture_output=True,
        timeout=720,
    )
    text = result.stdout.decode("utf8", "replace")
    rows = [v for v in text.splitlines() if v.startswith("D3D_RESULT=")]
    need(
        result.returncode == 0 and len(rows) == 1,
        "Blender 진단 중단 " + (text + "\n" + result.stderr.decode("utf8", "replace"))[-1100:],
    )
    return json.loads(rows[0].split("=", 1)[1])


def cage(job, part, include_map):
    from .assets import delivery

    folder, plan, _, glb = delivery(job)
    meta = read(folder, "delivery.json")
    blend = safe(folder, plan["name"] + ".blend", file=True)
    need(sha(blend) == meta["files"][blend.name], "Blender 인계 파일 변경")
    aliases = {}
    for name in ("clothing.json", "joints.json"):
        if safe(folder, name).is_file():
            need(
                read(folder, "review_lock.json")["inputs"].get(name) == sha(folder / name), "잠금 뒤 설정 변경"
            )
            aliases.update(read(folder, name).get("aliases", {}))
    return invoke(
        command="cage", glb=str(glb), blend=str(blend), part=part, include_map=include_map, aliases=aliases
    )
