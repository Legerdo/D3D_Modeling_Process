"""새 백그라운드 Blender에서만 호출한다. 사용자 장면에는 쓰지 않는다."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import importlib.util
import hashlib
import json
import math
from math import radians,pi,sin,cos
import bpy
import numpy as np
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view
from mathutils.bvhtree import BVHTree
from scripts.base import need, read, safe, write, job, sha, digest
from scripts.plan import shown, parts, ordered, by_id, validate
from scripts.blender.assembly import Assembly, object_in

TASK,ARG,DEST,*OPTIONS=sys.argv[sys.argv.index("--")+1:]
BASE=job(ARG)
OUT=safe(BASE,DEST)
PLAN=validate(read(BASE,"reference_manifest.json"),read(BASE,"plan.json"))
VIEWS=by_id(PLAN["views"],"시점")
CAM="CAM_Compare_"
need(bpy.app.background,"백그라운드 실행 전용입니다.")


def reset_scene():
    need(not bpy.data.filepath, "새 Blender 프로세스에서 실행하세요.")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    s=bpy.context.scene
    s.unit_settings.system='METRIC'
    s.unit_settings.scale_length=1
    s.world=bpy.data.worlds.new("Studio")
    s.world.color=(.89,.89,.89)
    s.view_settings.view_transform='Standard'
    s.view_settings.look='None'
    s.render.engine='BLENDER_WORKBENCH'
    s.render.film_transparent=True
    s.render.image_settings.file_format="PNG"
    s.render.image_settings.color_mode="RGBA"
    s.render.image_settings.color_depth="8"
    s.render.resolution_percentage=100
    s.render.dither_intensity=0
    s.render.fps=24
    s.display.render_aa='16'
    s.display.viewport_aa='8'
    flat(s.display.shading)
    return s


def flat(sh):
    sh.light='FLAT'
    sh.color_type='VERTEX' if PLAN["materials"]=="vertex" else 'MATERIAL'
    sh.show_object_outline=False
    sh.show_backface_culling=True
    sh.show_cavity=False
    sh.show_shadows=False
    sh.show_specular_highlight=False


def orient(o,yaw,elev,mid,span,radius=None):
    data=o.data
    data.type='PERSP' if radius is not None else 'ORTHO'
    data.sensor_fit='AUTO'
    data.ortho_scale=span
    data.sensor_width=36.
    data.sensor_height=36.
    if radius is not None:
        data.lens=36.*radius/span
        need(abs(data.lens*span/(36.*radius)-1)<1.e-5,"현재 렌즈 범위 밖의 원근 설정")
    d=radius if radius is not None else span*6
    data.clip_start=max(1.e-6,min(d,span)*.0001)
    data.clip_end=d+span*60.
    a,b=radians(yaw),radians(elev)
    o.location=Vector(mid)+Vector((sin(a)*cos(b),-cos(a)*cos(b),sin(b)))*d
    o.rotation_euler=(pi/2.-b,0,a)
    data.display_size=max(.001,span*.15)


def frame(key):
    s=bpy.context.scene
    o=bpy.data.objects[CAM+key]
    s.camera=o
    x,y,w,h=VIEWS[key]["crop"]
    s.render.resolution_x=w
    s.render.resolution_y=h
    bpy.context.view_layer.update()
    need((s.render.resolution_x,s.render.resolution_y)==(w,h),"촬영 해상도 오류 "+key)
    return o


def record(cam):
    s=bpy.context.scene
    d=cam.data
    return dict(name=cam.name,matrix=[list(r) for r in cam.matrix_world],projection=d.type,
        span=d.ortho_scale,lens=d.lens,shift=[d.shift_x,d.shift_y],
        sensor=[d.sensor_width,d.sensor_height,d.sensor_fit],clip=[d.clip_start,d.clip_end],
        pixel_aspect=[s.render.pixel_aspect_x,s.render.pixel_aspect_y],resolution=[s.render.resolution_x,s.render.resolution_y],
        factor=s.render.resolution_percentage,border=s.render.use_border,
        locked=all(cam.lock_location) and all(cam.lock_rotation) and all(cam.lock_scale))


def cameras():
    prep=read(BASE,"source_analysis/current.json")["path"]
    for key,v in VIEWS.items():
        conf=v["camera"]
        cam=object_in(CAM+key,bpy.data.cameras.new(CAM+key),True,"Cameras")
        orient(cam,conf["yaw"],conf["elevation"],conf["target_m"],conf["span_m"],conf["distance_m"])
        cam.lock_location=cam.lock_rotation=cam.lock_scale=(True,True,True)
        obj=object_in("REF_"+key,None,True,"Reference")
        source=safe(BASE,prep+"/"+key+".png",file=True)
        image=bpy.data.images.load(str(source),check_existing=False)
        image.pack()
        image.filepath="//"+source.relative_to(BASE).as_posix()
        obj.empty_display_type='IMAGE'
        obj.data=image
        obj.empty_image_depth='BACK'
        obj.empty_display_size=conf["span_m"]
        obj.location=conf["target_m"]
        obj.rotation_euler=cam.rotation_euler
        obj.color[3]=.42
        if conf["distance_m"] is None:
            slot=cam.data.background_images.new()
            slot.image=image
            slot.alpha=.38
            slot.display_depth='BACK'
            cam.data.show_background_images=False
    return {k:record(frame(k)) for k in VIEWS}


def frozen():
    fixed=read(BASE,"review_lock.json")
    for k,spec in fixed["cameras"]["views"].items():
        need(record(frame(k))==spec,k+" 기준 카메라 변경")
        ref=bpy.data.objects["REF_"+k]
        need(ref.hide_render and ref.data.packed_file is not None,k+" 원화 숨김·내장 오류")
        expected=fixed["inputs"][fixed["reference"]+"/"+k+".png"]
        need(hashlib.sha256(ref.data.packed_file.data).hexdigest()==expected,k+" 내장 이미지 불일치")


def make_lock():
    sc=reset_scene()
    cams=cameras()
    need(all(o.type in ("CAMERA","EMPTY") for o in sc.objects),"모델링 전 빈 장면 필요")
    write(OUT/"cameras.json",dict(views=cams,meshes=len(bpy.data.meshes),rigs=len(bpy.data.armatures),
                                   blender=bpy.app.version_string))
    frame(PLAN["primary"])
    save(OUT/"registration.blend")


def save(path):
    need(not path.exists(),"기존 장면을 덮어쓰지 않습니다.")
    out=bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,relative_remap=False)
    need("FINISHED" in out and path.is_file(),"장면 파일 생성 실패")


def load_parts(stop,existing):
    ctx=Assembly(PLAN,stop,existing)
    mods=[]
    for stage in PLAN["stages"]:
        sid=stage["id"]
        path=safe(BASE,"source/"+sid+".py",file=True)
        spec=importlib.util.spec_from_file_location("part_"+sid,path)
        mod=importlib.util.module_from_spec(spec)
        sys.modules[spec.name]=mod
        spec.loader.exec_module(mod)
        mods.append(mod)
        if not existing:
            ctx.stage=stage
            mod.build(ctx)
            bpy.context.view_layer.update()
            need(set(ctx.objects)==set(parts(PLAN,sid)),sid+"에 선언한 부품과 생성한 부품이 다릅니다.")
        if sid==stop:
            break
    if existing:
        ctx.pins=json.loads(bpy.context.scene["d3d_points"])
    else:
        bpy.context.scene["d3d_points"]=json.dumps(ctx.pins)
        bpy.context.scene["d3d_plan"]=digest(PLAN)
    return ctx,mods


def mesh_xyz(ob,dg):
    o=ob.evaluated_get(dg)
    mesh=o.data
    buf=np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get("co",buf.ravel())
    a=np.asarray(o.matrix_world)
    return buf@a[:3,:3].T + a[:3,3]


def inspect(ctx,final):
    scene=bpy.context.scene
    need(scene["d3d_plan"]==digest(PLAN),"장면과 계획 불일치")
    need({o for o in scene.objects if o.type=="MESH"}==set(ctx.objects.values()),"등록되지 않은 메시가 있습니다.")
    need(not [o for o in scene.objects if o.type not in ("CAMERA","ARMATURE","EMPTY","MESH","LIGHT")],
         "최종 결과에 포함할 곡선과 글자는 메시로 변환하세요.")
    need(not [o for o in scene.objects if o.instance_type!="NONE"], "인스턴스는 독립 메시로 변환하세요.")
    need(set(ctx.objects)==set(ctx.parts),"수량 또는 부품 ID 불일치")
    rigs=[o for o in scene.objects if o.type=="ARMATURE"]
    need(len(rigs)<=1 and (not rigs or ctx.rig==rigs[0]),"여러 뼈대 또는 등록되지 않은 뼈대")
    checks=bool(final and PLAN["rig"])
    if final and not PLAN["rig"]:
        need(not rigs,"정적 모델 계획에 리그가 포함돼 있습니다. 가동 검사가 필요합니다.")
    if checks:
        need(len(rigs)==1 and len(ctx.rig.data.bones)>0,"움직이는 모델에는 뼈대가 필요합니다.")
    inspected={}
    dg=bpy.context.evaluated_depsgraph_get()
    for key,o in ctx.objects.items():
        need(o.name==key and o["d3d_group"]==ctx.parts[key]["group"],"부품명 또는 그룹 불일치 "+key)
        mesh=o.data
        need(mesh and len(mesh.polygons)>0 and len(mesh.vertices)>2,key+" 빈 메시")
        need(not o.hide_render and o.visible_get(),key+" 숨겨진 부품")
        need(len(mesh.materials)>0,key+" 재질 누락")
        pos=mesh_xyz(o,dg)
        need(np.isfinite(pos).all(),key+" 잘못된 정점 위치")
        if PLAN["materials"]=="vertex":
            need(mesh.color_attributes.active_color is not None,key+" 활성 정점색 누락")
        size=len(mesh.loop_triangles)
        area=np.empty(size,np.float32)
        mesh.loop_triangles.foreach_get("area",area)
        need(size and bool(np.all(np.isfinite(area)&(area>0))),key+" 면적이 없는 삼각형")
        for uv in mesh.uv_layers:
            a=np.empty((len(mesh.loops),2),np.float32)
            uv.uv.foreach_get("vector",a.ravel())
            need(np.isfinite(a).all(),key+" 잘못된 UV")
        if PLAN.get("uv_required"):
            need(mesh.uv_layers.active is not None,key+" 요구한 UV가 없습니다.")
        skinned=ctx.rig is not None and any(m.type=="ARMATURE" and m.object==ctx.rig and m.show_render and m.show_viewport for m in o.modifiers)
        bones=0
        werr=0.
        if checks:
            need(skinned,key+" 뼈대 연결 누락")
            valid={g.index for g in o.vertex_groups if g.name in ctx.rig.data.bones and ctx.rig.data.bones[g.name].use_deform}
            for v in mesh.vertices:
                vals=[g.weight for g in v.groups if g.group in valid and g.weight>0]
                bones=max(bones,len(vals))
                werr=max(werr,abs(sum(vals)-1.))
            need(bones<=4 and werr<1.e-5,key+" 변형 가중치 오류")
        inspected[key]=dict(group=o["d3d_group"],vertices=len(mesh.vertices),triangles=size,
                            uv_layers=len(mesh.uv_layers),skin=skinned,influences=bones,max_error=werr)
    return dict(parts=inspected,bones=len(ctx.rig.data.bones) if ctx.rig else 0,
                deform_bones=sum(b.use_deform for b in ctx.rig.data.bones) if ctx.rig else 0)

def shown_only(objects,keys):
    for key,o in objects.items():
        o.hide_render=key not in keys
    bpy.context.view_layer.update()


def pose_hash(ctx):
    h=hashlib.sha256()
    dg=bpy.context.evaluated_depsgraph_get()
    if ctx.rig:
        for b in sorted(ctx.rig.evaluated_get(dg).pose.bones,key=lambda b:b.name):
            h.update(b.name.encode("utf8"))
            h.update(np.asarray(b.matrix,dtype="<f4").tobytes())
    for key in sorted(ctx.objects):
        h.update(key.encode("utf8"))
        h.update(np.asarray(mesh_xyz(ctx.objects[key],dg),dtype="<f4").tobytes())
    return h.hexdigest()


def static_hash(ctx):
    h=hashlib.sha256()
    for k in sorted(ctx.objects):
        mesh=ctx.objects[k].data
        pts=np.empty(len(mesh.vertices)*3,np.float32)
        mesh.vertices.foreach_get("co",pts)
        ids=np.empty(len(mesh.loops),np.int32)
        mesh.loops.foreach_get("vertex_index",ids)
        h.update(pts.tobytes());h.update(ids.tobytes())
    return h.hexdigest()


class Poses:
    def __init__(self,ctx,mods):
        self.ctx=ctx
        self.mods=mods
        self.original=static_hash(ctx)
        self.bones=[]
        self.properties=[]
        self.shape=[]
        if ctx.rig:
            for b in ctx.rig.pose.bones:
                self.bones.append((b,b.rotation_mode,b.matrix_basis.copy()))
                for prop in b.keys():
                    if type(b[prop]) in (int,float):
                        self.properties.append((b,prop,b[prop]))
        self.matrices=[(ob,ob.matrix_basis.copy()) for ob in ctx.objects.values()]
        for ob in ctx.objects.values():
            if ob.data.shape_keys:
                self.shape.extend((k,k.value) for k in ob.data.shape_keys.key_blocks[1:])
        self.home=pose_hash(ctx)

    def apply(self,key):
        ctx=self.ctx
        for b,mode,mat in self.bones:
            b.rotation_mode=mode
            if b.matrix_basis!=mat:
                b.matrix_basis=mat.copy()
        for b,n,v in self.properties:
            b[n]=v
        for k,v in self.shape:
            k.value=v
        for ob,b in self.matrices:
            if ob.matrix_basis!=b:
                ob.matrix_basis=b.copy()
        if key!="rest":
            for mod in self.mods:
                if hasattr(mod,"pose"):
                    mod.pose(ctx,key)
        if ctx.rig:
            ctx.rig.update_tag()
        bpy.context.view_layer.update()
        need(self.original==static_hash(ctx),"자세 함수가 기준 메시를 바꿨습니다.")
        need(set(ctx.objects.values())=={o for o in bpy.context.scene.objects if o.type=="MESH"},"자세 중 부품이 교체됐습니다.")
        if key=="rest":
            need(self.home==pose_hash(ctx),"기본 자세로 복귀하지 않았습니다.")


def image(cam,path,w,h,quality="16",studio=False):
    sc=bpy.context.scene
    sc.camera=cam
    sc.render.resolution_x=w
    sc.render.resolution_y=h
    sc.render.resolution_percentage=100
    sc.render.filepath=str(path)
    flat(sc.display.shading)
    if studio:
        sc.display.shading.light='STUDIO'
        sc.display.shading.show_specular_highlight=False
        sc.display.shading.show_cavity=True
    sc.display.render_aa=quality
    bpy.context.view_layer.update()
    result=bpy.ops.render.render(write_still=True)
    need("FINISHED" in result and path.is_file(),"렌더 실패 "+path.name)
    return sha(path)


def mark_points(ctx,v,cam,visible):
    dep=bpy.context.evaluated_depsgraph_get()
    points={}
    for point in v["landmarks"]:
        active=ordered(PLAN)
        if active.index(point.get("stage", "assembly"))>active.index(ctx.stage["id"]):
            continue
        name=point["id"]
        need(name in ctx.pins,"필수 기준점 누락 "+name)
        target=ctx.pins[name]
        if "part" in target:
            key=target["part"]
            need(key in visible,key+" 기준점 부품이 숨겨져 있습니다.")
            obj=ctx.objects[key].evaluated_get(dep)
            vertex=target["vertex"]
            pt=obj.matrix_world.translation if vertex is None else obj.matrix_world@obj.data.vertices[vertex].co
        else:
            e=ctx.rig.evaluated_get(dep)
            pt=e.matrix_world@getattr(e.pose.bones[target["bone"]],target["end"])
        uv=world_to_camera_view(bpy.context.scene,cam,pt)
        need(uv.z>0 and all(math.isfinite(x) for x in uv),"카메라 뒤의 기준점 "+name)
        points[name]=[round(uv.x*v["crop"][2],5),round((1.-uv.y)*v["crop"][3],5)]
    return points


def snapshots(ctx,state,d,stage):
    book=read(BASE,"review_lock.json")
    photos={}
    for key in stage["views"]:
        v=VIEWS[key]
        state.apply(v["pose"])
        cam=frame(key)
        targets=shown(ctx.parts,v)
        def shoot(members,name):
            shown_only(ctx.objects,members)
            h1=pose_hash(ctx)
            need(record(cam)==book["cameras"]["views"][key],key+" 등록된 카메라가 바뀌었습니다.")
            fn=d/(name+".png")
            pixels=image(cam,fn,*v["crop"][2:])
            need(record(cam)==book["cameras"]["views"][key] and h1==pose_hash(ctx), key+" 촬영 중 자세 또는 시점 변경")
            observed=sorted(o["d3d_part"] for o in bpy.context.scene.objects if o.type=="MESH" and not o.hide_render)
            need(observed==members,key+" 표시 목록이 다릅니다.")
            return dict(sha256=pixels,visible=observed,pose=h1,camera=record(cam))
        row=shoot(targets,key)
        row["landmarks"]=mark_points(ctx,v,cam,targets)
        added=shown(ctx.parts,v,restored=True)
        if v["restore"] and added!=targets:
            restore=shoot(added,key+"_restored")
            need(restore["pose"]==row["pose"] and restore["camera"]==row["camera"],key+" 복원 시 포즈 변경")
            row["restored"]=restore
        photos[key]=row
    shown_only(ctx.objects,ctx.objects)
    state.apply("rest")
    write(d/"shots.json",photos)


def boundaries(objects):
    dg=bpy.context.evaluated_depsgraph_get()
    a=[mesh_xyz(o,dg) for o in objects]
    low=np.min([p.min(0) for p in a],axis=0)
    high=np.max([p.max(0) for p in a],axis=0)
    center=(low+high)*.5
    # 전체 회전에 하나의 배율을 적용한다. 기준 카메라와는 독립적인 관찰용 창이다.
    span=max(np.linalg.norm(q-center,axis=1).max() for q in a)*2.17
    return center.tolist(),float(span)


def orbit(objects,d,angles,*,geometry=False,span=None):
    camera=object_in("QA_Orbit",bpy.data.cameras.new("QA_Orbit"),True,"Cameras")
    c,size=span or boundaries(objects)
    result={}
    for name,yaw,elevation in angles:
        orient(camera,yaw,elevation,c,size)
        result[name]=image(camera,d/(name+".png"),720,720,"8",studio=geometry)
    bpy.data.cameras.remove(camera.data,do_unlink=True)
    return result


def contact(ctx,tests):
    """사전에 정한 부품쌍의 평가 메시를 사용한다. 원하는 접합까지 무조건 충돌로 다루지 않는다."""
    if not tests:
        return {}
    mem={}
    def surface(name):
        if name not in mem:
            dg=bpy.context.evaluated_depsgraph_get()
            ob=ctx.objects[name]
            pts=mesh_xyz(ob,dg)
            fs=[tuple(f.vertices) for f in ob.evaluated_get(dg).data.polygons]
            mem[name]=BVHTree.FromPolygons(pts.tolist(),fs)
        return mem[name]
    result={}
    for a,b in tests:
        result[a+"/"+b]=len(surface(a).overlap(surface(b)))
    return result


def observations(ctx,state,out,final):
    labels=[("angle_%03d"%i,i,3.) for i in range(0,360,15)] if final else [("left_oblique",-43,4),("right_oblique",47,3)]
    result=orbit(ctx.objects.values(),out,labels)
    result.update(orbit(ctx.objects.values(),out,[("clay_high",-35,27),("clay_low",38,-18)],geometry=True))
    motions={}
    hits={}
    groups=PLAN.get("clearance",[]) if final else []
    if final:
        hits["rest"]=contact(ctx,groups)
        for key in PLAN["probes"]:
            state.apply(key)
            moved=pose_hash(ctx)
            dg=bpy.context.evaluated_depsgraph_get()
            actual={name:mesh_xyz(o,dg) for name,o in ctx.objects.items()}
            hits[key]=contact(ctx,groups)
            result.update(orbit(ctx.objects.values(),out,[("motion_"+key,28,4)]))
            state.apply("rest")
            dg=bpy.context.evaluated_depsgraph_get()
            delta=max(float(np.linalg.norm(mesh_xyz(o,dg)-actual[k],axis=1).max())
                      for k,o in ctx.objects.items())
            motions[key]={"pose":moved,"change_m":delta,"returns":pose_hash(ctx)==state.home}
    return {"inspection":result,"poses":motions,"intersections":hits}


def viewport(ctx):
    cam=frame(PLAN["primary"])
    center,span=boundaries(ctx.objects.values())
    for screen in bpy.data.screens:
        if screen.name not in ("Layout","Modeling","Animation"):
            continue
        for area in screen.areas:
            if area.type!="VIEW_3D":
                continue
            sp=area.spaces.active
            sp.shading.type='SOLID'
            flat(sp.shading)
            sp.overlay.show_overlays=False
            sp.region_3d.view_perspective='ORTHO'
            sp.region_3d.view_rotation=cam.rotation_euler.to_quaternion()
            sp.region_3d.view_location=Vector(center)
            sp.region_3d.view_distance=span*1.25
    bpy.context.scene.render.filepath="//previews/view_"

def study():
    sid=OPTIONS[0]
    final=sid=="assembly"
    reset_scene()
    cameras()
    frozen()
    ctx,mods=load_parts(sid,False)
    frozen()
    if sid in ("head", "assembly") and PLAN.get("gaze", {}).get("mode") == "rigid":
        from scripts.gaze.blender import check as check_gaze
        check_gaze(ctx)
    inventory=inspect(ctx,final)
    viewport(ctx)
    save(OUT/"candidate.blend")
    state=Poses(ctx,mods)
    snapshots(ctx,state,OUT,ctx.stage)
    measured=observations(ctx,state,OUT,final)
    frozen()
    write(OUT/"measurements.json",{**measured,"inventory":inventory,"rest":state.home})


def reopen():
    # 저장된 재질·부품·스킨과 등록 카메라로 다시 촬영한다.
    bpy.context.preferences.filepaths.save_version=0
    frozen()
    ctx,mods=load_parts("assembly",True)
    info=inspect(ctx,True)
    from scripts.handoff import active, OPTICS
    stored={}
    if active(PLAN):
        from scripts.active_proof import native
        stored=dict(native=sha(Path(bpy.data.filepath)),
                    actions=native(bpy.context.scene,ctx.rig,read(BASE,OPTICS)["clip"]))
    state=Poses(ctx,mods)
    only="orbit-only" in OPTIONS
    if only:
        shown_only(ctx.objects,ctx.objects)
        state.apply("rest")
    else:
        snapshots(ctx,state,OUT,ctx.stage)
    frozen()
    support=boundaries(ctx.objects.values())
    if not only:
        orbit(ctx.objects.values(),OUT,[("exchange_front",0,0),("exchange_side",90,0),("exchange_back",180,0)],span=support)
    write(OUT/"reopen.json",{"inventory":info,"support":support,"rest":state.home,**stored})
    if only or "video" in OPTIONS:
        folder=OUT/"frames"
        folder.mkdir()
        cam=object_in("QA_Spin",bpy.data.cameras.new("QA_Spin"),True,"Cameras")
        scene=bpy.context.scene
        scene.render.film_transparent=False
        for i in range(144):
            orient(cam,360*i/144,3.,*support)
            image(cam,folder/("%04d.png"%i),960,960,"8")
        scene.render.film_transparent=True
        bpy.data.cameras.remove(cam.data,do_unlink=True)
        if only:
            return
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in ctx.objects.values():
        ob.select_set(True)
    if ctx.rig:
        ctx.rig.select_set(True)
        bpy.context.view_layer.objects.active=ctx.rig
    else:
        bpy.context.view_layer.objects.active=next(iter(ctx.objects.values()))
    glb=OUT/"asset.glb"
    done=bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB",use_selection=True,
                    export_cameras=False, export_lights=False, export_extras=True, export_yup=True,
                    export_skins=True, export_influence_nb=4, export_def_bones=False, export_morph=True,
                    export_apply=False, export_normals=True, export_texcoords=True, export_animations=True,
                    export_vertex_color='ACTIVE',export_materials='EXPORT')
    need("FINISHED" in done and glb.is_file(),"GLB 내보내기 실패")


def roundtrip():
    sc=reset_scene()
    path=safe(OUT,"asset.glb",file=True)
    info=read(OUT,"reopen.json")
    op=bpy.ops.import_scene.gltf(filepath=str(path),import_pack_images=True,disable_bone_shape=True)
    need("FINISHED" in op,"GLB 재가져오기 실패")
    sc.frame_set(0)
    for o in sc.objects:
        if o.animation_data:
            o.animation_data.action=None
        if o.type=="ARMATURE":
            for b in o.pose.bones:
                b.matrix_basis=Matrix.Identity(4)
    bpy.context.view_layer.update()
    meshes=[o for o in sc.objects if o.type=="MESH"]
    armatures=[o for o in sc.objects if o.type=="ARMATURE"]
    need(not [o for o in sc.objects if o.type in ("CAMERA","LIGHT") or o.name.startswith("REF_")],
         "교환본에 카메라·조명·원화 혼입")
    ids=[o.get("d3d_part",o.name) for o in meshes]
    need(len(ids)==len(set(ids)) and set(ids)==set(info["inventory"]["parts"]),"GLB 부품 ID 또는 수량 불일치")
    if PLAN["rig"]:
        need(len(armatures)==1 and all(any(m.type=='ARMATURE' and m.object==armatures[0]
             for m in o.modifiers) for o in meshes),"GLB 스킨 누락")
    for key,ob in zip(ids,meshes):
        if info["inventory"]["parts"][key]["uv_layers"]:
            need(ob.data.uv_layers.active is not None,key+" GLB UV 누락")
        if PLAN["materials"]=="vertex":
            need(ob.data.color_attributes.active_color is not None,key+" GLB 색 누락")
    orbit(meshes,OUT,[("glb_front",0,0),("glb_side",90,0),("glb_back",180,0)],span=info["support"])
    write(OUT/"roundtrip.json",dict(meshes=len(meshes),parts=sorted(ids),
         bones=sum(len(o.data.bones) for o in armatures),triangles=sum(len(o.data.loop_triangles) for o in meshes),
         actions=sorted(a.name for a in bpy.data.actions),morphs={k:[b.name for b in ob.data.shape_keys.key_blocks[1:]]
            for k,ob in zip(ids,meshes) if ob.data.shape_keys}))


if __name__=="__main__":
    {"lock":make_lock,"stage":study,"reopen":reopen,"roundtrip":roundtrip}[TASK]()
    print("OK",TASK,flush=True)
