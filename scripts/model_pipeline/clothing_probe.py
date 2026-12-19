"""가림물의 삭제 효과와 의상 둘레를 독립 검사한다. 사용자 장면 저장·수정 없음."""
import bpy
from mathutils import Vector,Quaternion,Matrix
from mathutils.bvhtree import BVHTree
import math,sys,json
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from joint_probe import open_rig,path_id,vertices,sha
from joint_math import require,unit


def window(vertices_px,w,h):
    """픽셀 중심이 원본 기준 다각형 안에 있는 위치를 구한다."""
    x,y=np.meshgrid(np.arange(w)+.5,np.arange(h)+.5)
    mask=np.zeros((h,w),bool)
    require(len(vertices_px)>=3 and all(0<=a<=w and 0<=b<=h for a,b in vertices_px),"검토 영역 좌표 오류")
    for (x0,y0),(x1,y1) in zip(vertices_px,vertices_px[1:]+vertices_px[:1]):
        if y0==y1:continue
        mask^=((y0>y)!=(y1>y)) & (x < (y-y0)*(x1-x0)/(y1-y0)+x0)
    require(mask.sum()>=8,"검토 영역이 너무 작습니다.")
    return mask


def rings(data,resolve):
    """높이마다 중심선에서 수평으로 쏜 광선으로 옷감이 둘레를 끊김 없이 덮는지 검사한다."""
    dep=bpy.context.evaluated_depsgraph_get()
    cache={}
    def surface(name):
        if name not in cache:
            obj=resolve(name)
            pts=vertices(obj,dep)
            fs=[tuple(p.vertices) for p in obj.evaluated_get(dep).data.polygons]
            cache[name]=BVHTree.FromPolygons(pts.tolist(),fs)
        return cache[name]
    out=[]
    for item in data:
        origin=Vector(item["center_m"])
        up=Vector(unit(item.get("up",[0.,0.,1.])))
        start=Vector(unit(item.get("front",[0.,-1.,0.])))
        require(abs(start.dot(up))<.00001,"기준축이 수직이 아닙니다.")
        sideways=up.cross(start)
        count=item.get("rays",180)
        require(48<=count<=1440 and item["parts"],"광선 수 또는 의상층 누락")
        skip=item.get("open",[])
        for exception in skip:
            require(len(exception["reason"].strip())>=8 and len(exception["source"].strip())>=2 and
                    -180<=exception["from"]<exception["to"]<=180,"절개는 확인한 근거와 범위를 지정해야 합니다.")
        hits=[];missed=[];excluded=0
        for i in range(count):
            angle=-180.+(i+.5)*360./count
            if any(s["from"]<=angle<=s["to"] for s in skip):
                excluded+=1
                continue
            a=math.radians(angle)
            ray=start*math.cos(a)+sideways*math.sin(a)
            distances=[surface(k).ray_cast(origin,ray,item["radius_m"])[3] for k in item["parts"]]
            limits=[f for f in distances if f is not None and f>0.]
            if limits:hits.append(min(limits))
            else:missed.append(round(angle,4))
        require(excluded<count,"관측 가능한 둘레가 없습니다.")
        out.append(dict(id=item["id"],rays=count,excluded=excluded,missed_deg=missed,
                   radial_m=[min(hits),max(hits)] if hits else None,passed=not missed))
    return out


def connected(data,resolve):
    """지정한 두 끝 또는 한 고리의 이웃 점 사이에 실제 메시 변이 있는지 확인한다."""
    result=[]
    cache={}
    for row in data:
        obj=resolve(row["mesh"])
        if obj.name not in cache:
            cache[obj.name]={tuple(sorted(e.vertices)) for e in obj.data.edges}
        edges=cache[obj.name]
        size=row["count"]
        require(size>=2 and row["rows"],"확인할 연결부의 행 또는 점이 없습니다.")
        missing=0;total=0
        for r in row["rows"]:
            start=row.get("offset",0)+r*row.get("stride",size)
            require(start>=0 and start+size<=len(obj.data.vertices),"연결부 정점 범위 오류")
            ids=list(range(start,start+size))
            if row.get("wrap",True):
                ids.append(start)
            for i,j in zip(ids,ids[1:]):
                if (min(i,j),max(i,j)) not in edges:missing+=1
                total+=1
        result.append(dict(id=row["id"],edges=total,missing=missing,passed=missing==0))
    return result


