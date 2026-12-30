"""단독 관절 검사에서 같은 시험 자세의 장착물만 모은다. 인계용 검사와 형식이 같다."""
import math
from scripts.base import need,read,safe,sha,write
from scripts.quality import fit_samples


def schedule(items, profile):
    """부품 이름, 본, 축, 회전 부호를 보존한다. 중립 통로는 개별 원단마다 따로 잰다."""
    ordered={}
    batches={}
    for item in items:
        name=item["id"]
        need(name not in ordered,"중복 장착 검사 "+name)
        rows=ordered[name]=[]
        for state in fit_samples(item,profile):
            key=None if state is None else (state["bone"],state["axis"],tuple(state["vector"]),state["degrees"])
            row=dict(pose=state,intersections={})
            rows.append(row)
            batches.setdefault(key,[]).append((item,row))
    return ordered,batches


def inspect_group(group,build,passage):
    """한 상태의 부품별 트리는 한 번만 만들고 자세가 바뀌면 모두 폐기한다."""
    surfaces={}
    for item,row in group:
        for part in item["inside"]+item["shell"]:
            if part not in surfaces:
                surfaces[part]=build(part)
        row["intersections"]={a+"/"+b:len(surfaces[a].overlap(surfaces[b]))
                              for a in item["inside"]for b in item["shell"]}
        if row['pose'] is None and item.get("path_m"):
            row["path"]=passage(item["path_m"],[surfaces[n]for n in item["shell"]])
    return len(surfaces)


def evaluate(mode,folder,d):
    """사전 검수에서만 호출한다. 본 조립의 독립 검증은 fit_probe를 유지한다."""
    import bpy
    from pathlib import Path
    from mathutils import Matrix,Quaternion,Vector
    from mathutils.bvhtree import BVHTree
    from scripts.blender.fit_probe import passage
    plan=read(folder,"plan.json")
    need(bpy.app.background and mode in ("native","glb") and plan["rig"],"배경 가동 장면의 단독 축 검사 전용")
    profile=read(folder,"joints.json")
    rows,groups=schedule(plan["quality"]["fits"],profile)
    asset=safe(d,"candidate.blend" if mode=="native" else "exchange/asset.glb",file=True)
    if mode=="glb":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(asset),disable_bone_shape=True)
    else:
        need(Path(bpy.data.filepath).resolve()==asset.resolve(),"사전 결합 검사 원본 불일치")
    meshes={}
    for obj in bpy.context.scene.objects:
        if obj.animation_data:obj.animation_data.action=None
        if obj.type=="MESH":
            key=obj.get("d3d_part",obj.name)
            need(key not in meshes,"중복 부품 "+key)
            meshes[key]=obj
    rig,=[o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
    for pb in rig.pose.bones:pb.matrix_basis=Matrix.Identity(4)
    previous=None
    def mesh(name):
        obj=meshes[name].evaluated_get(deps)
        data=obj.data
        need(len(data.polygons)>0,name+" 평가면 누락")
        return BVHTree.FromPolygons([obj.matrix_world@v.co for v in data.vertices],
                                    [tuple(f.vertices)for f in data.polygons])
    builds=0
    for key,group in groups.items():
        if previous is not None:
            previous.matrix_basis=Matrix.Identity(4)
            previous=None
        if key is not None:
            bone,_,axis,angle=key
            if mode=="glb":bone=profile.get("aliases",{}).get(bone,bone)
            pb=rig.pose.bones[bone]
            local=(rig.matrix_world@pb.bone.matrix_local).to_quaternion().inverted()@Vector(axis).normalized()
            pb.matrix_basis=Quaternion(local,math.radians(angle)).to_matrix().to_4x4()
            previous=pb
        rig.update_tag()
        bpy.context.view_layer.update()
        deps=bpy.context.evaluated_depsgraph_get()
        builds+=inspect_group(group,mesh,passage)
    if previous is not None:
        previous.matrix_basis=Matrix.Identity(4)
        rig.update_tag()
        bpy.context.view_layer.update()
    write(d/"checks"/(mode+"_fit.json"),dict(mode=mode,asset=sha(asset),items=rows))
    return {"states":len(groups),"surfaces":builds,"rows":sum(len(v)for v in rows.values())}
