"""로컬에서 직접 신뢰한 검토 페이지의 링크·잘림·오류를 PC와 모바일 폭으로 확인한다."""

import json
from pathlib import Path
import shutil
import subprocess

from scripts.appearance import runtime
from scripts.base import ROOT, safe, need, next_folder


def check_page(file, ready, keys, capture):
    src = Path(file).resolve(strict=True)
    need(
        src.is_relative_to(ROOT) and src.is_file() and src.suffix.lower() == ".html",
        "현재 프로젝트에 있는 HTML만 지정하세요.",
    )
    node = shutil.which("node")
    need(node, "Node.js가 필요합니다.")
    out = next_folder(safe(ROOT, "projects/_checks/pages"), "run-") if capture else None
    engine, _ = runtime.selected()
    request = dict(
        engine=str(engine),
        browser=runtime.browser(),
        root=str(ROOT),
        file=str(src),
        dest=str(out) if out else None,
        sizes=[[1360, 900], [390, 844]],
        ready=ready,
        keys=keys,
    )
    run = subprocess.run(
        [node, str(Path(__file__).with_suffix(".mjs"))],
        cwd=ROOT,
        input=json.dumps(request).encode(),
        capture_output=True,
        timeout=210,
        env=runtime.clean_env(),
    )
    need(run.returncode == 0, "검토 화면 오류 " + run.stderr.decode("utf8", "replace")[-820:])
    rows = json.loads(run.stdout)
    return dict(
        passed=all(row["ok"] for row in rows),
        screens=rows,
        folder=out.relative_to(ROOT).as_posix() if out else None,
    )
