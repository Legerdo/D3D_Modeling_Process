"""base_smoke.py의 독립 복사본에서만 쓰는 Blender 단위 시험."""
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scripts.base import ROOT, job, hashes, read, write
from scripts.blender.assembly import Assembly
from scripts.bases.fit import attach, check, mapping, bind_layer
from scripts.bases.library import SELECTED, SURFACE, passed
from scripts.bases.probe import audit, open_body, world


def layer_motion(plan, dest):
    body, rig = open_body(dest / "base.blend")
    plan["stages"][0]["parts"].append(dict(id="Patch", group="Kit", role="소매 부착 시험"))
    ctx = Assembly(plan, "head", existing=True)
    bone = rig.data.bones["lowerarm_l"]
    target = bone.head_local.lerp(bone.tail_local, .45)
    verts = body.data.vertices
    tri = min(body.data.loop_triangles, key=lambda t: (t.center - target).length)
    indices = list(tri.vertices)
    # 소매 패치의 네 번째 정점은 본체 정점과 일치하지 않아 삼각형 안에서 보간해야 한다.
    pos = [verts[i].co.copy() for i in indices]
    pos.append(sum(pos, Vector()) / 3)
    patch = ctx.mesh("Patch", [v + tri.normal * .001 for v in pos],
                     [(0, 1, 3), (1, 2, 3), (2, 0, 3)], "#c69015")
    for gap, bones, message in [(.00001, None, "거리"), (.004, ["calf_l"], "다른 부위")]:
        try:
            bind_layer(ctx, "Patch", max_gap_m=gap, allowed_bones=bones)
        except ValueError as exc:
            assert message in str(exc)
        else:
            raise AssertionError("잘못된 부착을 허용함")
        assert not patch.modifiers and not patch.vertex_groups
    transfer = bind_layer(ctx, "Patch", max_gap_m=.004, allowed_bones=["upperarm_l", "lowerarm_l", "hand_l"])
    assert transfer["vertices"] == 4
    rest = world(patch)
    ctx.rotate("lowerarm_l", (35, 0, 0))
    moved = world(patch)
    assert np.max(np.linalg.norm(rest - moved, axis=1)) > .01
    assert np.linalg.norm(moved[-1] - world(body)[indices].mean(0)) < .003
    print("부착 시험", transfer)


def exercise(folder):
    original, bones = open_body(folder / SURFACE)
    positions = world(original)
    height = np.ptp(positions[:, 2])
    upper = positions[:, 2] > positions[:, 2].min() + .91 * height
    source_width = np.ptp(positions[upper, 0])
    source_tip = bones.data.bones["hand_l"].tail_local.copy()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    chosen = read(folder, SELECTED)
    key = chosen["model"]["id"]
    # 조형 함수 단위 시험은 카메라·승인이 없는 두 파일의 해시만 모의한다.
    write(folder / "review_lock.json", {"test_only": True, "inputs":
          hashes(folder, [folder / SELECTED, folder / SURFACE])})
    plan = read(folder, "plan.json")
    plan["stages"][0]["parts"] = [dict(id="BodyBase", group="Model", role="연속 표면")]
    ctx = Assembly(plan, "head")
    steps = ((0, 0, 1, 1), (.46, .45, 1.015, 1), (.82, .82, 1, 1), (.91, .91, .94, .97), (1, 1, .94, .97))
    obj = attach(ctx, folder / "source/head.py", height_m=1.45, sections=steps)
    assert abs(obj.dimensions.z - 1.45) < 1e-5 and obj.parent is ctx.rig
    check(obj, chosen, ctx.rig)
    assert not bpy.data.libraries
    actual = world(obj)
    assert abs(np.ptp(actual[upper, 0]) * height / (source_width * 1.45) - .94) < .0001
    expected = mapping(float(positions[:, 2].min()), float(height), 1.45, steps, None)([source_tip])[0]
    assert np.linalg.norm(np.asarray(ctx.rig.data.bones["hand_l"].tail_local) - expected) < 1e-5
    # 폭이 정상이어도 높이가 역전·붕괴하는 입력은 차단한다.
    try:
        mapping(0, 1, 1, [(0, 0, 1, 1), (1, 0, 1, 1)], None)
    except ValueError:
        pass
    else:
        raise AssertionError("평탄화 단면을 허용함")
    dest = ROOT / "results" / key
    dest.mkdir(parents=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(dest / "base.blend"), compress=True)
    bpy.ops.export_scene.gltf(filepath=str(dest / "base.glb"), export_format="GLB", export_animations=False,
                              export_influence_nb=4, export_skins=True, export_morph=True)
    report = audit(dest)
    write(dest / "probe.json", report)
    assert report["native"]["topology"] == chosen["model"]["topology"]
    assert passed(report), (key, report["section_warnings"], report["native"]["crossings"],
                            report["glb"]["crossings"])
    layer_motion(plan, dest)
    print(key, report["native"]["height_m"], report["max_drift_mm"])


if __name__ == "__main__":
    assert ROOT.name == "독립 소체 시험" and ROOT.parent.name.startswith("smoke-")
    for arg in sys.argv[sys.argv.index("--") + 1:]:
        exercise(job(arg))
