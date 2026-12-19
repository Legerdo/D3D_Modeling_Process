"""독립된 Blender 프로세스에서 전체 관절의 자세·가동 축·단면을 측정한다.

blender -b --factory-startup --disable-autoexec MODEL.blend --python-exit-code 1 -P joint_probe.py -- native CONFIG OUTPUT
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P joint_probe.py -- glb CONFIG OUTPUT MODEL.glb
"""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import hashlib,json,math,re,time
from math import radians,sin,cos,pi
import bpy
from mathutils import Quaternion, Vector, Matrix
from mathutils.kdtree import KDTree
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from joint_math import angle, direction_angle, signed_twist, unit, require, band_stats, compare_band, limits_for


def load(path):
    return Path(path).read_text(encoding="utf-8-sig")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def path_id(txt):
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,48}",txt) and txt.split(".")[0].upper() not in
            {"CON","PRN","NUL","AUX",*(x+str(i) for x in ("LPT","COM") for i in range(1,10))},"파일 ID 오류 "+txt)
    return txt


def vertices(o,dep):
    actual=o.evaluated_get(dep)
    v=np.empty((len(actual.data.vertices),3),np.float32)
    actual.data.vertices.foreach_get("co",v.ravel())
    a=np.asarray(actual.matrix_world)
    return v@a[:3,:3].T+a[:3,3]


def open_rig(mode,asset):
    require(bpy.app.background,"백그라운드 전용")
    if mode=="glb":
        require(not bpy.data.filepath,"교환본 검사는 빈 프로세스에서 시작합니다.")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.render.fps=24
        status=bpy.ops.import_scene.gltf(filepath=str(asset),import_pack_images=True,disable_bone_shape=True)
        require("FINISHED" in status,"GLB 읽기 실패")
    else:
        require(mode=="native" and bpy.data.filepath,"지정한 BLEND를 먼저 여세요.")
    sc=bpy.context.scene
    rigs=[o for o in sc.objects if o.type=="ARMATURE"]
    require(len(rigs)==1,"이 검사는 한 조립체의 단일 뼈대를 사용합니다.")
    return sc,rigs[0]