def run(mode,file,output,asset):
    require(bpy.app.background,"별도 Blender 프로세스에서만 확인하세요.")
    conf=json.loads(file.read_text("utf8"))
    if mode=="native":
        sc=bpy.context.scene
        armatures=[o for o in sc.objects if o.type=="ARMATURE"]
        require(len(armatures)<=1,"한 리그의 의상을 지정하세요.")
        rig=armatures[0] if armatures else None
    elif conf.get("static"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(asset),import_pack_images=True,disable_bone_shape=True)
        sc=bpy.context.scene
        rig=None
    else:
        sc,rig=open_rig(mode,asset)
    if rig and rig.animation_data:rig.animation_data.action=None
    items={o.name:o for o in sc.objects if o.type=="MESH"}
    for ob in items.values():
        if ob.data.shape_keys and mode=="glb":
            if ob.data.shape_keys.animation_data:ob.data.shape_keys.animation_data.action=None
            for k in ob.data.shape_keys.key_blocks[1:]:k.value=0
    def resolve(k):
        name=conf.get("mesh_aliases",{}).get(k,k) if mode=="glb" else k
        if name in items:return items[name]
        candidates=[o for o in items.values() if o.data.name==name or o.get("d3d_part")==name]
        require(len(candidates)==1,"이름이 없거나 중복됩니다. "+k)
        return candidates[0]
    def names(keys):
        return {resolve(k).name for k in keys}
    garment=names(conf["garment"])
    occluders=names(conf["occluders"])
    forbidden=names(conf["forbidden"])
    require(bool(garment) and garment.isdisjoint(occluders|forbidden) and forbidden.isdisjoint(occluders),"의상과 가림·노출 분류 확인")
    sc.render.engine='BLENDER_WORKBENCH'
    sc.view_settings.view_transform='Standard'
    sc.view_settings.look='None'
    sc.render.resolution_percentage=100
    sc.render.image_settings.file_format='PNG'
    sc.render.image_settings.color_mode='RGBA'
    sc.render.dither_intensity=0
    sc.render.film_transparent=True
    sh=sc.display.shading
    sh.light="FLAT"
    sh.show_cavity=sh.show_shadows=sh.show_object_outline=sh.show_specular_highlight=False
    sh.show_backface_culling=True
    cam=bpy.data.objects.new("CoverageCam",bpy.data.cameras.new("CoverageCam"))
    sc.collection.objects.link(cam)
    sc.camera=cam
    cam.data.type="ORTHO"
    cam.data.clip_start=.0001;cam.data.clip_end=2000
    result={"mode":mode,"source":sha(asset),"config":sha(file),"shots":{},"evidence":{},"passed":True}
    output.mkdir(exist_ok=True,parents=True)
    d=output/(mode+"_coverage")
    d.mkdir(exist_ok=True)
    allowed=conf.get("allowed_contacts",[])
    for item in allowed:
        require(len(item["why"].strip())>=8 and item["a"] and item["b"],"의도된 접촉의 근거가 필요합니다.")
    require(conf["poses"] and conf["views"],"의상 검사 자세·구도 누락")
    require(any(not p.get("rotations") for p in conf["poses"]),"기준 자세가 필요합니다.")
    require(len({p["id"].lower() for p in conf["poses"]})==len(conf["poses"]),"자세 중복")
    require(len({v["id"].lower() for v in conf["views"]})==len(conf["views"]),"시점 중복")
    baseline={}
    for pose in conf["poses"]:
        for rule in pose.get("morphs",[]):
            if mode in rule.get("targets",["glb","native"]):
                k=resolve(rule["mesh"]).data.shape_keys.key_blocks[rule["key"]]
                baseline[k]=k.value
    for pose in conf["poses"]:
        for k,value in baseline.items():k.value=value
        pid=path_id(pose["id"])
        if rig:
            for b in rig.pose.bones:b.matrix_basis=Matrix.Identity(4)
        for rule in pose.get("rotations",[]):
            require(rig is not None,"부착물 회전에 사용할 뼈대가 없습니다.")
            k=rule["bone"]
            if mode=="glb":k=conf.get("aliases",{}).get(k,k)
            bone=rig.pose.bones[k]
            axis=(rig.matrix_world@bone.bone.matrix_local).to_quaternion().inverted()@Vector(unit(rule["axis"]))
            bone.matrix_basis=Quaternion(axis,math.radians(rule["degrees"])).to_matrix().to_4x4()@bone.matrix_basis
        for rule in pose.get("morphs",[]):
            if mode in rule.get("targets",["glb","native"]):
                key=resolve(rule["mesh"]).data.shape_keys.key_blocks[rule["key"]]
                key.value=rule["value"]
        bpy.context.view_layer.update()
        dep=bpy.context.evaluated_depsgraph_get()
        surfaces={}
        def solid(k):
            if k not in surfaces:
                obj=resolve(k)
                ev=obj.evaluated_get(dep)
                geom=vertices(obj,dep)
                fs=[tuple(p.vertices) for p in ev.data.polygons if k not in conf.get("materials",{}) or p.material_index in conf["materials"][k]]
                surfaces[k]=BVHTree.FromPolygons(geom.tolist(),fs)
            return surfaces[k]
        contacts={}
        for a,b in conf.get("pairs",[]):
            if any(e["a"]==a and e["b"]==b for e in allowed):continue
            overlap=solid(a).overlap(solid(b))
            if overlap:contacts[a+"/"+b]=len(overlap)
        scan=rings(conf.get("rings",[]),resolve)
        joins=connected(conf.get("seams",[]),resolve) if mode=="native" else []
        pa={"contacts":contacts,"sections":scan,"joins":joins,"views":{}}
        result["shots"][pid]=pa
        if contacts or any(not row["passed"] for row in scan+joins):
            result["passed"]=False

        for view in conf["views"]:
            key=path_id(view["id"])
            w,h=view["size"]
            require(32<=w<=4096 and 32<=h<=4096 and view["span_m"]>0,"구도 크기 오류")
            mask=window(view["region"],w,h)
            for entry in view.get("except",[]):
                require(len(entry["reason"].strip())>=8 and len(entry["source"].strip())>=2,"검사에서 제외할 영역은 출처와 근거가 필요합니다.")
                mask&=~window(entry["region"],w,h)
            require(mask.sum()>=8,"유효한 옷감 검사 영역 없음")
            sc.render.resolution_x=w
            sc.render.resolution_y=h
            sc.render.pixel_aspect_x=sc.render.pixel_aspect_y=1.
            cam.data.ortho_scale=view["span_m"]
            cam.data.sensor_fit="AUTO"
            a,e=map(math.radians,[view["yaw"],view["elevation"]])
            cam.rotation_euler=(math.pi/2-e,0,a)
            cam.location=Vector(view["target_m"])+cam.rotation_euler.to_matrix()@Vector((0,0,max(1.,view["span_m"]*4)))
            names_out={}
            for label in ("worn","clear","cloth","ids"):
                # 표면색은 원본 그대로 둔다. ID 패스에서만 색과 가장자리 샘플 수를 바꾼다.
                use_ids=label=="ids"
                sc.display.render_aa="OFF" if use_ids else "5"
                sh.color_type="OBJECT" if use_ids else conf.get("color","MATERIAL")
                for name,o in items.items():
                    o.hide_render=(name not in garment if label=="cloth" else name in occluders and label!="worn")
                    if use_ids:
                        o.color=(0.,1.,0.,1.) if name in garment else ((1.,0.,0.,1.) if name in forbidden else (0.,0.,1.,1.))
                photo=d/(pid+"__"+key+"__"+label+".png")
                sc.render.filepath=str(photo)
                bpy.context.view_layer.update()
                require("FINISHED" in bpy.ops.render.render(write_still=True) and photo.is_file(),"의상 촬영 실패")
                rel=photo.relative_to(output).as_posix()
                require(rel not in result["evidence"],"사진 이름 중복")
                names_out[label]=rel
                result["evidence"][rel]=sha(photo)
            pic=bpy.data.images.load(str(photo),check_existing=False)
            data=np.empty(w*h*4,dtype=np.float32)
            pic.pixels.foreach_get(data)
            bpy.data.images.remove(pic)
            rgba=data.reshape(h,w,4)[::-1]
            r,g,b,alpha=rgba.transpose(2,0,1)
            covered=(g>.5)&(r<.1)&(b<.1)&(alpha>.5)
            blocked=(r>.5)&(g<.1)&(b<.1)&(alpha>.5)
            total=int(mask.sum())
            visible=int((covered&mask).sum())
            exposed=int((blocked&mask).sum())
            ratio=visible/total
            threshold=view.get("minimum",.995)
            require(.95<=threshold<=1.,"검사 영역이 실제 원단만 가리키도록 지정하세요.")
            ok=ratio>=threshold and exposed==0
            pa["views"][key]=dict(pixels=total,cloth=visible,exposed=exposed,coverage=ratio,
                                  minimum=threshold,images=names_out,passed=ok)
            if not ok:result["passed"]=False
    dest=output/(mode+"_coverage.json")
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),"utf8")
    print("RESULT",mode,len(result["shots"]),len(result["evidence"]),result["passed"],flush=True)


if __name__=="__main__":
    mode,config,folder,*rest=sys.argv[sys.argv.index("--")+1:]
    require(mode in ("native","glb"),"대상 오류")
    run(mode,Path(config),Path(folder),Path(rest[0] if rest else bpy.data.filepath))
