"""중립 리그의 실제 팔·다리 길이와 신발 접지면에서 별도 동작 Action을 굽는다."""
from pathlib import Path
from math import cos, radians, sin
import json

import numpy as np
from mathutils import Quaternion, Vector
import bpy

from .strides import gesture, LENGTHS, LABELS

X, Y, Z = (1.,0.,0.), (0.,1.,0.), (0.,0.,1.)
SIDES = (("l", 1), ("r", -1))


def rot(axis, degrees):
    return Quaternion(axis, radians(degrees))


def point_array(obj):
    raw = np.empty(len(obj.data.vertices)*3,dtype="f4")
    obj.data.vertices.foreach_get("co", raw)
    transform = np.asarray(obj.matrix_world)
    return raw.reshape(-1,3) @ transform[:3,:3].T + transform[:3,3]


def _knee(start, end, a, b, pole):
    """두 관절의 교차원에서 원래 무릎 앞방향에 가까운 해를 택한다."""
    line = end-start
    length = line.length
    if not abs(a-b) < length < a+b+.00001:
        raise ValueError("무릎의 두 뼈가 발 목표에 닿지 않습니다. "+str((length,a,b)))
    distance = (length*length + a*a - b*b)/(2.*length)
    direction = line.normalized()
    side = (pole-direction*direction.dot(pole)).normalized()
    return start+direction*distance+side*max(0., a*a-distance*distance)**.5