class Probe:
    def __init__(self,mode,profile_file,out,asset):
        self.mode=mode
        self.out=out
        self.asset=asset
        self.file=profile_file
        self.profile=p=json.loads(load(profile_file))
        self.sc, self.rig=open_rig(mode,asset)
        self.names=p.get("aliases",{}) if mode=="glb" else {}
        self.mesh_names=p.get("mesh_aliases",{}) if mode=="glb" else {}
        self.obs={o.name:o for o in self.sc.objects if o.type=="MESH"}
        self.fixed=p.get("exceptions",{})
        self.bones=self.rig.pose.bones
        self.tests=p["joints"]
        self.parts=p.get("bands",{})
        self.data={}
        self.base={}
        self.geom={}
        self.pos={}
        self.kd={}
        self.reference={}
        self.snapshots=[]
        self.start=time.perf_counter()
        self.dmax=0.
        self.actions=list(bpy.data.actions)
        self.animated_keys=[]
        if self.rig.animation_data:
            self.rig.animation_data.action=None
        if mode=="glb":
            for ob in self.obs.values():
                if ob.animation_data:ob.animation_data.action=None
                if ob.data.shape_keys:
                    keys=ob.data.shape_keys
                    if keys.animation_data and keys.animation_data.action:
                        self.animated_keys.append((keys,keys.animation_data.action,keys.animation_data.action_slot))
                        keys.animation_data.action=None
                    for item in keys.key_blocks[1:]:item.value=0.
        self.sc.render.fps=p.get("fps",24)
        self.sc.frame_set(0 if mode=="glb" else 1)
        self.reset()
        self.update()
        self.orig={b.name:b.matrix.copy() for b in self.bones}
        self.rest_world=self.rig.matrix_world.copy()
        self.anchor={k:self.head(k) for k in self.tests}
        self.signature=self.digest_pose()
        self.names_are_complete()
        self.capture_rest()
        self.setup_camera()

    def names_are_complete(self):
        require(len(self.tests)>0,"관절별 시험 항목이 없습니다.")
        covered={self.alias(k) for k in self.tests}
        require(len(covered)==len(self.tests),"관절 별칭 중복")
        missing=set(self.bones.keys())-covered
        unknown=[]
        for n in missing:
            if n not in self.fixed and n not in {self.alias(k) for k in self.fixed}:unknown.append(n)
        require(not unknown,"프로파일에 없는 관절 "+", ".join(sorted(unknown)))
        for k,note in self.fixed.items():
            require(k not in self.tests and isinstance(note,str) and len(note.strip())>=4,"제외 근거 누락")
        require(self.profile.get("fps",24)>0,"재생 속도를 확인하세요.")
        self.requested=set()
        for clip in self.profile.get("clips",[]):
            code=path_id(clip["id"]).lower()
            require(code not in self.requested,"동작 ID 중복")
            self.requested.add(code)
            require(clip.get("samples",2)>=2 and (not clip.get("images") or clip.get("views")),"동작 표본·확대 구도 누락")
        for joint,config in self.tests.items():
            tests=config["axes"]
            require(config["mode"] in ("skin","rigid","helper") and tests,"관절 분류·축 누락 "+joint)
            require(config["mode"]!="skin" or config.get("bands"),"변형 단면 누락 "+joint)
            require(config.get("witness") or config["mode"]=="helper","표면 반응을 확인할 부품이 필요합니다. "+joint)
            if config["mode"]!="skin":
                require(len(config.get("reason","").strip())>=4,"분류 근거 필요 "+joint)
            for band in config.get("bands",[]):
                require(band in self.parts,"알 수 없는 단면 "+band)
            for axis in tests:
                code=path_id(axis["id"])
                require(code.lower() not in self.requested,"중복 시험 ID "+code)
                self.requested.add(code.lower())
                v=unit(axis["vector"])
                require(v.shape==(3,),"축 방향 오류")
                lo,hi=axis["limit"]
                samples=axis["sample"]
                require(-180<lo<=0<=hi<180 and lo<hi and len(set(samples))>=3 and 0 in samples and
                        all(math.isfinite(n) and lo<=n<=hi for n in samples),"각도 설정 오류 "+code)
                if axis.get("images"):
                    require(set(axis["images"]).issubset(samples) and config.get("view",{}).get("parts"),"촬영값·부품 누락 "+code)
                require(any(0<abs(t)<max(map(abs,samples)) for t in samples) or
                        any(t<0 for t in samples) and any(t>0 for t in samples),"중간값 또는 양방향 검사 누락 "+code)

    def alias(self,k):
        return self.names.get(k,k)

    def get(self,k):
        return self.bones[self.alias(k)]

    def mesh(self,k):
        name=self.mesh_names.get(k,k)
        if name in self.obs:return self.obs[name]
        candidates=[o for o in self.obs.values() if o.data.name==name or o.get("d3d_part")==name]
        require(len(candidates)==1,"교환본 부품의 명칭이나 별칭을 확인하세요. "+k)
        return candidates[0]

    def head(self,k):
        return np.asarray(self.rig.matrix_world@self.get(k).head,dtype=float)

    def reset(self):
        for b in self.bones:
            b.matrix_basis=Matrix.Identity(4)

    def update(self):
        self.rig.update_tag()
        bpy.context.view_layer.update()
        self.dep=bpy.context.evaluated_depsgraph_get()
        self.pos.clear()

    def coords(self,k):
        if k not in self.pos:self.pos[k]=vertices(self.mesh(k),self.dep)
        return self.pos[k]

    def digest_pose(self):
        return np.asarray([v for b in self.bones for row in b.matrix for v in row])

    def world_delta(self,b):
        now=(self.rig.matrix_world@b.matrix).to_quaternion()
        before=(self.rest_world@self.orig[b.name]).to_quaternion()
        return (now@before.inverted()).normalized()

    def delta(self,b,ref=None):
        world=self.world_delta(b)
        parent=self.get(ref) if ref else b.parent
        if parent:world=self.world_delta(parent).inverted()@world
        return world.normalized()

    def set_angle(self,joint,axis,amount):
        b=self.get(joint)
        base=(self.rest_world@self.orig[b.name]).to_quaternion()
        local=base.inverted()@Vector(axis).normalized()
        # 휴식축을 월드 좌표에서 지정하면 GLB의 본 롤이 달라도 같은 방향으로 움직인다.
        q=Quaternion(local,radians(amount))
        b.matrix_basis=q.to_matrix().to_4x4()

    def band_rows(self,label,band):
        pieces=[]
        for block in band["sections"]:
            k=block["mesh"]
            if "indices" in block:
                ids=np.asarray(block["indices"],dtype=int)
            else:
                first=block.get("start",0);count=block["count"];rows=block["rows"]
                stride=block.get("stride",count)
                ids=first+np.asarray(rows,dtype=int)[:,None]*stride+np.arange(count)
            require(ids.ndim==2 and ids.size>0 and ids.min()>=0,"단면 목록 오류")
            if self.mode=="native":
                q=self.coords(k)[ids]
                pieces.append((k,ids,q))
            else:
                src=self.reference[label][len(pieces)]
                require(src["mesh"]==k,"단면 부품 불일치")
                q=np.asarray(src["world"],dtype=float)
                require(q.shape==(*ids.shape,3),"단면 크기 변경")
                if k not in self.kd:
                    pts=self.coords(k)
                    tree=KDTree(len(pts))
                    for j,v in enumerate(pts):tree.insert(v,j)
                    tree.balance()
                    self.kd[k]=tree
                flat=[]
                for pt in q.reshape(-1,3):
                    _,idx,dist=self.kd[k].find(pt)
                    self.dmax=max(self.dmax,dist)
                    flat.append(idx)
                mapped=np.asarray(flat,dtype=int).reshape(ids.shape)
                require(all(len(set(r))==len(r) for r in mapped),"교환본에서 서로 다른 표본점이 합쳐짐 "+label)
                pieces.append((k,mapped,q))
        return pieces

    def capture_rest(self):
        if self.mode=="glb":
            base=json.loads(load(self.out/"correspondence.json"))
            require(base["profile"]==sha(self.file),"프로파일이 바뀌었습니다.")
            self.reference=base["bands"]
            for k,v in self.anchor.items():
                require(np.linalg.norm(v-np.asarray(base["heads"][k]))<self.profile.get("match_m",.0001),
                        k+" 교환본 관절의 휴식 위치 불일치")
        for label,band in self.parts.items():
            pieces=self.band_rows(label,band)
            self.data[label]=[(k,ids) for k,ids,_ in pieces]
            if self.mode=="native":
                self.reference[label]=[dict(mesh=k,world=q.tolist()) for k,ids,q in pieces]
            self.base[label]=band_stats(self.sample(label))
        require(self.dmax<=self.profile.get("match_m",.0001),f"휴식 정점의 대응 오차 {self.dmax} m")
        if self.mode=="native":
            (self.out/"correspondence.json").write_text(json.dumps(dict(profile=sha(self.file),heads={k:q.tolist() for k,q in self.anchor.items()},
                    bands=self.reference),separators=(",",":"),allow_nan=False),"utf8")

    def sample(self,label):
        return np.vstack([self.coords(k)[ix] for k,ix in self.data[label]])

    def measure(self,labels):
        return {k:compare_band(self.base[k],band_stats(self.sample(k)),limits_for(self.profile,self.parts[k])) for k in labels}

    def monitor(self):
        result={}
        for k,m in self.profile.get("monitor",{}).items():
            typ=m["type"]
            if typ=="twist":
                value=signed_twist(self.delta(self.get(m["bone"]),m.get("reference")),m["axis"])
            else:
                pts=[self.head(b) for b in m["nodes"]]
                a=pts[1]-pts[0]
                if typ=="bend":
                    value=angle(a,pts[2]-pts[1])
                else:
                    axis=Vector(m["axis"])
                    if m.get("reference"):
                        axis=self.world_delta(self.get(m["reference"]))@axis
                    if typ=="inclination":value=direction_angle(a,axis)
                    elif typ=="offset_mm":value=1000*float(a@unit(axis))
                    elif typ=="deviation":value=angle(a,axis)
                    else:raise ValueError("알 수 없는 방향 검사 "+typ)
            result[k]=value
        return result
    def violations(self,monitor):
        failed=[]
        for name,item in self.profile.get("monitor",{}).items():
            if "limit" in item:
                lo,hi=item["limit"]
                if monitor[name] is None or not lo-.01<=monitor[name]<=hi+.01:failed.append(name)
        return failed

    def setup_camera(self):
        sc=self.sc
        sc.render.engine="BLENDER_WORKBENCH"
        sc.view_settings.view_transform='Standard'
        sc.render.resolution_percentage=100
        sc.render.resolution_x=416;sc.render.resolution_y=370
        sc.render.film_transparent=False
        sc.render.image_settings.file_format="PNG"
        sc.render.dither_intensity=0
        sc.display.render_aa='5'
        sh=sc.display.shading
        sh.color_type='SINGLE'
        sh.single_color=(.46,.515,.63)
        sh.light='STUDIO';sh.studio_light='paint.sl'
        sh.show_object_outline=False
        sh.show_shadows=False
        sh.show_cavity=True
        sh.show_specular_highlight=False
        sh.show_backface_culling=True
        sc.world=bpy.data.worlds.new("Joint study")
        sc.world.color=(.91,.91,.91)
        cam=bpy.data.objects.new("JOINT_QA",bpy.data.cameras.new("JOINT_QA"))
        sc.collection.objects.link(cam)
        sc.camera=cam
        cam.data.type="ORTHO"
        cam.data.clip_start=.001;cam.data.clip_end=1000.
        self.cam=cam
        folder=self.out/(self.mode+"_shots")
        folder.mkdir(exist_ok=True)
        self.images=folder

    def shoot(self,description,code):
        if not description:return
        path_id(code)
        meshes=set(self.mesh(k).name for k in description["parts"])
        for ob in self.obs.values():ob.hide_render=ob.name not in meshes
        center=Vector(self.head(description["center"]))+Vector(description.get("offset",[0,0,0]))
        a,e=map(radians,description["angle"])
        self.cam.rotation_euler=(pi/2-e,0,a)
        self.cam.data.ortho_scale=description["span"]
        self.cam.location=center+self.cam.rotation_euler.to_matrix()@Vector((0,0,max(1.,description["span"]*4)))
        photo=self.images/(code+".png")
        self.sc.render.filepath=str(photo)
        bpy.context.view_layer.update()
        result=bpy.ops.render.render(write_still=True)
        require("FINISHED" in result and photo.is_file(),"관절 확대 촬영 실패")
        self.snapshots.append([photo.relative_to(self.out).as_posix(),sha(photo)])

    def manual(self):
        rows=[]
        for joint,spec in self.tests.items():
            for axis in spec["axes"]:
                vector=axis["vector"]
                code=axis["id"]
                samples=[]
                baseline=None
                for i,amount in enumerate(axis["sample"]):
                    self.reset()
                    self.set_angle(joint,vector,amount)
                    self.update()
                    actual=signed_twist(self.delta(self.get(joint)),vector)
                    q=self.measure(spec.get("bands",[]))
                    lo,hi=axis["limit"]
                    flags=[]
                    if actual is None or not lo-.01<=actual<=hi+.01:flags.append("axis_limit")
                    if actual is None or abs(actual-amount)>axis.get("error",.5):flags.append("unreached")
                    if any(v["flags"] for v in q.values()):flags.append("volume")
                    test={"input":amount,"observed":actual,"bands":q,"flags":flags}
                    if self.profile.get("monitor"):
                        values=self.monitor()
                        bad=self.violations(values)
                        if axis.get("monitor") or bad:test["monitor"]=values
                        flags.extend(bad)
                    if spec.get("witness"):
                        # 뼈의 회전과 표면 반응을 구분한다. 빈 그룹의 회전만으로는 충분하지 않다.
                        if baseline is None:
                            self.reset();self.update()
                            baseline=[self.coords(k).copy() for k in spec["witness"]]
                            self.set_angle(joint,vector,amount);self.update()
                        move=max(float(np.linalg.norm(self.coords(k)-x,axis=1).max()) for k,x in zip(spec["witness"],baseline))
                        test["displacement_mm"]=move*1000.
                        if abs(amount)>1. and move<1.e-7:flags.append("no_skin_response")
                    if amount in axis.get("images",[]):
                        label=code+"_"+str(i)
                        self.shoot(spec["view"],label)
                        test["shot"]=label
                    samples.append(test)
                self.reset();self.update()
                drift=float(np.max(np.abs(self.digest_pose()-self.signature)))
                residual=0.
                if baseline is not None:
                    residual=max(float(np.linalg.norm(self.coords(k)-x,axis=1).max()) for k,x in zip(spec["witness"],baseline))
                rows.append(dict(bone=joint,id=code,kind=spec["mode"],limit=axis["limit"],samples=samples,
                                 drift=drift,return_mm=1000*residual,passed=drift<1.e-5 and residual<.00001 and not any(s["flags"] for s in samples)))
        return rows

    def clip(self,entry):
        name=entry[self.mode] if self.mode in entry else entry["name"]
        candidates=[a for a in self.actions if a.name==name]
        require(len(candidates)==1,"동작을 찾을 수 없습니다. "+name)
        action=candidates[0]
        self.rig.animation_data_create()
        self.rig.animation_data.action=action
        if hasattr(action,"slots") and action.slots:
            slots=[s for s in action.slots if s.target_id_type=="OBJECT"]
            if slots:self.rig.animation_data.action_slot=slots[0]
        for keys,animated,slot in self.animated_keys:
            if animated==action:
                keys.animation_data.action=action
                keys.animation_data.action_slot=slot
        begin,end=[float(v) for v in action.frame_range]
        frames=entry.get("samples",int(round(end-begin))+1)
        require(frames>=2 and end>begin,"동작 길이 오류")
        sequence=[]
        for i in range(frames):
            t=begin+i*(end-begin)/(frames-1)
            self.sc.frame_set(int(math.floor(t)),subframe=t-math.floor(t))
            self.update()
            m=self.monitor()
            flags=self.violations(m)
            q=self.measure(entry.get("bands",list(self.parts)))
            if any(v["flags"] for v in q.values()):flags.append("volume")
            rotation=float(np.max(np.abs(self.digest_pose()-self.signature)))
            if entry.get("cycle") and i in (0,frames-1) and rotation>1.e-4:flags.append("return")
            if i in entry.get("images",[]):
                for index,view in enumerate(entry["views"]):
                    self.shoot(view,entry["id"]+"_"+str(index)+"_"+str(i))
            sequence.append(dict(index=i,frame=t,seconds=(t-begin)/self.sc.render.fps,
                                 monitor=m,bands=q,flags=flags,change=rotation))
        self.rig.animation_data.action=None
        self.reset();self.update()
        require(max(f["change"] for f in sequence)>1.e-5,name+" 동작이 평가되지 않았습니다.")
        return {"id":entry["id"],"action":name,"sequence":sequence,"passed":not any(r["flags"] for r in sequence)}

    def run(self):
        home=self.monitor()
        outside=self.violations(home)
        rows=self.manual()
        seq=[self.clip(x) for x in self.profile.get("clips",[])]
        data=dict(version=1,target=self.mode,source=sha(self.asset),profile=sha(self.file),
                  axes=rows,clips=seq,neutral=home,bones=len(self.tests),listed_exceptions=self.fixed,
                  correspondence_max_mm=self.dmax*1e3,images=self.snapshots,
                  neutral_flags=outside,passed=not outside and all(r["passed"] for r in rows) and all(s["passed"] for s in seq))
        out=self.out/(self.mode+".json")
        out.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False),"utf8")
        print("JOINT",self.mode,len(self.tests),"bones",len(rows),"axes",sum(len(r["samples"]) for r in rows),
              "samples",sum(not r["passed"] for r in rows),"flagged axes",len(seq),"clips",round(time.perf_counter()-self.start,2),flush=True)


if __name__=="__main__":
    mode,config,folder,*rest=sys.argv[sys.argv.index("--")+1:]
    location=Path(folder)
    location.mkdir(exist_ok=True,parents=True)
    Probe(mode,Path(config),location,Path(rest[0] if rest else bpy.data.filepath)).run()
