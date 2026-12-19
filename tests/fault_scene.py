"""검사용 조립체의 사본 안에서만 결함을 재현한다."""
from pathlib import Path
import sys
import bpy,bmesh

folder=Path(sys.argv[-1]).resolve()
assert bpy.app.background and folder.is_dir() and not list(folder.iterdir())
objects={o["d3d_part"]:o for o in bpy.context.scene.objects if o.type=="MESH"}
assert set(objects)=={"frame","badge","column","stand","railA","railB","panel","pin"}
rig=next(o for o in bpy.context.scene.objects if o.type=="ARMATURE")
assert set(rig.pose.bones.keys())=={"base","tilting"}
# 바깥 가림판은 그대로 보존하고 그 뒤의 정면 한 면만 실제로 제거한다.
column=objects["column"]
bm=bmesh.new()
bm.from_mesh(column.data)
front=[p for p in bm.faces if p.normal.y<-.99]
assert len(front)==1
bmesh.ops.delete(bm,geom=front,context="FACES_ONLY")
bm.to_mesh(column.data)
bm.free()
column.data.update()
# 같은 가중치로 두 개의 관절을 따라갈 때 선형 전달본과 원본이 달라진다.
for name in ("base","tilting"):
    group=column.vertex_groups.get(name) or column.vertex_groups.new(name=name)
    group.add(list(range(8)),.5,"REPLACE")
assert next(m for m in column.modifiers if m.type=="ARMATURE").use_deform_preserve_volume
bpy.context.view_layer.update()
for o in list(bpy.context.selected_objects):o.select_set(False)
for o in [*objects.values(),rig]:o.select_set(True)
bpy.context.view_layer.objects.active=rig
bpy.ops.wm.save_as_mainfile(filepath=str(folder/"trial.blend"),relative_remap=False,compress=True)
bpy.ops.export_scene.gltf(filepath=str(folder/"trial.glb"),export_format="GLB",use_selection=True,
    export_cameras=False,export_lights=False,export_extras=True,export_skins=True,export_morph=True,export_apply=False)