class Stride:
    """리그 공간에 누적 회전을 정한 뒤 각 본의 실제 나머지 축으로 되돌린다."""

    def __init__(self, ctx, config, ground, *, reference_points=None):
        self.rig = ctx.rig
        self.cfg = config
        self.bones = self.rig.data.bones
        self.rest = {b.name:b.matrix_local.to_quaternion() for b in self.bones}
        self.leg = {}
        self.ground = {}
        self.neutral_level={}
        self.delta = {}
        self.abduction=[]
        self.elbows=[]
        self.seated=[]
        self.seat_layers={}
        self.root = self.cfg.get("root","Root")
        self.pelvis = self.cfg.get("hips","pelvis")
        self.scaler = self.rig.matrix_world.to_scale()
        if max(abs(x-1.) for x in self.scaler)>.0001:
            raise ValueError("동작 구성 전에 리그 축척을 미터로 통일하세요.")
        inv = np.asarray(self.rig.matrix_world.inverted())
        if reference_points is None:
            sole=np.vstack([point_array(ctx.objects[k]) for k in ground["parts"]])
        else:
            # 조형 전 예측에만 제공한다. 납품 동작은 현재 장면의 실제 신발을 사용한다.
            sole=np.asarray(reference_points,dtype=float)
            if sole.ndim!=2 or sole.shape[1]!=3 or not np.isfinite(sole).all():
                raise ValueError("신발 참고 좌표를 확인하세요.")
        sole = sole @ inv[:3,:3].T + inv[:3,3]
        self.floor = ground.get("plane_m",0.)
        for k,s in SIDES:
            a = self.head("thigh_"+k)
            b = self.head("calf_"+k)
            c = self.head("foot_"+k)
            self.leg[k] = ((b-a).length,(c-b).length)
            platform = sole[sole[:,0]*s > 0.]
            if not len(platform):
                raise ValueError("양발 밑창을 확인하세요.")
            self.ground[k] = platform - np.array(c)
            # 좌우 밑창이 원래 맞춰진 허용 높이를 저장한다. 거의 편 다리에서 작은 높이 변화도
            # 정지한 무릎을 눈에 띄게 꺾을 수 있으므로 0을 새 발목 목표로 강제하지 않는다.
            offset=float(platform[:,2].min()-self.floor)
            if abs(offset)*1000.>min(1.6,float(ground["tolerance_mm"]))+.0001:
                raise ValueError(k+" 중립 밑창이 등록한 접지 범위를 벗어났습니다.")
            self.neutral_level[k]=offset
        self.length = sum(sum(v) for v in self.leg.values())/2.
        self.span = self.length
        self.home = self.head(self.pelvis)

    def head(self, name):
        return self.bones[name].head_local.copy()

    def world(self, name):
        if name is None:
            return Quaternion()
        if name.name in self.delta:
            return self.delta[name.name]
        return self.world(name.parent)

    def set(self, name, desired):
        self.delta[name] = desired.normalized()

    def additive(self, name, local):
        if name in self.bones:
            self.set(name, self.world(self.bones[name].parent) @ local)

    def shoe(self, k, sign, target):
        ankle = self.head("foot_"+k)
        pts = self.ground[k]
        scale = self.length
        rotation = rot(Z,target.yaw) @ rot(X,target.pitch)
        pos = ankle+Vector((sign*target.side,-target.forward,0.))*scale
        local = np.asarray(rotation.to_matrix())
        minz = float(np.min(pts@local[2]))
        pos.z = self.floor+self.neutral_level[k]-minz + target.above*scale
        if target.pivot:
            length = pts[:,1]
            pivot = float(np.min(length)) if target.pivot>0 else float(np.max(length))
            v = Vector((0.,pivot,-ankle.z))
            moved = rotation@v
            pos.x += v.x-moved.x
            pos.y += v.y-moved.y
        self.set("foot_"+k,rotation)
        return pos

    def lower(self, g):
        shift = Vector((g.side,-g.advance,g.rise))*self.length
        crouch = min(1.,max(0.,(-g.rise-.09)/.364))
        tuck = -11.2*crouch
        pelvis = rot(Z,g.turn) @ rot(Y,g.roll) @ rot(X,g.lean*.16+tuck)
        targets, hips = {}, {}
        limit = 1.
        for (k,s),foot in zip(SIDES,g.feet,strict=True):
            pos = targets[k] = self.shoe(k,s,foot)
            hip = hips[k] = self.home + pelvis@(self.head("thigh_"+k)-self.home)
            natural=(self.head("foot_"+k)-self.head("thigh_"+k)).length
            foot_span=max(sum(self.leg[k])-.00012,natural)
            horizon = Vector((hip.x+shift.x-pos.x,hip.y+shift.y-pos.y,0.)).length
            if horizon>foot_span:
                raise ValueError("발 간격이 다리 길이를 넘습니다.")
            limit = min(limit, pos.z + (foot_span**2-horizon**2)**.5 - hip.z)
        shift.z = min(shift.z, limit)
        self.set(self.pelvis,pelvis)
        for (k,s),foot in zip(SIDES,g.feet,strict=True):
            a = self.head("thigh_"+k)
            b = self.head("calf_"+k)
            c = self.head("foot_"+k)
            rest = (c-a).normalized()
            normal = ((b-a)-rest*(b-a).dot(rest)).normalized()
            if normal.y>-.5:
                normal = Vector((s*.04,-1.,0.)).normalized()
            hip = hips[k]+shift
            ankle = targets[k]
            # 거의 편 무릎에서 측정한 안쪽 경사를 큰 굴곡에 그대로 적용하면 양 무릎이 교차한다.
            # 원래 무릎 위치는 서 있는 구간에서만 보간하고, 굽힘은 신발의 전방을 따른다.
            if (hip-a).length<1.e-7 and (ankle-c).length<1.e-7:
                self.set("thigh_"+k,Quaternion())
                self.set("calf_"+k,Quaternion())
                continue
            d=1.-(ankle-hip).length/(c-a).length
            u=min(1.,max(0.,d/.018))
            axis = Vector((s*(.036+.053*max(.0,-g.rise)),-1.,0.)).normalized()
            direction = rot(Z,foot.yaw*.46+g.turn*.27)@normal.lerp(axis,u*u*(3.-2.*u))
            knee = _knee(hip,ankle,*self.leg[k],direction)
            self.set("thigh_"+k,(b-a).rotation_difference(knee-hip))
            self.set("calf_"+k,(c-b).rotation_difference(ankle-knee))
        return shift

    def upper(self, g, name, frame=0):
        for level,part in enumerate(("spine_01","spine_02","spine_03")):
            weight = (.32,.61,1.)[level]
            self.set(part,rot(Z,g.turn+g.counter*weight) @ rot(Y,g.roll*(1.-weight*.79))
                     @ rot(X,g.lean*(.19+.81*weight)))
        self.set("neck_01",rot(Z,g.glance*.5) @ rot(X,.72*g.lean))
        self.set("head",rot(Z,g.glance) @ rot(Y,-g.roll*.36) @ rot(X,.31*g.lean))
        for (k,s),arm in zip(SIDES,g.arms,strict=True):
            self.additive("clavicle_"+k,rot(Y,-s*abs(arm.forward)*.101) @ rot(Z,-s*arm.forward*.087))
            width = self.cfg.get("arm_clear",1.)
            # 두꺼운 겉옷과 장비의 부피를 고려해 팔꿈치가 옆구리를 가로지르지 않게 한다.
            outward = {"Walk":17.,"Run":25.,"SitStand":4.,"Jump":1.5,"Shuffle":16.,"Yoga":0.}[name]
            outward=self.cfg.get("arm_room",{}).get(name,outward)
            spread = arm.spread + width*outward*min(1.,g.energy/.4)
            if name=="Yoga" and "yoga_room" in self.cfg:
                from .yoga import posture,blend
                stance,t=posture(frame)
                margin=self.cfg["yoga_room"].get(stance.key,0.)
                if not 0.<=margin<=25.:
                    raise ValueError("소매가 옆을 지날 때 필요한 벌림량을 확인하세요.")
                # 자세의 양끝은 그대로 둔다. 이동 도중에만 넓게 호를 그린다.
                u=blend(t)
                spread+=margin*4.*u*(1.-u)
            swing = rot(Y,-s*spread)
            front = rot(Z,(g.turn+g.counter)*.55)
            delta = front @ rot(X,-arm.forward+.22*g.lean) @ swing
            self.set("upperarm_"+k,delta)
            bend = rot(X,-arm.forward-arm.curl+.22*g.lean)
            into = rot(Z,-s*arm.inward)
            elbow = front @ into @ bend @ rot(Y,-s*(spread-.082*arm.curl))
            self.set("lowerarm_"+k,elbow)
            self.additive("hand_"+k,rot(X,-arm.hand) @ rot(Y,s*2.*g.energy))

    def fingers(self, g):
        # 손목의 최종 방향이 정해지고 나서 각 마디의 추가 굽힘을 적용한다.
        from .joint_envelope import finger_scale
        bend=finger_scale(self.cfg.get('finger_curl',{}))
        for k,s in SIDES:
            for digit in ("thumb","index","middle","ring","pinky"):
                for index,amount in enumerate((19.,28.,15.),1):
                    self.additive(f"{digit}_0{index}_{k}",rot((-.87,0.,-.46*s),amount*g.energy*bend[digit]))

    def tails(self, g):
        for item in self.cfg.get("followers", []):
            n, x, y, z = item
            self.additive(n,rot(X,x*g.sway) @ rot(Y,y*g.side) @ rot(Z,z*g.counter))

    def swing_mounts(self):
        """옆 장식의 실제 연결축에서 다리를 앞으로 들거나 옆으로 벌린 만큼 회전한다."""
        mounts=self.cfg.get("side_mounts")
        if not mounts:
            return
        from .strides import side_angle
        parent=self.delta[self.pelvis].inverted()
        for side,sign in SIDES:
            name=mounts[side]
            if name not in self.bones or self.bones[name].parent!=self.bones[self.pelvis]:
                raise ValueError("골반에 연결된 장식 본을 지정하세요.")
            leg=self.delta["thigh_"+side]@(self.head("calf_"+side)-self.head("thigh_"+side))
            local=parent@leg.normalized()
            angle=side_angle(sign*local.x,-local.y,mounts)
            self.additive(name,rot(Y,-sign*angle))

    def sample(self, name, frame):
        self.delta = {}
        from . import dynamic_pose
        hello=name==self.cfg.get("greeting")
        g=dynamic_pose.greeting(frame,self.cfg) if hello else gesture(name,frame,rear_heel=self.cfg.get("rear_heel",10.))
        if name=='Yoga' and self.cfg.get('motion_style')=='active':
            g=dynamic_pose.yoga_body(frame,g,self.cfg)
        shift = self.lower(g)
        self.upper(g, "Jump" if hello else name, frame)
        if hello:dynamic_pose.hello_arms(self,frame)
        if name=='Yoga':
            from .yoga_rig import pose as place
            place(self,frame)
        self.fingers(g)
        self.tails(g)
        if self.cfg.get("trail"):
            from .posture_cloth import trail
            trail(self,self.cfg["trail"])
        self.swing_mounts()
        if self.cfg.get("clearance_turn"):
            from .posture_cloth import clearance_turn
            clearance_turn(self,self.cfg["clearance_turn"])
        for key,feedback in self.cfg.get("shoulder_slides",{}).items():
            from .garment_binding import shoulder_slide
            arm=self.world(self.bones[key].parent)
            rot=self.delta["spine_03"].inverted()@arm
            delta=Vector(shoulder_slide(rot.to_matrix(),feedback))
            self.slides[key].append(self.rest[key].inverted()@delta)
        if self.cfg.get("back_sweep"):
            from .posture_cloth import elbow_sweep
            torso=self.delta["spine_03"].inverted()
            self.elbows.append([elbow_sweep(self.head("upperarm_"+side),self.head("lowerarm_"+side),
                                  (torso@self.delta["upperarm_"+side]).to_matrix())
                                  for side,sign in SIDES])
        pose = {}
        for n,q in self.delta.items():
            rest = self.rest[n]
            parent = self.world(self.bones[n].parent)
            pose[n] = (rest.inverted() @ parent.inverted() @ q @ rest).normalized()
        flex,sideways = [],[]
        for k,s in SIDES:
            leg = self.delta["thigh_"+k] @ (self.head("calf_"+k)-self.head("thigh_"+k))
            flex.append(float(np.degrees(np.arctan2(-leg.y,-leg.z))))
            local=self.delta[self.pelvis].inverted()@leg.normalized()
            sideways.append(s*local.x)
        self.abduction.append(sideways)
        if name=="SitStand" and "seated_follow" in self.cfg:
            local=self.delta[self.pelvis].inverted()
            self.seated.append(np.array([(local@self.delta["thigh_"+s]).to_matrix()for s in "lr"]))
        return self.rest[self.root].inverted()@shift, pose, flex

