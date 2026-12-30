"""목과 상체의 자세, 손바닥 방향, 고개와 독립적인 정면 주시를 구성한다."""
from pathlib import Path
import math
import json
import numpy as np
from mathutils import Vector, Quaternion

from . import yoga, brows
from scripts.gaze.contract import drive


def rotation(axis,value):
    return Quaternion(axis,math.radians(value))


X=(1.,0.,0.)
Y=(0.,1.,0.)
Z=(0.,0.,1.)


def configure(solver,ctx,folder):
    solver.axes=json.loads((folder/"joints.json").read_text("utf8"))["joints"]
    solver.gaze=ctx.plan["gaze"]
    cfg=json.loads((folder/"source/optics.json").read_text("utf8"))
    solver.brow=cfg.get("brow")
    if not solver.brow and not cfg.get("fixed_brow_reason"):
        raise ValueError("눈썹 제어 또는 고정 이유가 필요합니다.")
    solver.iris={}
    for side in ("L","R"):
        eye=solver.gaze["eyes"][side]
        center=solver.head(eye["bone"])
        x,z=eye["iris_xz_m"]
        dx=x-center.x
        dz=z-center.z
        radius=cfg["r"]*.001
        solver.iris[side]=Vector((dx,-math.sqrt(radius*radius-dx*dx-dz*dz),dz)).normalized()
    gap=solver.gaze["limits_deg"]
    room=min(gap["left"],gap["right"])-max(abs(math.degrees(math.atan2(x.x,-x.y)))
                                                    for x in solver.iris.values())
    if room<.2:
        raise ValueError("정면 응시를 위해 중립 홍채와 회전 중심의 원래 각도를 먼저 맞추세요.")
    solver.sweep=min(7.8,room-.16)
    room=min(gap["up"],gap["down"])-max(abs(math.degrees(math.asin(x.z)))for x in solver.iris.values())
    solver.nod=min(6.8,room-.38)
    solver.sweep,solver.nod=yoga.focus_range(solver.iris.values(),gap,solver.sweep,solver.nod)
    solver.facial_frames=[]


def _extreme(solver,bone,axis,sign):
    options=[]
    for test in solver.axes[bone]["axes"]:
        v=Vector(test["vector"]).normalized()
        options.append((abs(v.dot(Vector(axis))),v,test["limit"]))
    score,vec,limits=max(options,key=lambda s:s[0])
    if score<.96:
        raise ValueError(bone+"의 목 가동축을 확인하세요.")
    scale=vec.dot(Vector(axis))
    return max(limits) * scale if sign*scale>0 else min(limits) * scale


def _eyes(solver,keys,pose,lock):
    """정면 직교 카메라의 두 광선은 평행하다. 홍채 중심에서 구 중심으로 정한 실제 축을 사용한다."""
    target=pose.inverted()@Vector((0.,-1.,0.))
    for side,s in (("L",1),("R",-1)):
        eye=solver.gaze["eyes"][side]
        v=solver.iris[side]
        horizontal,vertical=yoga.eye_angles(v,target,lock)
        x,y,_=drive(solver.gaze,horizontal,vertical,0.)
        if abs(x-horizontal)>.0001 or abs(y-vertical)>.0001:
            raise ValueError("안구 가동 범위를 넘은 정면 응시")
        delta=rotation(X,-y)@rotation(Z,x)
        solver.set(eye["bone"],pose@delta)
        if lock>=.99999 and (pose@delta@v-Vector((0.,-1.,0.))).length>1.e-5:
            raise ValueError("시선과 정면 기준이 일치하지 않습니다.")
        for name,routes in solver.gaze["lids"].items():
            row=routes.get(side,{})
            if "up" in row:
                bounds=solver.gaze["limits_deg"]
                keys.setdefault(name,{}).update({row["up"]:max(0.,y/bounds["up"]),
                            row["down"]:max(0.,-y/bounds["down"])})
        # 미간은 시선의 높이를 조금 따르고 양쪽 끝은 머리의 좌우 기울기에 반응한다.
        if solver.brow:
            keys["arc"+side]=( .033*y+.084*lock, .021*y+s*.026*target.x*12.*lock )


