"""보존된 히토리 시편만 검사한다. 모든 비교는 새 Blender 프로세스의 메모리에서 끝난다."""

import os
import subprocess

from scripts.base import ROOT, need, read, sha
from scripts.environment import blender

DATA = ROOT / "bases" / "studies" / "hitori_head"


def coordinates(points):
    import numpy as np

    values = np.empty((len(points), 3), dtype="f4")
    points.foreach_get("co", values.ravel())
    return values


def snapshot(objects):
    """면의 순서와 중립 좌표, 표정마다 실제 위치를 보존한다."""
    import numpy as np

    result = {}
    for name, obj in objects.items():
        mesh = obj.data
        loops = np.empty(len(mesh.loops), dtype="i4")
        starts = np.empty(len(mesh.polygons), dtype="i4")
        mesh.loops.foreach_get("vertex_index", loops)
        mesh.polygons.foreach_get("loop_start", starts)
        result[name, "faces"] = (loops.tobytes(), starts.tobytes())
        result[name, "rest"] = coordinates(mesh.vertices)
        if mesh.shape_keys:
            for key in mesh.shape_keys.key_blocks[1:]:
                result[name, "key", key.name] = coordinates(key.data)
    return result


def clip(asset, rig, objects, scene):
    """BLEND와 GLB의 머리·두 눈과 모든 표정 키를 같은 시간에 읽는다."""
    import numpy as np

    from scripts.appearance.motion import state

    fps = scene.render.fps / scene.render.fps_base
    need((scene.frame_start, scene.frame_end, fps) == (0, 408, 24), "연구 시연 범위가 달라졌습니다.")
    clips = asset.doc.get("animations", [])
    need(len(clips) == 1 and len(clips[0]["channels"]) == 20, "시연 채널을 확인하세요.")
    joints = {asset.nodes[i]["name"]: i for i in asset.doc["skins"][0]["joints"]}
    need(set(joints) == set(rig.pose.bones.keys()) == {"head", "Gaze_L", "Gaze_R"}, "연구 뼈대 불일치")
    tracks = {}
    for name, obj in objects.items():
        piece = asset.parts[name][0]
        keys = obj.data.shape_keys
        names = [k.name for k in keys.key_blocks[1:]] if keys else []
        need(names == list(piece.targets), name + " 표정 키 불일치")
        if names:
            tracks[str(piece.node)] = [keys.key_blocks[k] for k in names]
    need(sum(map(len, tracks.values())) == 125, "시편의 표정 키가 누락됐습니다.")
    # 블렌더의 Z 위, -Y 앞을 glTF의 Y 위, Z 앞으로 바꾼 뒤 기준 자세 대비 변환을 대조한다.
    convert = np.eye(4)[[0, 2, 1, 3]]
    convert[2] *= -1
    matrix_error = key_error = 0.0
    for frame in range(409):
        scene.frame_set(frame)
        matrices, weights = state(asset, {"animation": 0, "seconds": frame / fps})
        for name, idx in joints.items():
            bone = rig.pose.bones[name]
            pose = np.array(rig.matrix_world @ bone.matrix)
            rest = np.array(rig.matrix_world @ bone.bone.matrix_local)
            native = convert @ pose @ np.linalg.inv(rest) @ convert.T
            exported = matrices[idx] @ np.linalg.inv(asset.matrices[idx])
            matrix_error = max(matrix_error, float(np.abs(native - exported).max()))
        for node, keys in tracks.items():
            key_error = max(
                key_error, max(abs(k.value - w) for k, w in zip(keys, weights[node], strict=True))
            )
    print(
        f"409 frames, 3 bones, 125 targets. Matrix delta {matrix_error:.8g}, weight delta {key_error:.8g}"
    )
    need(max(key_error, matrix_error) <= 1.0e-5, "시편의 본 또는 표정 재생 불일치")


def verify():
    import bpy
    import numpy as np

    from scripts.appearance.glb import GLB

    from .head import reconstruct

    need(bpy.app.background, "독립 배경 프로세스에서만 재현합니다.")
    recipe = read(DATA, "recipe.json")
    for filename, key in [
        ("ears.npz", "ear_data_sha256"),
        ("base-face.blend", "source_sha256"),
        ("Hitori_Head.glb", "head_glb_sha256"),
    ]:
        need(sha(DATA / filename) == recipe[key], "연구 자료 지문 불일치 " + filename)
    asset = GLB(DATA / "Hitori_Head.glb")
    bpy.ops.wm.open_mainfile(filepath=str(DATA / "base-face.blend"), load_ui=False, use_scripts=False)
    need(
        not (bpy.data.images or bpy.data.texts or bpy.data.libraries or bpy.utils.blend_paths()),
        "시편에 이미지, 스크립트 또는 외부 참조가 있습니다.",
    )
    objects = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
    need(
        set(objects) == set(asset.parts) and len(objects) == 16 and len(bpy.data.objects) == 17,
        "편집본과 교환본의 두상 구성 불일치",
    )
    clip(asset, bpy.data.objects["RIG"], objects, bpy.context.scene)
    expected = snapshot(objects)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    rebuilt = snapshot(reconstruct(DATA, recipe).objects)
    need(set(rebuilt) == set(expected), "두상 부품이나 키가 누락됐습니다.")
    different = {}
    for key, before in expected.items():
        after = rebuilt[key]
        if key[1] == "faces":
            need(before == after, key[0] + " 면 순서 불일치")
        elif key[1] == "rest":
            need(np.array_equal(before, after), key[0] + " 중립 좌표 불일치")
        elif not np.array_equal(before, after):
            need(before.shape == after.shape, key[0] + " 표정 정점 수 불일치")
            error_mm = float(np.linalg.norm(before.astype(float) - after, axis=1).max()) * 1000
            different[key] = error_mm
            # 사용자가 확인한 연구본과 입술 보정 순서를 바꾼 재현본 사이의 두 키만 허용한다.
            need(
                key[0] == "Porcelain" and key[2] in ("Smile", "Pull") and error_mm <= 0.0001,
                f"시편 재구성 차이 {key} {error_mm} mm",
            )
    print(f"16 meshes, same topology and neutral coordinates. Morph differences in mm: {different}")


if __name__ == "__main__":
    import argparse

    argparse.ArgumentParser(description=__doc__).parse_args()
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() not in {"PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"}
    }
    command = (
        "import sys, os; sys.dont_write_bytecode=True; sys.path.insert(0,os.getcwd()); "
        "from tools.geometry.head_study.__main__ import verify; verify()"
    )
    subprocess.run(
        [
            blender(),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "4",
            "--python-exit-code",
            "2",
            "--python-expr",
            command,
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
