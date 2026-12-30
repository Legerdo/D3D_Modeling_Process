"""새 촬영에 한해 편집 탭의 투영과 방향을 맞춘 다음 저장한 원본에서 재확인한다."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy
from bpy.app.handlers import persistent
from mathutils import Vector
from scripts.base import need, read, sha, write
from scripts.blender import worker as w


def slots():
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    yield screen.name, space


def primary():
    view = w.VIEWS[w.PLAN["primary"]]["camera"]
    cam = bpy.data.objects[w.CAM + w.PLAN["primary"]]
    need(cam == bpy.context.scene.camera, "대표 렌더 카메라가 변경됐습니다.")
    return view, cam


@persistent
def align_views(_path):
    view, camera = primary()
    # 원근 원화의 정확한 렌즈와 센서를 재현하려면 자유 뷰 대신 해당 카메라로 본다.
    mode = "ORTHO" if camera.data.type == "ORTHO" else "CAMERA"
    for _, space in slots():
        region = space.region_3d
        space.camera = camera
        space.lock_camera = False
        space.lens = camera.data.lens
        region.view_perspective = mode
        region.view_camera_zoom = 0.
        region.view_camera_offset = (0., 0.)
        region.view_rotation = camera.rotation_euler.to_quaternion()
        region.view_location = Vector(view["target_m"])
        region.view_distance = view["span_m"] * 1.25


def readback():
    view, camera = primary()
    mode = "ORTHO" if camera.data.type == "ORTHO" else "CAMERA"
    tabs = {}
    for name, space in slots():
        r = space.region_3d
        need(r.view_perspective == mode and space.camera == camera and not space.lock_camera,
             name + " 탭의 투영 또는 카메라 연결 오류")
        want = camera.rotation_euler.to_quaternion()
        need(abs(abs(r.view_rotation.dot(want))-1.) < 2.e-6
             and (r.view_location-Vector(view["target_m"])).length < .00001
             and abs(r.view_distance-view["span_m"]*1.25) < max(1.,view["span_m"])*1.e-5,
             name + " 탭의 초기 방향·중심·거리 불일치")
        tabs.setdefault(name, []).append(r.view_perspective)
    need(tabs, "저장한 편집본에 3D 보기가 없습니다.")
    return dict(camera=camera.name, mode=mode, screens=tabs)


def main():
    need(w.TASK == "stage" and bpy.app.background, "단계 촬영 전용입니다.")
    bpy.app.handlers.save_pre.append(align_views)
    try:
        if "candidates" in w.PLAN:
            from scripts.candidates.worker import stage
            stage()
        else:
            w.study()
    finally:
        if align_views in bpy.app.handlers.save_pre:
            bpy.app.handlers.save_pre.remove(align_views)
    path = w.OUT/"candidate.blend"
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False)
    receipt = readback()
    w.frozen()
    receipt["blend"] = sha(path)
    base = read(w.OUT, "measurements.json")
    write(w.OUT/"measurements.json", dict(base, viewport=receipt), replace=True)
    print("편집 탭 재개방 검사", receipt["mode"], sum(map(len, receipt["screens"].values())), flush=True)


if __name__ == "__main__":
    main()