def _rotate_palm(solver,side,s,lift,roll,torsion):
    """위팔·팔뚝·손목의 축에 회전을 나누어 손바닥의 법선이 위를 향하게 한다."""
    upper,elbow,hand=[solver.head(b+"_"+side) for b in ("upperarm","lowerarm","hand")]
    def knuckle(label):
        return solver.head(label+"_01_"+side)
    middle=knuckle("middle")
    fingers=(middle-hand).normalized()
    wide=(knuckle("index")-knuckle("pinky")).normalized()
    normal=s*fingers.cross(wide).normalized()
    ray=Vector((s,0.,0.))
    straight=fingers.rotation_difference(ray)
    palm=straight@normal
    turn=math.atan2(ray.dot(palm.cross(Vector(Z))),palm.dot(Vector(Z)))
    clear=rotation(Z,torsion)
    for bone,direction,weight in (("upperarm",elbow-upper,.28),("lowerarm",hand-elbow,.78),
                                  ("hand",middle-hand,1.)):
        point=direction.normalized()
        q=Quaternion().slerp(point.rotation_difference(ray),lift)
        solved=clear@Quaternion(q@point,turn*roll*weight)@q
        solver.set(bone+"_"+side,solved)
    solver.additive("clavicle_"+side,rotation(Y,-s*8.*lift))


def pose(solver,index):
    mode,t=yoga.posture(index)
    kind=mode.key
    w=yoga.blend(t)
    sign=-1. if kind.endswith("_r") else 1.
    # 첫 프레임에 모든 가동 채널이 존재해야 중간에만 나타나는 축도 내보낼 수 있다.
    for eye in solver.gaze["eyes"].values():
        solver.set(eye["bone"],solver.delta["head"])
    keys={}
    if kind in ("bow","extend","tilt_l","tilt_r","look_l","look_r"):
        axis={"bow":X,"extend":X,"tilt":Y,"look":Z}[kind.split("_")[0]]
        if kind=="extend":
            sign=-1.
        neck=rotation(axis,w*_extreme(solver,"neck_01",axis,sign))
        skull=neck@rotation(axis,w*_extreme(solver,"head",axis,sign))
        solver.set("neck_01",neck)
        solver.set("head",skull)
    if kind=="focus":
        yaw,nod,lock=yoga.focus_path(t,solver.sweep,solver.nod)
        neck=rotation(Z,.38*yaw)@rotation(X,.45*nod)
        skull=rotation(Z,yaw)@rotation(X,nod)@rotation(Y,yoga.focus_roll(t,lock))
        solver.set("neck_01",neck)
        solver.set("head",skull)
        _eyes(solver,keys,skull,lock)
    else:
        if kind=="palms":
            lift=yoga.blend(t,.22)
            roll=yoga.blend((t-.23)/.54,.35)
            for side,s in (("l",1),("r",-1)):
                _rotate_palm(solver,side,s,lift,roll,0.)
        elif kind.startswith("twist_") or kind.startswith("warrior_"):
            angle=solver.delta["spine_03"].to_euler().z
            for side,s in (("l",1),("r",-1)):
                _rotate_palm(solver,side,s,w,.41*w,math.degrees(angle))
            solver.set("neck_01",rotation(Z,math.degrees(angle)*1.26))
            solver.set("head",rotation(Z,math.degrees(angle)*1.42))
        elif kind.startswith("side_"):
            for i,b in enumerate(("spine_01","spine_02","spine_03","neck_01","head")):
                solver.set(b,rotation(Y,sign*w*(8.,13.,18.,20.,21.)[i]))
        if solver.cfg.get('motion_style')=='active':
            from .dynamic_pose import stretch
            stretch(solver,index)
        for eye in solver.gaze["eyes"].values():
            solver.set(eye["bone"],solver.delta["head"])
    solver.facial_frames.append(keys)


def attach_keys(solver,ctx,clip,frames):
    from .locomotion import _bag,_channel,_store
    rows=solver.facial_frames
    if len(rows)!=len(frames):
        raise ValueError("요가 표정의 프레임 수가 다릅니다.")
    for side in ("L","R"):
        def label(i):
            return "Rest" if not i else ("Up" if i>0 else "Down")+str(abs(i))
        mapping=[(f"Brow_In{label(i)}_Tail{label(j)}_{side}", i/2,j/2)
                 for i in range(-2,3)for j in range(-2,3) if i or j]
        for row in rows:
            k="arc"+side
            if k in row:
                row[solver.brow+side]=brows.weights(mapping,*row.pop(k),steps=2)
    parts=sorted({name for row in rows for name in row})
    for name in parts:
        data=ctx.objects[name].data.shape_keys
        labels=sorted({key for row in rows for key in row.get(name,{})})
        if data.animation_data is None:
            data.name="Expression."+name
        use={}
        for key in labels:
            values=[r.get(name,{}).get(key,0.)for r in rows]
            if max(values)>1.e-7:
                use[key]=values
        if not use:
            continue
        slot,bag=_bag(clip,"KEY",data.name)
        for key,values in use.items():
            _channel(bag,data.key_blocks[key].path_from_id("value"),0,frames,values)
        _store(data,clip,slot)
