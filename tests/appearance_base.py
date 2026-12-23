"""독립 작업 루트에서 스타일을 지정하고 실제 소체를 두상 단계에 붙인다. 원화는 변형 전 한 장이다."""

import json
import subprocess
import sys

sys.dont_write_bytecode = True
from base_smoke import setup, silhouette, command
from scripts.base import read, write, sha, digest


def build(root, folder, module):
    text = f"from {module} import attach\n\ndef build(ctx):\n    attach(ctx, __file__, height_m=1.)\n\ndef pose(ctx, key):\n    pass\n"
    write(folder / "source/head.py", text, replace=True)
    return subprocess.run(
        [sys.executable, "-B", str(root / "pipeline.py"), "build", folder.name],
        cwd=root.parent,
        encoding="utf8",
        errors="replace",
        capture_output=True,
        timeout=300,
    )


def main():
    root = setup()
    png = silhouette(root)
    name = "ShapeFixture"
    job = json.loads(
        command(root, "init", name, str(png), "--kind", "character", "--no-rig", "--style", "anime")
    )
    folder = root / job["job"]
    cfg = read(folder, "appearance.json")
    assert cfg["style"] == "anime"
    cfg["fit"]["measures"] = {"shoulder-dist": 0.12}
    cfg["fit"]["contours"] = [
        dict(center_m=[0.025, -0.08, 0.89], radius_m=[0.025, 0.028, 0.023], offset_mm=[0, -0.35, 0])
    ]
    cfg["fit"]["normal_zones"] = [
        dict(center_m=[0.025, -0.08, 0.89], radius_m=[0.019, 0.019, 0.015], mix=0.65, iterations=2)
    ]
    write(folder / "appearance.json", cfg, replace=True)
    command(
        root,
        "base",
        folder.name,
        "human_child",
        "--reason",
        "동일한 위상에서 스타일 변위의 적용 순서를 확인한다.",
    )
    plan = read(folder, "plan.json")
    plan["candidates"].update(face=False, reason="스타일 경로 미적용과 적용을 분리 검증하는 단일 투영 시편")
    plan.update(
        scope="한 장짜리 기준 소체 투영",
        scale_note="원본 400픽셀을 1미터로 등록",
        sources_note="독립 GLB 전경",
        primary="front",
        wardrobe=False,
        wardrobe_note="의상 가림이 없는 형상 시편",
    )
    plan["views"] = [
        dict(
            id="front",
            image=1,
            crop=[0, 0, 512, 512],
            direction="front",
            pose="rest",
            camera=dict(yaw=0, elevation=0, span_m=1.28, distance_m=None, target_m=[0, 0, 0.5]),
            show=[],
            hide=[],
            restore=[],
            note="고정한 원본 투영과 변형 외곽의 차이",
            mask={"mode": "alpha"},
            landmarks=[],
        )
    ]
    for stage in plan["stages"]:
        stage["views"] = ["front"]
    plan["stages"][0]["parts"] = [dict(id="BodyBase", group="Anatomy", role="공통 위상의 본체")]
    plan["quality"].update(
        author="시편 제작자",
        audit_mode="recheck",
        audit_note="공정 검증 전용, 작품 승인에 쓰지 않는다.",
        sources=[dict(image=1, role="structure", use="정면 외곽", exclude="실제 재질")],
        alignment_note="다른 자료가 없어 정면만 대조",
        surface_note="연속 메시",
        fit_note="부품 없음",
        details=[
            dict(
                id="crown",
                view="front",
                stage="head",
                focus="두상 폭",
                box=[176, 40, 160, 90],
                spans=[dict(id="Width", axis="x", offsets=[40, 50], max_error_px=3)],
            )
        ],
    )
    write(folder / "plan.json", plan, replace=True)
    command(root, "prepare", folder.name)
    command(root, "lock", folder.name, "--observed", "변형 전 투영의 정면 마스크를 고정하는 시험")
    omission = build(root, folder, "scripts.bases.fit")
    stages = folder / "validation/stages/head"
    log = (stages / "r0001/proportions.log").read_text("utf8", errors="replace")
    assert omission.returncode == 2 and "shape.attach" in log, (omission.stderr, log[-400:])
    run = build(root, folder, "scripts.appearance.shape")
    assert run.returncode in (0, 1), (run.stderr, run.stdout)
    d = stages / "r0002"
    preflight = read(d, "proportions.json")
    assert preflight["profile"] == digest([cfg["style"], cfg["fit"]])
    assert abs(preflight["height_m"] - 1.0) < 1.0e-5 and preflight["style"] == "anime"
    for key in ("proportions.json", "proportions.html"):
        assert read(d, "capture.json")["files"][key] == sha(d / key)
    assert not (d / "review.json").exists() and "proportions" in read(d, "review.draft.json")["checks"]
    print(
        "스타일 적용·미적용 구분",
        preflight["style"],
        "키",
        preflight["height_m"],
        "자동 측정",
        read(d, "measured.json")["passed"],
        "시각 승인 전",
    )


if __name__ == "__main__":
    main()
