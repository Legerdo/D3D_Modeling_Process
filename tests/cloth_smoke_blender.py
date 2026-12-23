"""얇은 대리면에서 네 배의 사각면으로 전달하고 선형 스킨·모프를 함께 왕복한다."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import bpy
import numpy as np
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scripts.cloth import data
from scripts.cloth.transfer import apply_cache
from scripts.base import job, write
from scripts.model_pipeline.joint_probe import vertices


def make(name, pos, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(pos.tolist(), [], faces.tolist())
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def start(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = folder/"test.npz"
    data.example(path)
    arrays = data.read_input(path)
    sc = bpy.context.scene
    sc.render.fps, sc.frame_start, sc.frame_end = 24, 1, 25
    cloth = make("Proxy", arrays["guide"][0], arrays["triangles"])
    support = make("Table", arrays["collider"][0], arrays["body_triangles"])
    mask = cloth.vertex_groups.new(name="Edge")
    mask.add(np.flatnonzero(arrays["pinned"]).tolist(), 1., "REPLACE")
    rig = bpy.data.objects.new("RIG", bpy.data.armatures.new("RIG"))
    sc.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bone = rig.data.edit_bones.new("Wind")
    bone.head, bone.tail = (0,0,0), (0,0,1)
    bpy.ops.object.mode_set(mode="OBJECT")
    driver = rig.pose.bones["Wind"]
    m, n = 49, 41
    points = np.array([(a*.006-.144,b*.006-.12,.211) for b in range(n) for a in range(m)])
    faces = np.array([(i,i+1,i+m+1,i+m) for i in range(m*(n-1)) if i % m != m-1])
    surface = make("Fabric", points, faces)
    surface.parent = rig
    surface.vertex_groups.new(name="Wind").add(list(range(len(points))),1., "REPLACE")
    surface.modifiers.new("Skin","ARMATURE").object = rig
    for k, pos in enumerate(arrays["guide"]):
        cloth.location.x = driver.location.x = float(pos[0,0]-arrays["guide"][0,0,0])
        support.location.z = float(arrays["collider"][k,0,2]-arrays["collider"][0,0,2])
        for obj in (cloth,driver,support):
            obj.keyframe_insert("location",frame=k+1)
    rig.animation_data.action.name="DrapeTest"
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"study.blend"),compress=True)
    write(folder/"cloth.json",dict(version=1,source="study.blend",cloth="Proxy",pins="Edge",
          colliders=["Table"],action="DrapeTest",frames=[1,25],fps=24))


def apply(folder):
    bpy.ops.wm.open_mainfile(filepath=str(folder/"study.blend"),use_scripts=False,load_ui=False)
    sc = bpy.context.scene
    cloth,rig = sc.objects["Fabric"],sc.objects["RIG"]
    result = apply_cache(cloth,folder/"source/assembly.py","Example",max_gap_m=.003,
                         action=rig.animation_data.action)
    print("transfer",result,flush=True)
    assert result["targets"] > 0
    expected = []
    for k in range(1,26):
        sc.frame_set(k)
        expected.append(vertices(cloth, bpy.context.evaluated_depsgraph_get()))
    expected = np.stack(expected)
    with np.load(folder/"source/Example.drape.npz",allow_pickle=False) as npz:
        actual = expected.reshape(25,41,49,3)[:,::2,::2].reshape(25,-1,3)
        peak = float(np.linalg.norm(actual-npz["positions"],axis=-1).max())*1e3
    assert peak < .05, peak
    sc.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in (cloth,rig):ob.select_set(True)
    target = folder/"fitted.glb"
    bpy.ops.export_scene.gltf(filepath=str(target),export_format="GLB",use_selection=True,
                              export_def_bones=False,export_morph=True,export_animations=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc=bpy.context.scene
    sc.render.fps=24
    bpy.ops.import_scene.gltf(filepath=str(target),merge_vertices=False,disable_bone_shape=True)
    assert len(bpy.data.actions)==1
    first = int(round(bpy.data.actions[0].frame_range[0]))
    sc.frame_set(first)
    cloth,=[ob for ob in sc.objects if ob.type=="MESH"]
    assert any(m.type=="ARMATURE" for m in cloth.modifiers)
    tree=KDTree(len(expected[0]))
    for i,p in enumerate(expected[0]):tree.insert(p,i)
    tree.balance()
    ids=[tree.find(v)[1] for v in vertices(cloth,bpy.context.evaluated_depsgraph_get())]
    assert len(set(ids))==len(expected[0])
    drift=0.
    for k,frame in enumerate(expected):
        sc.frame_set(first+k)
        x=vertices(cloth,bpy.context.evaluated_depsgraph_get())
        drift=max(drift,float(np.linalg.norm(frame[ids]-x,axis=1).max())*1000)
    assert drift < .05,drift
    write(folder/"replayed.json",dict(result,glb_error_mm=drift,grid_error_mm=peak))


if __name__=="__main__":
    task, name = sys.argv[sys.argv.index("--")+1:]
    (start if task=="prepare" else apply)(job(name))
