"""프로파일 추출, 자체 포함 시험본, 재개방·재수입 뒤 프레임별 원단 대조."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
from scripts.base import ROOT, read, write, safe, need
from scripts.cloth.data import read_input, save_input
from scripts.cloth.bake import insert
from scripts.model_pipeline.joint_probe import vertices


def frame(i):
    bpy.context.scene.frame_set(i)
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def topology(obj, dep):
    mesh = obj.evaluated_get(dep).data
    t = np.empty((len(mesh.loop_triangles), 3), np.int32)
    mesh.loop_triangles.foreach_get("vertices", t.ravel())
    return t


def connections(obj, dep):
    # 늘어나는 사각형에서는 삼각 분할 대각선이 바뀔 수 있다. 원래 다각형의 순서를 확인한다.
    mesh = obj.evaluated_get(dep).data
    loops = np.empty(len(mesh.loops), np.int32)
    starts = np.empty(len(mesh.polygons), np.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    mesh.polygons.foreach_get("loop_start", starts)
    return loops.tobytes(), starts.tobytes()


def extract(folder):
    cfg = read(folder, "extraction.json")
    scene = bpy.context.scene
    need(abs(scene.render.fps/scene.render.fps_base - cfg["fps"]) < 1e-5,
         "원단 설정의 fps와 원본 장면의 재생 속도가 다릅니다.")
    if cfg.get("action"):
        rig, = [o for o in scene.objects if o.type == "ARMATURE"]
        act = bpy.data.actions[cfg["action"]]
        ad = rig.animation_data_create()
        for track in ad.nla_tracks:
            track.mute = True
        ad.action = act
        if act.slots:
            ad.action_slot = next(s for s in act.slots if s.target_id_type == "OBJECT")
    start, end = cfg["frames"]
    dep = frame(start)
    objects = [scene.objects[n] for n in [cfg["cloth"], *cfg["colliders"]]]
    need(all(o.type == "MESH" for o in objects), "의상과 충돌체는 메시여야 합니다.")
    cloth = objects[0]
    pinned = np.zeros(len(cloth.data.vertices), bool)
    if isinstance(cfg["pins"], str):
        group = cloth.vertex_groups[cfg["pins"]].index
        for vertex in cloth.data.vertices:
            pinned[vertex.index] = any(g.group == group and g.weight > .5 for g in vertex.groups)
    else:
        ids = cfg["pins"]
        need(all(type(i) is int and 0 <= i < len(pinned) for i in ids), "잘못된 고정점")
        pinned[ids] = True
    count = [len(o.evaluated_get(dep).data.vertices) for o in objects]
    need(count[0] == len(pinned), "원단의 고정점 순서를 바꾸는 수식어를 제거하세요.")
    tris = [topology(o, dep) for o in objects]
    reference = [connections(o, dep) for o in objects]
    body_faces = np.vstack([t + k for t, k in zip(tris[1:], np.cumsum([0] + count[1:-1]))])
    guide, body = [], []
    for i in range(start, end+1):
        dep = frame(i)
        points = []
        for o, n, original in zip(objects, count, reference):
            v = vertices(o, dep)
            need(len(v) == n and original == connections(o, dep), "중간 정점 수 또는 연결 변경 " + o.name)
            points.append(v)
        guide.append(points[0])
        body.append(np.vstack(points[1:]))
    save_input(folder / "input.npz", guide=np.array(guide), triangles=tris[0], pinned=pinned,
               collider=np.array(body), body_triangles=body_faces, fps=np.array(cfg["fps"]))


def create_clip(name, coords, faces, color):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(coords[0].tolist(), [], faces.tolist())
    mesh.update()
    need(not mesh.validate(), name + " 형상 오류")
    for f in mesh.polygons:
        f.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mat = bpy.data.materials.new(name + "Material")
    mat.diffuse_color = (*color, 1.)
    mat.use_backface_culling = False
    mesh.materials.append(mat)
    return insert(obj, coords - coords[0], 1)


def preview(folder, sample, positions):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = int(sample["fps"])
    sc.frame_start, sc.frame_end = 1, len(positions)
    cloth = create_clip("Drape", positions, sample["triangles"], (.035, .39, .50))
    body = create_clip("Support", sample["collider"], sample["body_triangles"], (.65, .35, .16))
    frame(1)
    low = np.minimum(positions.min(axis=(0,1)), sample["collider"].min(axis=(0,1)))
    high = np.maximum(positions.max(axis=(0,1)), sample["collider"].max(axis=(0,1)))
    center, diagonal = Vector((low+high)/2), float(np.linalg.norm(high-low))
    cam = bpy.data.objects.new("Review", bpy.data.cameras.new("Review"))
    sc.collection.objects.link(cam)
    cam.location = center + Vector((1.25, 1.8, 1.25))*diagonal
    cam.rotation_euler = (center-cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = diagonal * 1.14
    sc.camera = cam
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_cavity = True
    sc.display.shading.show_specular_highlight = False
    sc.display.shading.background_type = "WORLD"
    sc.world = bpy.data.worlds.new("Studio")
    sc.world.color = (.84, .88, .93)
    sc.view_settings.view_transform = "Standard"
    sc.display.render_aa = "8"
    sc.render.resolution_x = sc.render.resolution_y = 640
    sc.render.resolution_percentage = 100
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.region_3d.view_perspective = "CAMERA"
                area.spaces.active.overlay.show_overlays = False
                area.spaces.active.shading.color_type = "MATERIAL"
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"preview.blend"), compress=True)
    op = bpy.ops.export_scene.gltf(filepath=str(folder/"preview.glb"), export_animations=True,
            export_animation_mode="SCENE", export_anim_scene_split_object=False,
            export_frame_range=True, export_anim_slide_to_zero=True,
            export_cameras=False, export_morph=True, export_morph_animation=True, export_apply=False)
    need("FINISHED" in op, "시험용 GLB 내보내기 실패")
    write(folder/"morphs.json", dict(cloth=cloth, collider=body))


def mapping(obj, dep, source):
    v = vertices(obj, dep)
    tree = KDTree(len(source))
    for i, p in enumerate(source):
        tree.insert(p, i)
    tree.balance()
    found = [tree.find(p) for p in v]
    ids = np.array([i for _, i, _ in found])
    need(len(np.unique(ids)) == len(source) and max(d for _, _, d in found) < 1e-5,
         "검증할 중립 표면의 정점 대응 실패")
    return ids


def compare(folder, data, cache, mode, movie):
    sc = bpy.context.scene
    fps = int(data["fps"])
    offset = 1
    if mode == "glb":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        sc.render.fps = fps
        bpy.ops.import_scene.gltf(filepath=str(folder/"preview.glb"), merge_vertices=False)
        actions = list(bpy.data.actions)
        need(len(actions) == 1, "GLB의 천과 충돌체를 단일 동작으로 내보내세요.")
        offset = int(round(min(a.frame_range[0] for a in actions)))
        need(round(max(a.frame_range[1] for a in actions)) == offset + len(cache)-1, "GLB 동작 시간 불일치")
    dep = frame(offset)
    check = []
    for name, array in (("Drape", cache), ("Support", data["collider"])):
        obj = sc.objects.get(name)
        if not obj or obj.type != "MESH":
            obj, = [o for o in sc.objects if o.type == "MESH" and o.data.name == name]
        ids = mapping(obj, dep, array[0])
        check.append((obj, ids, array))
    drift, pairs, cross = 0., [], []
    if movie:
        (folder/"frames").mkdir()
    for k in range(len(cache)):
        dep = frame(k+offset)
        for obj, ids, expected in check:
            v = vertices(obj, dep)
            drift = max(drift, float(np.linalg.norm(v-expected[k][ids], axis=1).max())*1e3)
        cloud = []
        for (obj, ids, expected), faces in zip(check, (data["triangles"], data["body_triangles"])):
            selected = np.unique(ids, return_index=True)[1]
            p = vertices(obj, dep)[selected]
            cloud.append(BVHTree.FromPolygons(p.tolist(), faces.tolist(), all_triangles=True))
        if cloud[0].overlap(cloud[1]):
            pairs.append(k+1)
        f = data["triangles"]
        if any(a < b and not set(f[a]).intersection(f[b]) for a, b in cloud[0].overlap(cloud[0])):
            cross.append(k+1)
        if movie:
            sc.render.filepath = str(folder/"frames"/("%04d.png" % k))
            bpy.ops.render.render(write_still=True)
    write(folder / (mode + ".json"), dict(frames=len(cache), offset=offset, max_error_mm=drift,
          garment_body=pairs, self_contact=cross, passed=drift < .05 and not pairs and not cross))


if __name__ == "__main__":
    task, path, *extra = sys.argv[sys.argv.index("--")+1:]
    out = safe(ROOT, path)
    if task == "extract":
        extract(out)
    else:
        sample = read_input(out / "input.npz")
        with np.load(out/"cloth.npz", allow_pickle=False) as packet:
            pos = packet["positions"]
        if task == "preview":
            preview(out, sample, pos)
        else:
            compare(out, sample, pos, task, "video" in extra)
