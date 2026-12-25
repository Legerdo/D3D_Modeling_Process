"""다른 경로에서 실제 CLI를 호출해 정적 두상 단계와 5개 가동 소체 변형을 검증한다. 승인·게시하지 않는다."""
import atexit
from tempfile import TemporaryDirectory
from pathlib import Path
import json
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment
from scripts.base import ROOT, next_folder, read, safe, sha, write
from scripts.bases.library import catalog
environment.use_library()
from PIL import Image, ImageDraw
import numpy as np


def command(root, *args, expected=0):
    p = subprocess.run([sys.executable, "-B", str(root / "pipeline.py"), *args],
                       cwd=root.parent, encoding="utf8", errors="replace", capture_output=True)
    if p.returncode != expected:
        raise AssertionError((args, p.returncode, p.stdout[-800:], p.stderr[-1800:]))
    return p.stdout


def setup(*, keep=False):
    if keep:
        out = next_folder(safe(ROOT, "projects/_checks/bases"), "smoke-")
    else:
        scratch = safe(ROOT, "runtime/transient")
        scratch.mkdir(exist_ok=True, parents=True)
        sandbox = TemporaryDirectory(dir=scratch, prefix="smoke-")
        atexit.register(sandbox.cleanup)
        out = safe(ROOT, Path(sandbox.name).relative_to(ROOT))
    root = out / "독립 소체 시험"
    root.mkdir()
    for name in ("scripts", "templates", "bases", "tools"):
        shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("pipeline.py", "requirements.txt"):
        shutil.copyfile(ROOT / name, root / name)
    lib = environment.library()
    if (lib / "selected.json").is_file():
        target = root / lib.relative_to(ROOT)
        name = read(lib, "selected.json")["folder"]
        shutil.copytree(lib / name, target / name)
        shutil.copyfile(lib / "selected.json", target / "selected.json")
    shutil.copyfile(ROOT / "tests/base_smoke_blender.py", root / "smoke.py")
    print("시험 폴더", root.relative_to(ROOT), flush=True)
    return root


def silhouette(root):
    # 독립적으로 내보낸 GLB의 정점과 삼각형으로 투영한다. 비교용 회귀 시험 자료다.
    raw = (root / "bases/human_child/base.glb").read_bytes()
    length = int.from_bytes(raw[12:16], "little")
    g = json.loads(raw[20:20+length])
    buf = raw[28+length:]

    def array(index):
        a = g["accessors"][index]
        v = g["bufferViews"][a["bufferView"]]
        assert "byteStride" not in v
        dtype = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
        return np.frombuffer(buf, dtype=dtype, offset=v.get("byteOffset", 0) + a.get("byteOffset", 0),
                             count=a["count"] * (3 if a["type"] == "VEC3" else 1)).reshape(-1, 3)

    image = Image.new("RGBA", (512, 512))
    draw = ImageDraw.Draw(image)
    height = next(e["height_m"] for e in catalog() if e["id"] == "human_child")
    for primitive in g["meshes"][0]["primitives"]:
        xy = array(primitive["attributes"]["POSITION"])[:, :2] / height
        xy = np.floor(xy * [400, -400] + [256, 456]).astype(int)
        for tri in xy[array(primitive["indices"])]:
            draw.polygon(tuple(tri.ravel().tolist()), fill="#7598b2")
    path = root.parent / "projection.png"
    image.save(path)
    return path


def new_job(root, path, key, rig):
    result = command(root, "init", key, str(path), "--kind", "character", "--rig" if rig else "--no-rig")
    folder = root / json.loads(result)["job"]
    command(root, "base", folder.name, key, "--reason", "회귀 시험용 동일 위상·비율 변경 확인")
    return folder


def static_job(root, path, *, compare_face=False):
    folder = new_job(root, path, "human_child", False)
    name = folder.name
    plan = read(folder, "plan.json")
    assert plan["candidates"]["face"] is True
    if not compare_face:
        plan["candidates"].update(face=False, reason="소체 잠금과 재개방만 시험하는 단일 투영 시편")
    plan.update(scope="기술 검증용 단일 투영", scale_note="키 1m의 축소 시험",
                sources_note="GLB 독립 투영", primary="front", wardrobe=False, wardrobe_note="표면만 검사")
    plan["views"] = [dict(id="front", image=1, crop=[0, 0, 512, 512], direction="front", pose="rest",
                          camera=dict(yaw=0, elevation=0, span_m=1.28, distance_m=None, target_m=[0, 0, .5]),
                          show=[], hide=[], restore=[], note="형상 투영", mask={"mode": "alpha"}, landmarks=[])]
    for stage in plan["stages"]:
        stage["views"] = ["front"]
    plan["stages"][0]["parts"] = [dict(id="BodyBase", group="Model", role="연속 본체")]
    plan["quality"].update(author="회귀 시험", audit_mode="recheck", audit_note="자동 승인을 하지 않는 시험",
                           sources=[dict(image=1, role="structure", use="본체 외곽", exclude="재질")],
                           alignment_note="단일 투영", surface_note="고정 시험", fit_note="부착물 없음",
                           details=[dict(id="Crown", view="front", stage="head", focus="두상 폭",
                                         box=[176, 40, 160, 90],
                                         spans=[dict(id="Width", axis="x", offsets=[40, 50], max_error_px=3)])])
    write(folder / "plan.json", plan, replace=True)
    command(root, "prepare", name)
    command(root, "reference", name, "Source", "--url", "https://static.makehumancommunity.org/mpfb/",
            "--license", "CC0", "--observed", "연령별 소체", "--use", "구조", "--exclude", "재질")
    locked = ("lock", name, "--observed", "자동 시험용 투영의 전경 고정")
    command(root, *locked, expected=2)
    command(root, "prepare", name)
    command(root, *locked)
    command(root, "base", name, "hero_male", "--reason", "잠금 뒤 변경 시도", expected=2)
    write(folder / "source/head.py", "from scripts.bases.fit import attach\n\ndef build(ctx):\n"
          "    attach(ctx, __file__, height_m=1.0)\n\ndef pose(ctx,key):\n    pass\n", replace=True)
    return folder


def static(root, path):
    folder = static_job(root, path)
    name = folder.name
    command(root, "build", name)
    stage = folder / "validation/stages/head/r0001"
    record = read(stage, "capture.json")
    assert record["files"]["attachment.json"] == sha(stage / "attachment.json")
    assert read(stage, "measured.json")["passed"]
    assert not (stage / "review.json").exists()
    command(root, "status", name, expected=1)
    (folder / "reference/d3d-topology/base.blend").write_bytes(b"damaged test copy")
    command(root, "status", name, expected=2)
    print("정적 촬영·잠금·변경 감지 통과", flush=True)


def main():
    root = setup()
    assert json.loads(command(root, "doctor"))["ready"]
    path = silhouette(root)
    static(root, path)
    jobs = [new_job(root, path, e["id"], True).name for e in catalog()]
    path = root.parent / "fit.log"
    with path.open("xb") as log:
        result = subprocess.run([environment.blender(), "-b", "--factory-startup", "--disable-autoexec",
                        "--python-exit-code", "1", "-P", str(root / "smoke.py"), "--", *jobs],
                       cwd=root.parent, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise AssertionError(path.read_text("utf8", errors="replace")[-1800:])
    print("가동 소체 5종 변형·재개방·교환 시험 통과")


if __name__ == "__main__":
    main()
