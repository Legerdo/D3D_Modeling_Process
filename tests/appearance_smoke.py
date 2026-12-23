"""원본 모델 없이 곡면·법선 분리, GLB 재수입, 기준 렌더러의 반복 촬영을 확인한다."""

from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment
from scripts.base import ROOT, next_folder, read, safe, write

environment.use_library()
import numpy as np
from PIL import Image
from scripts.appearance import contract, display, glb, run


def measure(home, name):
    source = home / ("control" if name == "repeat" else name)
    folder = home / name
    folder.mkdir(exist_ok=True)
    cfg = contract.defaults()
    cfg.update(size=320, face=dict(center_m=[0.0, 0.0, 1.0], span_m=0.27), face_parts=["Patch"])
    plan = dict(
        name=name,
        rig=False,
        wardrobe=False,
        views=[],
        kind="prop",
        stages=[dict(id="assembly", parts=[dict(id="Patch", group="Test")])],
    )
    r = run.run(source, plan, source / "candidate.blend", source / "asset.glb", folder, cfg)
    display.board(folder, None, plan)
    assert r["passed"] and r["expressions"] and r["orbit"] == 8, r
    print("RENDER", name, r["shots"], r["environment"][:12], flush=True)
    return r


def difference(home, a, b, frame):
    x, y = [
        np.asarray(Image.open(home / n / "appearance/images" / (frame + ".png")).convert("RGB"), int)
        for n in (a, b)
    ]
    d = abs(x - y)
    return dict(pixels=int(np.any(d, axis=2).sum()), peak=int(d.max()), mean=float(d.mean()))


def test(home):
    inputs = {v: glb.GLB(home / v / "asset.glb") for v in ("control", "normal", "position")}
    baseline = inputs["control"].parts["Patch"][0]
    custom = inputs["normal"].parts["Patch"][0]
    sculpt = inputs["position"].parts["Patch"][0]
    # 버텍스 순서나 분할까지 달라진 표본으로 단일 원인을 주장하지 않는다.
    assert np.array_equal(baseline.triangles, custom.triangles) and np.array_equal(baseline.xyz, custom.xyz)
    assert np.max(abs(baseline.xyz - sculpt.xyz)) > 0.001
    assert np.max(abs(baseline.normals - custom.normals)) > 0.001
    records = {name: measure(home, name) for name in (*inputs, "repeat")}
    assert len({q["environment"] for q in records.values()}) == 1
    ids = [q["id"] for q in read(home, "control/appearance/views.json")["shots"]]
    evidence = {
        n: {k: difference(home, "control", n, k) for k in ids} for n in ("repeat", "normal", "position")
    }
    write(home / "comparisons.json", evidence)
    assert evidence["normal"]["baseColor_0"]["pixels"] == 0
    assert evidence["normal"]["normal_0"]["pixels"] > 0
    assert evidence["position"]["geometry_45"]["pixels"] > 0
    print("REPEAT", max(v["peak"] for v in evidence["repeat"].values()))
    print("NORMAL", evidence["normal"]["normal_0"], flush=True)


if __name__ == "__main__":
    home = next_folder(safe(ROOT, "projects/_checks/appearance"), "coupon-")
    print(home, flush=True)
    subprocess.run(
        [
            environment.blender(),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "5",
            "--python-exit-code",
            "2",
            "-P",
            str(ROOT / "tests/appearance_patch.py"),
            "--",
            home.relative_to(ROOT).as_posix(),
        ],
        cwd=ROOT,
        check=True,
        timeout=180,
    )
    test(home)
