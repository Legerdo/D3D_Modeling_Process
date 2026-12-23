"""신규 인계본의 격리 사본에서 변경과 누락을 확인한다. 원본과 실사용 작업은 편집하지 않는다."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from base_smoke import command, setup
from scripts.base import ROOT, safe, link, read, sha


def run(source):
    original = safe(ROOT, source.resolve(strict=True).relative_to(ROOT))
    assert not any(link(p) for p in original.rglob("*"))
    assert read(original, "plan.json")["appearance"] == 1
    approval = sha(original / "delivery.json")
    isolated = setup()
    assert (ROOT / "runtime/transient") in isolated.parents and isolated not in original.parents
    folder = isolated / "models" / original.name
    shutil.copytree(original, folder)
    delivery = read(folder, "delivery.json")
    name = read(folder, "plan.json")["name"]
    stage = safe(folder, delivery["exchange"]).parent
    evidence = stage / "appearance"
    job = folder.name
    # 새 렌더러가 없는 환경에서 이미 보존한 인계본을 검증할 수 있어야 한다.
    assert not (isolated / "runtime/appearance-engine").exists()
    good = command(isolated, "verify", job)
    assert json.loads(good)["published"]

    def attempt(key, edits, code, reason):
        original_bytes = {p: p.read_bytes() for p in edits}
        try:
            for p, new in edits.items():
                assert p.is_relative_to(isolated) and not link(p)
                p.write_bytes(new)
            env = dict(os.environ, PYTHONUTF8="1")
            result = subprocess.run(
                [sys.executable, "-B", str(isolated / "pipeline.py"), "verify", job],
                capture_output=True,
                cwd=isolated.parent,
                env=env,
                timeout=360,
            )
            report = (result.stdout + result.stderr).decode("utf-8", "replace")
            assert result.returncode == code and reason in report, (key, result.returncode, report[-600:])
            print(key, code, reason, flush=True)
        finally:
            for p, data in original_bytes.items():
                p.write_bytes(data)

    tests = [
        ("manifest", folder / "reference_manifest.json", 2, "reference_manifest.json"),
        ("plan", folder / "plan.json", 2, "plan.json"),
        ("appearance", folder / "appearance.json", 2, "appearance.json"),
        (
            "reference",
            folder / read(folder, "reference_manifest.json")["sources"][0]["path"],
            2,
            "reference.",
        ),
        ("lock", folder / "review_lock.json", 1, "잠금 변경"),
        ("source", folder / "source/assembly.py", 1, "제작 코드"),
        ("tool", isolated / "scripts/appearance/views.py", 1, "제작 코드"),
        ("glb", stage / "exchange/asset.glb", 1, "asset.glb"),
        ("view", evidence / "images/worn_045.png", 1, "worn_045.png"),
        ("environment", evidence / "environment.json", 1, "environment.json"),
        ("mapping", evidence / "mapping.npz", 1, "mapping.npz"),
        ("normal", evidence / "normals.json", 1, "normals.json"),
        ("metrics", evidence / "result.json", 1, "result.json"),
        ("board", stage / "inspection.html", 1, "inspection.html"),
        ("audit", stage / "audit.json", 1, "감사 기록"),
        ("review", stage / "review.json", 2, "승인 내용"),
        ("delivery", folder / (name + ".glb"), 2, name + ".glb"),
    ]
    for label, path, code, reason in tests:
        attempt(label, {path: path.read_bytes() + b" "}, code, reason)
    key = (evidence / "report.html").relative_to(folder).as_posix()
    doc = folder / "delivery.json"
    delivery["files"].pop(key)
    attempt("omit-proof", {doc: json.dumps(delivery).encode()}, 2, "인계 외관 근거 누락")
    delivery = read(folder, "delivery.json")
    path = folder / (name + ".glb")
    altered = path.read_bytes() + b"changed"
    delivery["files"][path.name] = hashlib.sha256(altered).hexdigest()
    attempt(
        "swapped-and-rehashed", {doc: json.dumps(delivery).encode(), path: altered}, 2, "심사한 파일과 인계본"
    )
    assert command(isolated, "verify", job) == good
    assert sha(original / "delivery.json") == approval
    print("정상·변경·복구 대조 완료", len(tests) + 2, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
