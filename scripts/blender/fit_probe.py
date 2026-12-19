"""두 형식의 실제 평가 메시에서 조립 간섭과 통로를 검사한다. 원본 장면을 저장하지 않는다."""
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.base import job, need, read, safe, sha, write
from scripts.quality import fit_samples


def passage(line,trees):
    # 부품 바깥의 빈 공간을 지정해도 통과하지 않게 중간 지점에서 둘레도 확인한다.
    points=[Vector(p) for p in line]
    blocked=[]
    for i,(a,b) in enumerate(zip(points,points[1:])):
        if any(tree.ray_cast(a,(b-a).normalized(),(b-a).length)[0] is not None for tree in trees):
            blocked.append(i)
    i=(len(points)-2)//2
    a,b=points[i:i+2]
    center=(a+b)*.5
    axis=(b-a).normalized()
    start=axis.orthogonal().normalized()
    missed=[]
    for i in range(8):
        direction=Quaternion(axis,math.tau*i/8)@start
        if not any(tree.ray_cast(center,direction)[0] is not None for tree in trees):
            missed.append(i)
    return dict(blocked_segments=blocked,missing_directions=missed)


def evaluate(mode,folder,d):
    plan=read(folder,"plan.json")
    profile=read(folder,"joints.json") if plan["rig"] else {}
    asset=safe(d,"candidate.blend" if mode=="native" else "exchange/asset.glb",file=True)
    if mode=="native":
        need(Path(bpy.data.filepath).resolve()==asset.resolve(),"결합 검사 편집본 불일치")
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(asset),disable_bone_shape=True)
    scene=bpy.context.scene
    for obj in scene.objects:
        if obj.animation_data:
            obj.animation_data.action=None
    meshes={}
    for obj in scene.objects:
        if obj.type=="MESH":
            key=obj.get("d3d_part",obj.name)
            need(key not in meshes,"중복 부품 "+key)
            meshes[key]=obj
    rig=None
    if profile:
        rig,=[o for o in scene.objects if o.type=="ARMATURE"]
        for pb in rig.pose.bones:
            pb.matrix_basis=Matrix.Identity(4)
        rig.update_tag()
    bpy.context.view_layer.update()
    output={}
    for item in plan["quality"]["fits"]:
        rows=[]
        for sample in fit_samples(item,profile):
            if sample:
                bone=sample["bone"]
                if mode=="glb":
                    bone=profile.get("aliases",{}).get(bone,bone)
                pb=rig.pose.bones[bone]
                local=(rig.matrix_world@pb.bone.matrix_local).to_quaternion().inverted()@Vector(sample["vector"]).normalized()
                pb.matrix_basis=Quaternion(local,math.radians(sample["degrees"])).to_matrix().to_4x4()
                rig.update_tag()
                bpy.context.view_layer.update()
            dep=bpy.context.evaluated_depsgraph_get()
            trees={}
            for name in item["inside"]+item["shell"]:
                obj=meshes[name].evaluated_get(dep)
                mesh=obj.data
                need(len(mesh.polygons)>0,name+" 비어 있는 평가 메시")
                trees[name]=BVHTree.FromPolygons([obj.matrix_world@v.co for v in mesh.vertices],
                                                 [tuple(f.vertices) for f in mesh.polygons])
            result={a+"/"+b:len(trees[a].overlap(trees[b])) for a in item["inside"] for b in item["shell"]}
            row=dict(pose=sample,intersections=result)
            if sample is None and item.get("path_m"):
                row["path"]=passage(item["path_m"],[trees[n] for n in item["shell"]])
            rows.append(row)
            if sample:
                pb.matrix_basis=Matrix.Identity(4)
                rig.update_tag()
                bpy.context.view_layer.update()
        output[item["id"]]=rows
    write(d/"checks"/(mode+"_fit.json"),dict(mode=mode,asset=sha(asset),items=output))


if __name__=="__main__":
    task,name,rel=sys.argv[sys.argv.index("--")+1:]
    need(bpy.app.background and task in ("fit_native","fit_glb"),"결합 검사는 별도 프로세스에서 실행합니다.")
    folder=job(name)
    evaluate(task[4:],folder,safe(folder,rel))
