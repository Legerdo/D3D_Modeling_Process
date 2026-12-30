"""배경 Blender에서만 실행한다. 두 위험 자세의 편집본과 GLB를 동일 위치로 맞춘다."""
from pathlib import Path
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from scripts.base import need,read,sha,write,ROOT
from scripts.appearance import motion,probe
from scripts.appearance.glb import GLB
from scripts.blender.assembly import Assembly
from tools.geometry.footwear import evaluate
from tools.review.wardrobe import intersections
from tools.review.movement_probe import Native,_play


def compare(folder,request):
    from scripts.blender import worker
    path=Path(request["native"])
    asset=Path(request["glb"])
    for f,key in ((path,'source'),(asset,'asset')):
        need(f.resolve().is_relative_to(folder.resolve()) and sha(f)==request[key],"시험 장면 또는 교환본 변경")
    target=Path(request["dest"]).resolve(strict=True)
    need(target.parent==ROOT/'runtime/transient' and target.name.startswith("wardrobe-"),"임시 비교 경로 확인")
    conf=read(folder,"plan.json")
    role=conf["integration"]
    shoes=role["footwear"]
    g=GLB(asset)
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    ctx=Assembly(conf,"assembly",True)
    scene=bpy.context.scene
    scene.render.engine="BLENDER_WORKBENCH"
    scene.render.film_transparent=True
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA"
    scene.view_settings.view_transform="Standard"
    cam=worker.object_in("FootView",bpy.data.cameras.new("FootView"),True,"Cameras")
    for name,obj in ctx.objects.items():
        obj.hide_render=name in shoes["hide"]
        obj.hide_set(False)
    data=Native(ctx.objects)
    names=set(shoes["affected"])
    original={}
    for name in sorted(names):
        obj=ctx.objects[name]
        packet=probe.combine(g,name)
        match,_,details=probe.mapping(obj,packet,"native",read(folder,"joints.json").get('aliases',{}),
                                      g.doc["asset"].get("generator",""))
        need(details["passed"] and len(match.origin)==len(packet[0]),"발 받침의 분할점 확인 "+name)
        original[name]=match.origin
    poses=[];frames=[]
    for case in request["poses"]:
        label=case['name']
        start,_=_play(ctx.rig,ctx.objects,label)
        scene.frame_set(int(start+case["frame"]-1))
        view=motion.state(g,case['shots'][0])
        for name in names:
            keys=ctx.objects[name].data.shape_keys.key_blocks
            for key,value in case["weights"].items():
                if key in keys:keys[key].value=value
        bpy.context.view_layer.update()
        errors={};native={};glb={}
        for name in names:
            local,faces=data.surface(name)
            points=evaluate(g,name,view,case["weights"])
            exported=g.surface(name)[1]
            errors[name]=float(np.linalg.norm(local[original[name]]-points,axis=1).max()*1000.)
            native[name]=BVHTree.FromPolygons(local.tolist(),faces.tolist(),all_triangles=True)
            glb[name]=BVHTree.FromPolygons(points.tolist(),exported.tolist(),all_triangles=True)
        need(max(errors.values())<.3,"신발 해제의 편집본과 교환본이 다릅니다. "+str(errors))
        hits=intersections(shoes["socks"],native,glb)
        poses.append(dict(clip=label,frame=case["frame"],error_mm=errors,intersections=hits))
        for shot in case["shots"]:
            x,y,z=shot['center']
            worker.orient(cam,shot['yaw'],shot['elevation'],(x,-z,y),shot['span_m'])
            viewfile=target/("native_"+shot["id"]+".png")
            signature=worker.image(cam,viewfile,request["size"],request["size"],quality="8")
            frames.append(dict(id=shot["id"],sha=signature))
    need(len(poses)==2 and len(frames)==6,"신발 해제의 위험 자세 또는 각도 누락")
    return dict(asset=g.sha,native=sha(path),poses=poses,frames=frames)


if __name__=="__main__":
    from scripts.blender import worker
    source=Path(sys.argv[-1]).resolve(strict=True)
    need(bpy.app.background and source.name=="poses.json","신발 해제 비교는 별도 장면에서 실행하세요.")
    write(source.parent/"result.json",compare(worker.BASE,read(source.parent,source.name)))
