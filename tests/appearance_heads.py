"""팀의 공용 CC0 망을 실제 GLB로 내보내 얼굴만 비교한다. 캐릭터 납품·작품 판정에 사용하지 않는다."""

from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.base import ROOT, read, sha, digest, need, safe, next_folder, write

STYLES = {"anime": "애니메이션", "semi_real": "반실사", "realistic": "실사 기준"}
SHOTS = {
    "face_worn_045": "45°",
    "face_worn_000": "정면",
    "face_worn_315": "−45°",
    "face_worn_090": "측면",
    "blink_100_pbr": "눈 감김",
    "smile_100_pbr": "미소",
    "open_100_pbr": "개구",
    "mixed": "표정 혼합",
    "geometry_45": "기하 법선",
}


def export_samples(home):
    import bpy
    from scripts.appearance import shape, contract

    need(bpy.app.background and not bpy.data.filepath, "별도 빈 Blender에서만 실행")
    for style in STYLES:
        d = home / style
        d.mkdir()
        bpy.ops.wm.open_mainfile(
            filepath=str(ROOT / "bases/human_female/base.blend"), use_scripts=False, load_ui=False
        )
        obj = bpy.data.objects["Base"]
        rig = bpy.data.objects["RIG"]
        cfg = contract.defaults()
        cfg["style"] = style
        values = shape.apply(obj, rig, cfg)
        write(d / "fit.json", values)
        obj["d3d_part"] = "Base"
        # 모든 샘플에 같은 단색 점토와 조명을 사용한다. 표정·눈·재질의 완성본이 아니다.
        mat = bpy.data.materials.new("Grey")
        if mat.node_tree is None:
            mat.use_nodes = True
        shader = mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (0.49, 0.51, 0.54, 1.0)
        shader.inputs["Roughness"].default_value = 0.74
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        rig.select_set(True)
        obj.select_set(True)
        bpy.ops.wm.save_as_mainfile(filepath=str(d / "candidate.blend"))
        done = bpy.ops.export_scene.gltf(
            filepath=str(d / "asset.glb"),
            use_selection=True,
            export_format="GLB",
            export_skins=True,
            export_extras=True,
            export_normals=True,
            export_morph=True,
            export_morph_normal=True,
            export_yup=True,
            export_apply=False,
            export_animations=False,
        )
        need("FINISHED" in done, "시편 내보내기 실패")


def sample(d, frame):
    from scripts.appearance import glb, views, contract, runtime, run, motion

    model = glb.GLB(d / "asset.glb")
    cfg = contract.defaults()
    cfg["style"] = d.name
    cfg["size"] = 384
    cfg["face"] = frame
    e = model.nodes[model.parts["Base"][0].node]["extras"]
    assert e["d3d_style"] == d.name and e["d3d_shape"] == digest([cfg["style"], cfg["fit"]])
    assert set(model.parts["Base"][0].targets) >= {"Blink_L", "Blink_R", "JawOpen", "Smile"}
    meta = model.report(cfg)
    write(d / "asset.json", meta)
    params = dict(
        asset=model.sha,
        native=sha(d / "candidate.blend"),
        config=cfg,
        joints={},
        cloth={},
        normal_parts=["Base"],
        tracked=["Base"],
        unbounded_exceptions=[],
    )
    run.probe(d / "candidate.blend", model, d, params)
    stats = read(d, "normals.json")
    for mode in ("native", "glb"):
        assert max(v["position_max_mm"] for v in stats[mode]["Base"].values()) < 0.05
    plan = dict(
        name="Profile",
        kind="character",
        wardrobe=False,
        views=[],
        stages=[
            dict(id="head", parts=[dict(id="Base", group="Anatomy")]),
            *[dict(id=k, parts=[]) for k in ("body", "hair", "clothes", "assembly")],
        ],
    )
    shots = views.shots(plan, cfg, meta, model)[1]
    shots = [s for s in shots if s["id"] in SHOTS]
    assert len(shots) == len(SHOTS)
    out = d / "shots"
    out.mkdir()
    info = runtime.invoke(
        dict(
            action="capture",
            asset=str(model.path),
            hash=model.sha,
            dest=str(out),
            size=cfg["size"],
            shots=shots,
            verify_accessors=list(meta["decoded"]),
        )
    )
    assert not info["validation"]["issues"]["numErrors"] and info["decoded"] == meta["decoded"]
    write(d / "environment.json", info["environment"])
    write(d / "validator.json", info["validation"])
    for shot, render in zip(shots, info["frames"], strict=True):
        assert render["id"] == shot["id"] and render["visible"] == shot["nodes"]
        img = out / (shot["id"] + ".png")
        assert sha(img) == render["sha256"] and not views.check_pixels(img, 384)["empty"]
        shot.update(render)
        if shot["category"] == "expression":
            assert motion.sample(model, shot)["matched"]
    write(d / "shots.json", shots)
    print(d.name, len(shots), len(info["decoded"]), flush=True)
    return info["environment_id"]


def main():
    from scripts import environment

    environment.use_library()
    from scripts.appearance import display, glb

    home = next_folder(safe(ROOT, "projects/_checks/appearance"), "heads-")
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
            str(Path(__file__).resolve()),
            "--",
            home.relative_to(ROOT).as_posix(),
        ],
        cwd=ROOT,
        check=True,
        timeout=360,
    )
    reference = glb.GLB(home / "realistic/asset.glb")
    height = reference.parts["Base"][0].xyz[:, 1].max()
    frame = dict(center_m=[0.0, -0.025, float(height) - 0.111], span_m=0.294)
    runs = {k: sample(home / k, frame) for k in STYLES}
    assert len(set(runs.values())) == 1
    screen = [
        display.top("같은 머리 망에서 본 세 가지 시작 형태", "D3D　 /　 공용 소체 시험"),
        "<p>성인형 기준 소체에 같은 배율과 조명을 적용했습니다. 눈과 모발, 피부 재질을 붙이기 전의 기술 시편입니다. 표정·법선과 턱의 움직임을 대조하세요.</p>",
    ]
    for label, title in SHOTS.items():
        screen.append("<section><h2>" + title + '</h2><div class="tiles">')
        for style, caption in STYLES.items():
            screen.append(display.figure(style + "/shots/" + label + ".png", caption))
        screen.append("</div></section>")
    screen.append("</main></body></html>")
    write(home / "comparison.html", "".join(screen))
    print(home / "comparison.html", flush=True)


if __name__ == "__main__":
    if "--" in sys.argv:
        export_samples(safe(ROOT, sys.argv[sys.argv.index("--") + 1]))
    else:
        main()