def _channel(bag, path, index, frames, values):
    curve = bag.fcurves.new(data_path=path,index=index)
    curve.keyframe_points.add(len(frames))
    points = np.column_stack((frames,values)).astype("f4")
    curve.keyframe_points.foreach_set("co",points.ravel())
    for key in curve.keyframe_points:
        key.interpolation = "LINEAR"
    curve.update()
    return curve


def _bag(clip, target_type, name):
    slot = clip.slots.new(target_type,name)
    if clip.layers:
        strip = clip.layers[0].strips[0]
    else:
        layer = clip.layers.new("동작")
        strip = layer.strips.new(type='KEYFRAME')
    return slot,strip.channelbags.new(slot)


def _store(data, clip, slot):
    anim = data.animation_data_create()
    track = anim.nla_tracks.new()
    track.name = clip.name
    track.mute = True
    strip = track.strips.new(clip.name,1,clip)
    strip.action_slot = slot
    strip.extrapolation = 'NOTHING'


def _voice(ctx, clip):
    """기존 인사에서 감김량을 직접 읽고 각 눈의 이웃한 두 단면에 배분한다."""
    if not clip:
        return
    for part, routes in ctx.plan["gaze"]["lids"].items():
        mesh = ctx.objects[part].data
        keys = mesh.shape_keys
        anim = keys.animation_data
        if not anim or anim.action != clip or not anim.action_slot:
            continue
        bag = clip.layers[0].strips[0].channelbag(anim.action_slot)
        if not bag:
            continue
        for row in routes.values():
            steps = row["blink"]
            if len(steps) < 2:
                continue
            original = bag.fcurves.find(keys.key_blocks[steps[-1]].path_from_id("value"))
            if not original:
                continue
            frames = [int(k.co.x) for k in original.keyframe_points]
            closed = np.clip([k.co.y for k in original.keyframe_points],0.,1.)*len(steps)
            bag.fcurves.remove(original)
            for index, label in enumerate(steps,1):
                key = keys.key_blocks[label]
                _channel(bag,key.path_from_id("value"),0,frames,np.maximum(0.,1.-abs(index-closed)))


