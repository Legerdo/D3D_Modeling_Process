"""Blender 안에서 원자료의 연결을 유지하는 의상 일체형 중립 소체를 만든다."""
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils import Vector, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.base import ROOT, safe, read, need
from scripts.bases.convert import mpfb, quaternius
from scripts.bases.tune import tune
from scripts.bases.laterality import clean_weights


def smooth_suit(data):
    """원본 눈금과 사지 관절은 유지하고 옷으로 덮이는 몸통의 국소 요철을 편다."""
    v, faces = data.xyz, data.faces
    height = v[:, 2].max()
    x, _, z = np.abs(v.T) / height
    mask = np.clip((.1 - x) / .028, 0, 1)
    mask *= np.interp(z, [.416, .461, .756, .804], [0, 1, 1, 0])
    row, col = faces.ravel(), np.roll(faces, -1, axis=1).ravel()
    count = np.bincount(row)
    need(np.all(count > 0), "사용하지 않는 정점")
    strength = mask[:, None] * np.array([.23, .55, .23])
    for _ in range(20):
        avg = np.column_stack([np.bincount(row, weights=v[col, k]) / count for k in range(3)])
        v += strength * (avg - v)


def outfit(mesh, data):
    # 불투명한 긴 소매와 긴 바지, 중립색 두상·손을 면별로 구분한다. 별도 의복 메시를 만들지 않는다.
    colors = [("Porcelain", (.66, .75, .81)), ("Jersey", (.085, .235, .35)),
              ("Trousers", (.046, .084, .15)), ("Trim", (.11, .53, .55))]
    for name, rgb in colors:
        material = bpy.data.materials.new(name)
        material.diffuse_color = (*rgb, 1)
        mesh.materials.append(material)
    height = data.xyz[:, 2].max()
    wrist = data.bones["hand_l"][1]
    arm = wrist - data.bones["lowerarm_l"][1]
    arm /= np.linalg.norm(arm)
    for face in mesh.polygons:
        point = np.array(face.center)
        point[0] = abs(point[0])
        x, _, z = point / height
        cuff = (point - wrist) @ arm / height
        if x > .16 and np.linalg.norm(point - wrist) < .158 * height:
            idx = 0 if cuff > 0 else (3 if cuff > -.014 else 1)
        elif z > .848 and x < .12:
            idx = 0
        elif z < .593:
            idx = 2
        elif z < .607 or .759 < z - x * .3 < .776:
            idx = 3
        else:
            idx = 1
        face.material_index = idx
        face.use_smooth = True


def rigged(data, key):
    tune(data, key)
    edits = clean_weights(data)
    print("반대편 가중치 교정", key, len(edits), edits, flush=True)
    smooth_suit(data)
    mesh = bpy.data.meshes.new("Surface")
    mesh.from_pydata(data.xyz.tolist(), [], data.faces.tolist())
    mesh.update()
    need(not mesh.validate(), "손상된 원본 메시")
    uv = mesh.uv_layers.new(name="UVMap")
    uv.uv.foreach_set("vector", np.ascontiguousarray(data.uv, dtype=np.float32).ravel())
    outfit(mesh, data)
    obj = bpy.data.objects.new("Base", mesh)
    rig = bpy.data.objects.new("RIG", bpy.data.armatures.new("Skeleton"))
    for ob in (rig, obj):
        bpy.context.scene.collection.objects.link(ob)
        ob["base_id"] = key
    rig.data.display_type = "STICK"
    rig.show_in_front = True
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    for name, (_, head, tail, roll) in data.bones.items():
        bone = bones.new(name)
        bone.head, bone.tail = head, tail
        if isinstance(roll, np.ndarray):
            bone.align_roll(Vector(roll))
        else:
            bone.roll = roll
    for name, (parent, *_) in data.bones.items():
        if parent:
            bones[name].parent = bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.parent = rig
    groups = {name: obj.vertex_groups.new(name=name) for name in data.bones}
    for i, row in enumerate(data.weights):
        selected = sorted((pair for pair in row if pair[1] > .0001), key=lambda pair: -pair[1])[:4]
        total = sum(value for _, value in selected)
        need(total > 0, "가중치가 없는 정점")
        for name, value in selected:
            groups[name].add([i], value / total, "REPLACE")
    mod = obj.modifiers.new("Skin", "ARMATURE")
    mod.object = rig
    mod.use_bone_envelopes = False
    if data.deltas:
        obj.shape_key_add(name="Basis")
        for name, values in data.deltas.items():
            block = obj.shape_key_add(name=name, from_mix=False)
            block.value = 0.0
            block.data.foreach_set("co", (data.xyz + values).astype(np.float32).ravel())
    bpy.context.view_layer.update()
    return obj, rig


def view(body):
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.engine = "BLENDER_WORKBENCH"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            tab = area.spaces.active
            tab.shading.type = "SOLID"
            tab.shading.color_type = "MATERIAL"
            tab.overlay.show_overlays = False
            region = tab.region_3d
            region.view_location = (0, 0, body.dimensions.z / 2)
            region.view_distance = max(body.dimensions) * 1.18
            region.view_rotation = Quaternion((1, 0, 0), np.pi / 2)
            region.view_perspective = "ORTHO"


def make(source, out, key, entry):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    family = entry["family"]
    importer = {"mpfb": mpfb, "quaternius": quaternius}[family]
    data = importer(source, entry["profile"])
    body, rig = rigged(data, key)
    view(body)
    out.mkdir(parents=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "base.blend"), compress=True, relative_remap=False)
    rig.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(out / "base.glb"), export_format="GLB", use_selection=True,
                              export_skins=True, export_influence_nb=4, export_def_bones=False,
                              export_morph=True, export_animations=False, export_extras=False,
                              export_materials="EXPORT", export_texcoords=True, export_normals=True)


if __name__ == "__main__":
    source, dest = sys.argv[sys.argv.index("--") + 1:]
    for key, entry in read(ROOT, "bases/profiles.json").items():
        directory = read(ROOT, "bases/sources.json")[entry["family"]]["revision_path"].rstrip("/")
        make(safe(ROOT, source + "/" + directory), safe(ROOT, dest + "/" + key), key, entry)
