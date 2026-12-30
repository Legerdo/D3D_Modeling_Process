"""전신 동작에서 팔과 장착부가 지나가는 길을 실제 회전축에 맞춘다."""
import math
import numpy as np

from scripts.base import need


def ease(x,start,end):
    t=np.clip((x-start)/(end-start),0.,1.)
    return t*t*(3.-2.*t)


def sine_angle(relative):
    """가슴 기준 머리의 상대 회전 크기를 도로 읽는다."""
    return np.degrees(np.arccos(np.clip((np.trace(relative,axis1=-2,axis2=-1)-1.)*.5,-1.,1.)))


def stance(count, sign, low, high):
    """두 번 이동하는 구간의 어느 팔이 위에 있는지 확인해 연속으로 여유를 더한다."""
    from .yoga import posture
    from .dynamic_pose import plateau
    out=np.zeros(count)
    for i in range(count):
        stage,t=posture(i)
        if stage.key not in ('side_l','side_r'):
            continue
        u=t+int(stage.key=='side_r')
        # 양팔은 먼저 치마 바깥쪽으로 이동하고, 위쪽 팔은 머리와 헤드셋 바깥에 둔다.
        passing=plateau(u,.045,.222,1.794,1.955)
        extended=plateau(u,.93,1.36,1.50,1.79) if sign>0 else plateau(u,.21,.50,.64,1.07)
        out[i]=sign*((-low*passing)*(1.-extended)+high*extended)
    return out


def orient(rig,clip,part,angle,axis,*,world=None):
    """전체 키를 그대로 보존하며 등록한 각도만 해당 관절의 회전 앞에 합성한다."""
    from mathutils import Vector, Quaternion
    frames=np.arange(int(clip.frame_range[0]),int(clip.frame_range[1])+1)
    need(len(angle)==len(frames) and np.isfinite(angle).all() and max(abs(angle))<=60.,
         "가동할 표본 수나 국소 회전량 확인 "+part)
    if max(abs(angle))<1.e-6:
        return
    slot=next(k for k in clip.slots if k.target_id_type=="OBJECT")
    bag=clip.layers[0].strips[0].channelbag(slot)
    pb=rig.pose.bones[part]
    path=pb.path_from_id("rotation_quaternion")
    curves=[bag.fcurves.find(path,index=i)for i in range(4)]
    need(all(v and len(v.keyframe_points)==len(frames)for v in curves),
         "전 프레임의 회전 키가 필요합니다. "+part)
    base=pb.bone.matrix_local.to_quaternion().inverted()
    previous=None
    result=[]
    for i,f in enumerate(frames):
        old=Quaternion(tuple(c.evaluate(int(f))for c in curves)).normalized()
        ax=Vector(axis) if world is None else Vector(np.asarray(world[i]).T@np.asarray(axis))
        value=(Quaternion(base@ax.normalized(),math.radians(float(angle[i]))) @ old).normalized()
        if previous is not None and previous.dot(value)<0.:
            value.negate()
        result.append(tuple(value))
        previous=value
    for idx,c in enumerate(curves):
        for pt,row,f in zip(c.keyframe_points,result,frames,strict=True):
            need(abs(pt.co[0]-f)<.001,"가동 키 시간 불일치")
            pt.co[1]=row[idx]
        c.update()


def travel(rig,clip,*,side_arm=None,locks=None):
    """원래 FK의 팔과 머리 움직임을 기준으로 필요한 경로를 계산한다."""
    from .garment_binding import arm_transforms
    names=['head','spine_03','upperarm_l','upperarm_r','clavicle_l','clavicle_r']
    poses=arm_transforms(rig,clip,names)
    rot=poses[:,:,:3,:3]
    chest=rot[:,1].transpose(0,2,1)
    head=sine_angle(chest@rot[:,0])
    bones=rig.data.bones
    for i,(s,sign) in enumerate((("l",1),("r",-1))):
        if side_arm and clip.name=="Yoga":
            offset=stance(len(poses),sign,*side_arm)
            orient(rig,clip,'upperarm_'+s,offset,(0,1,0),world=rot[:,4+i])
        if locks:
            name=locks["roots"][i]
            need(bones[name].parent==bones["head"],"머리 축에 연결된 가닥의 첫 관절을 확인하세요.")
            axis=np.array((bones['lowerarm_'+s].head_local-bones['upperarm_'+s].head_local).normalized())
            direction=(chest@rot[:,2+i])@axis
            lift=direction[:,2]-axis[2]
            retreat=direction[:,1]-axis[1]
            a,b,c=locks["motion_deg"]
            turn=np.maximum.reduce([a*ease(lift,.012,1.23),
                                     b*ease(retreat,.015,.37),
                                     c*ease(head,1.5,16.)])
            # 힘을 갑자기 바꾸지 않고 24 fps의 인접 자세와 이어준다. 처음과 끝 자세도 유지한다.
            for _ in range(2):
                turn[1:-1]=.20*turn[:-2]+.60*turn[1:-1]+.20*turn[2:]
            orient(rig,clip,name,turn,(1,0,0))


def toe_progress(count,side):
    """지지 교대 때의 발 회전은 실제로 내딛는 발의 시간표와 일치시킨다."""
    from .yoga import posture
    from .dynamic_pose import plateau
    out=np.zeros(count)
    for i in range(count):
        mode,t=posture(i)
        if mode.key in ("side_l","side_r"):
            u=t+int(mode.key=="side_r")
            out[i]=plateau(u,.0,.34,1.58,1.94) if side=="l" else plateau(u,.12,.42,1.66,2.)
    return out


def turn_sole(rig,clip,change):
    """발목의 위치와 발등 기울기를 유지하면서 발의 수평 회전만 나눈다."""
    from .garment_binding import arm_transforms
    need(clip.name=='Yoga' and 0.<change<=21.,"옆구리 신전의 발 회전량을 확인하세요.")
    matrix=arm_transforms(rig,clip,["calf_l","calf_r"])
    for i,(k,s) in enumerate((('l',1.),('r',-1.))):
        extra=toe_progress(len(matrix),k)*(-s*change)
        orient(rig,clip,'foot_'+k,extra,(0.,0.,1.),world=matrix[:,i,:,:3])