_SWITCH = '''"""텍스트 편집기에서 원하는 동작을 열고 Alt P로 실행합니다. 자동 실행되지 않습니다."""
import bpy
from mathutils import Matrix


def choose(name):
    scene = bpy.context.scene
    rig = next(o for o in scene.objects if o.type=='ARMATURE')
    clip = bpy.data.actions[name]
    ad = rig.animation_data_create()
    ad.action = None
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    ad.action = clip
    ad.action_slot = next(a for a in clip.slots if a.target_id_type=='OBJECT')
    for ob in scene.objects:
        if ob.type!='MESH' or not ob.data.shape_keys:
            continue
        keys = ob.data.shape_keys
        if not keys.animation_data:
            continue
        anim = keys.animation_data
        anim.action = None
        for block in list(keys.key_blocks)[1:]:
            block.value = 0.
        slot = next((a for a in clip.slots if a.target_id_type=='KEY'
                     and a.name_display==keys.name),None)
        if slot:
            anim.action = clip
            anim.action_slot = slot
    scene.frame_start,scene.frame_end = [round(v) for v in clip.frame_range]
    scene.use_preview_range = False
    scene.frame_set(scene.frame_start)
    bpy.context.view_layer.update()


choose(__NAME__)
'''


def bake(ctx, file, config):
    """편집할 인사를 현재 액션으로 둔다. 시험 동작은 각자 별도 트랙과 슬롯을 가진다."""
    rig = ctx.rig
    scene = bpy.context.scene
    if abs(scene.render.fps/scene.render.fps_base-24.) > .0001:
        raise ValueError("공통 동작 시험은 24 fps가 필요합니다.")
    from . import dynamic_pose
    greeting=config.get("greeting")
    if not rig.animation_data and not greeting:
        raise ValueError("기존 인사 동작이 없습니다.")
    active = rig.animation_data.action if rig.animation_data else None
    if greeting and (active or greeting in LENGTHS):
        raise ValueError("기존 액션과 새 인사를 이중 등록할 수 없습니다.")
    if config.get("hem_layers"):
        from .posture_cloth import pair_hems
        config=pair_hems(config)
    if "coat_room" in config:
        from .overcoat import prepare
        config=prepare(config)
    if config.get("sash"):
        from .sash import prepare as add_sash
        config=add_sash(config)
    if config.get("shoulder_fit"):
        from .shoulder_ease import prepare as add_shoulders
        config=add_shoulders(config)
    if config.get("stitches"):
        from .stitch import Seams
        planned=config["stitches"]
        Seams(planned,{n:len(o.data.vertices)for n,o in ctx.objects.items()if o.type=="MESH"})
        rig["StitchWatch"]=json.dumps(planned,ensure_ascii=False)
    if config.get("sleeves"):
        rig["SleeveWatch"]=json.dumps(config["sleeves"],ensure_ascii=False)
    if config.get("clearance_pairs"):
        from .posture_cloth import clearance_parts
        required,_=clearance_parts(config["clearance_pairs"])
        if set(required)-set(ctx.objects):
            raise ValueError("옷과 장비를 대조할 실제 부품이 빠졌습니다.")
        rig["EquipmentClearance"]=json.dumps(config["clearance_pairs"],ensure_ascii=False)
    additional=config.get("watch",[])
    if additional:
        if not isinstance(additional,list) or not all(x in ctx.objects for x in additional):
            raise ValueError("하체·팔과 비교할 겉단 목록이 잘못됐습니다.")
        rig["DrapeWatch"]=json.dumps(additional,ensure_ascii=False)
    from . import articulation
    articulation.distribute(ctx,config)
    if config.get('waist_follow') or config.get('arm_edges') or config.get('tethers'):
        from .garment_binding import align
        align(ctx,config)
    if config.get("lid_edge"):
        from .ocular_rig import settle_lids
        settle_lids(ctx,file,config["lid_edge"])
    if "socket_taper" in config:
        from .face_volume import settle_socket
        settle_socket(ctx,file,**config["socket_taper"])
    _voice(ctx,active)
    if active:
        articulation.assist(ctx, active,config.get("hip_outward",0.))
    local = Path(file).resolve().parent.parent
    materials = json.loads((local/"appearance.json").read_text(encoding="utf8"))
    solver = Stride(ctx,config,materials['grounding'])
    rig["동작 구성"] = "인사는 현재 액션이다. 액션 편집기에서 별도 시험을 선택한다. 시험 중에는 표정 트랙을 중립에 둔다."
    rig["시험 동작"] = " · ".join(f"{name} {LABELS[name]} 1–{n+1}f" for name,n in LENGTHS.items())
    from . import posture_cloth, yoga_rig, flexion
    yoga_rig.configure(solver,ctx,local)
    movable = posture_cloth.attach(ctx, solver, config)
    folds = flexion.attach(ctx,config.get("knee_layers",[]),config.get("hip_layers",[]),
                         config.get("hip_fit"),config.get("leg_fit"))
    program=dict(LENGTHS)
    if greeting:program[greeting]=dynamic_pose.LAST
    for name,total in program.items():
        frames = np.arange(1,total+2,dtype=float)
        if name in bpy.data.actions:
            raise ValueError("이미 존재하는 동작 "+name)
        clip = bpy.data.actions.new(name)
        clip["대상"] = "두 손 도약 인사" if name==greeting else LABELS[name]
        clip["단위"] = "24 fps · 가동 범위 관찰용"
        slot,bag = _bag(clip,"OBJECT",rig.name)
        solver.abduction.clear()
        solver.elbows.clear()
        solver.slides={key:[]for key in config.get("shoulder_slides",{})}
        offsets,poses,angles = zip(*(solver.sample(name,t) for t in range(total+1)))
        for i,values in enumerate(np.asarray(offsets).T):
            _channel(bag,rig.pose.bones[solver.root].path_from_id("location"),i,frames,values)
        for key,entries in solver.slides.items():
            for i,values in enumerate(np.asarray(entries).T):
                _channel(bag,rig.pose.bones[key].path_from_id("location"),i,frames,values)
        for bone in poses[0]:
            pb = rig.pose.bones[bone]
            pb.rotation_mode = "QUATERNION"
            series = np.array([pose[bone] for pose in poses])
            for i in range(1,len(series)):
                if series[i]@series[i-1]<0:
                    series[i]*=-1
            for i,values in enumerate(series.T):
                _channel(bag,pb.path_from_id("rotation_quaternion"),i,frames,values)
        articulation.assist(ctx,clip,config.get("hip_outward",0.))
        _store(rig,clip,slot)
        if name=='Yoga':
            yoga_rig.attach_keys(solver,ctx,clip,frames)
        flexion.bake(clip,frames,folds,poses,solver)
        posture_cloth.bake(clip,name,movable,frames,np.asarray(angles),config,np.asarray(solver.abduction),solver)
        if name==greeting:
            dynamic_pose.greeting_keys(ctx,clip,frames)
            dynamic_pose.activate(ctx,clip)
            active=clip
    if config.get("reach"):
        from .reach import bake as support
        moves=config["reach"]["motions"]
        if not moves or len(set(moves))!=len(moves) or set(moves)-program.keys():
            raise ValueError("팔 올림에 사용할 실제 시험 동작을 지정하세요.")
        rig['OverheadSupport']=json.dumps(support(ctx,config['reach'],[bpy.data.actions[x] for x in moves]))
    if not greeting and "sleeve_yield" in config.get("sash",{}):
        from .sash import greet
        greet(rig,ctx.objects,active,config["sash"]["sleeve_yield"])
    if not greeting and config.get("shoulder_fit"):
        from .shoulder_ease import greet as greet_shoulders
        greet_shoulders(ctx,active,config["shoulder_fit"])
    if config.get("lining"):
        from .lining import fasten
        if not active or set(config["lining"])-set(additional):
            raise ValueError("밀착 원단과 검사할 동작을 함께 등록하세요.")
        from .lining import require_layers
        require_layers(config["lining"],config["skin"],config.get("clearance_pairs",[]))
        fasten(ctx,config["skin"],config["lining"],[active,*[bpy.data.actions[k]for k in LENGTHS]])
    backing=config.get("garment_binding")
    if backing:
        from .garment_binding import bind
        if not active:
            raise ValueError("버클을 인사와 시험 동작 모두에 연결하세요.")
        bind(ctx,backing,[active,*[bpy.data.actions[k]for k in LENGTHS]])
        rigid={n:settings["ends"] for n,settings in backing.items()if "ends" in settings}
        required,_=posture_cloth.clearance_parts(config.get("clearance_pairs",[]))
        if set(backing)-set(required):
            raise ValueError("원단에 연결한 장식은 교차 검사에도 등록하세요.")
        present=json.loads(rig.get("HardwareWatch","{}"))
        if set(present)&set(rigid):
            raise ValueError("금속 장식의 강체 검사를 중복 등록했습니다.")
        rig["HardwareWatch"]=json.dumps({**present,**rigid},ensure_ascii=False)
    scene.frame_end = max(scene.frame_end,max(LENGTHS.values())+1)
    if active:
        active.use_fake_user = True
        for i,(name, title) in enumerate([(active.name,"인사"), *LABELS.items()]):
            block = bpy.data.texts.new(f"▶ {i} · {title}.py")
            block.write(_SWITCH.replace("__NAME__", repr(name)))
            block.use_module = False
        scene.use_preview_range = True
        scene.frame_preview_start = int(active.frame_range[0])
        scene.frame_preview_end = int(active.frame_range[1])
    scene.frame_set(1)
    rig.update_tag()
    bpy.context.view_layer.update()
    if active != rig.animation_data.action:
        raise ValueError("기존 인사 동작 불일치")
