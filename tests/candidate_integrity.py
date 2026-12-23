"""검토한 시험 인계본에서 실제 좌표와 근거 변경·재해시를 시험한다. 새 사본만 편집한다."""

from pathlib import Path
from hashlib import sha256
import argparse
import json
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from base_smoke import command, setup
from scripts.base import ROOT, safe, read, link, sha
from scripts.appearance.glb import GLB
import numpy as np


def verify_sample(folder, registry, d, choice):
    """별도 세부 조형을 하지 않은 작은 두 기술 시편만 위치를 직접 대조한다."""
    path = folder / (read(folder, "plan.json")["name"] + ".glb")
    asset = GLB(path)
    assert asset.sha == sha(folder / read(folder, "delivery.json")["exchange"] / "asset.glb")
    xyz, _ = asset.surface(registry["object"])
    assert len(xyz) < 2000
    observed = xyz[:, [0, 2, 1]] * [1.0, -1.0, 1.0]
    with np.load(d / "surfaces.npz", allow_pickle=False) as archive:
        protected = archive["gain"] == 0
        for k in read(d, "samples.json")["cards"]:
            np.testing.assert_array_equal(archive[k][protected], archive["cand_01"][protected])
        matrix = archive["matrix"]

        def gap(k):
            predicted = archive[k] @ matrix[:3, :3].T + matrix[:3, 3]
            distances = np.linalg.norm(observed[None, :, :] - predicted[:, None, :], axis=2)
            return float(max(distances.min(0).max(), distances.min(1).max())) * 1000

        selected, original = gap(choice), gap("cand_01")
        print("보호점", int(protected.sum()), "선발본과 차이(mm)", selected, "원형과 차이(mm)", original)
        assert selected < 0.001 and original > 0.01


def exercise(job_path, part):
    source = safe(ROOT, job_path.resolve(strict=True).relative_to(ROOT))
    assert (ROOT / "projects/_checks") in source.parents
    assert source.parent.name == "models" or (
        source.parents[1].name == "projects"
        or (source.parent.name == "work" and source.parents[2].name == "models")
    )
    assert not any(link(p) for p in source.rglob("*"))
    # 국소 변형의 재측정도 작업 ID에 묶인다. 다른 루트에 같은 이름으로 복제한다.
    origin = setup()
    target = safe(origin, "models/" + source.name)
    shutil.copytree(source, target)
    assert json.loads(command(origin, "verify", target.name))["published"]
    path = safe(target, "candidates/" + part)
    registry = read(path, "registry.json")
    row = registry["rounds"][-1]
    d = safe(path, row["round"])
    last = d / f"decision-{len(row['decisions']):04d}.json"
    verify_sample(target, registry, d, read(d, last.name)["id"])
    cases = []

    def fail(label, edits, reason):
        backup = {p: p.read_bytes() for p in edits}
        try:
            for p, data in edits.items():
                assert p.is_relative_to(target) and not link(p)
                p.write_bytes(data)
            result = subprocess.run(
                [sys.executable, "-B", str(origin / "pipeline.py"), "verify", target.name],
                cwd=origin.parent,
                capture_output=True,
                timeout=180,
                env=dict(os.environ, PYTHONUTF8="1"),
            )
            report = (result.stdout + result.stderr).decode("utf8", "replace")
            assert result.returncode in (1, 2) and reason in report, (label, result.returncode, report[-600:])
            cases.append(label)
        finally:
            for p, data in backup.items():
                p.write_bytes(data)

    for key in (
        "request.json",
        "V01/clay_45.png",
        "samples.json",
        "surfaces.npz",
        "alignment.json",
        "inspection.html",
        "comparison.html",
        "observation.json",
    ):
        p = d / key
        fail(key, {p: p.read_bytes() + b" "}, "등록 뒤 변경")
    fail("decision", {last: last.read_bytes() + b" "}, "후보 판정 변경")
    changed = last.read_bytes() + b" "
    row["decisions"][-1] = sha256(changed).hexdigest()
    fail("decision-rehash", {last: changed, path / "registry.json": json.dumps(registry).encode()}, "새 촬영")
    fail("seal", {d / "seal.json": (d / "seal.json").read_bytes() + b" "}, "후보 근거 목록 변경")
    assert json.loads(command(origin, "verify", target.name))["published"]
    print("변경 거부 및 복원 확인", len(cases), ", ".join(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job", type=Path)
    parser.add_argument("part")
    args = parser.parse_args()
    exercise(args.job, args.part)
