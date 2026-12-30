"""회전이 큰 관절의 중간 회전을 분담하는 지지 본. 기준 소체의 정점 순서와 원래 본을 유지한다."""
import json
import numpy as np


def transitions():
    for s in ("l","r"):
        for part, factor in (("thigh",.351),("calf",.48),("lowerarm",.5)):
            source = part+"_"+s
            yield source, "Support_"+source, factor


def register(profile, part, refinement):
    """관절 단면은 주관절과 지지 본에 동일하게 등록한다. 한계값은 원래 설정을 따른다."""
    for src, dst, _ in transitions():
        table = profile["joints"]
        if dst in table or src not in table:
            raise ValueError(src+" 지지 본 등록을 확인하세요.")
        axis = dict(id="Trim_"+src,vector=[1.,0.,0.],limit=[-5.,5.],sample=[-5.,-2.5,0.,2.5,5.])
        table[dst]=dict(mode="skin",axes=[axis],bands=list(table[src]["bands"]),witness=[part],
                        reason="주관절의 중간 굽힘을 보조한다. 단독 미세 조절과 동시 가동은 분리해 측정한다.")
        pivot=next((q for q in refinement["pivots"] if q["bone"]==src),None)
        if pivot:
            refinement["pivots"].append(dict(pivot,id="Start_"+dst,bone=dst))


def _curve(t,a,b):
    v=np.clip((t-a)/(b-a),0.,1.)
    return v*v*(3.-2.*v)


def sleeve_follow(weights,names,points,origin,side,strength):
    """소매 몸판에 고정된 고리를 건드리지 않고 중간 고리가 위팔 회전을 따라오게 한다."""
    if side not in ("l","r") or not 0.<=strength<=12.:
        raise ValueError("소매의 좌우와 위팔 추종량이 유효하지 않습니다.")
    a=origin["upperarm_"+side]
    b=origin["lowerarm_"+side]
    axis=b-a
    t=(points-a)@axis/(axis@axis)
    # 겉쪽 어깨점은 완만하게 연결하고 팔꿈치 쪽일수록 몸통의 영향에서 먼저 벗어난다.
    dist=_curve(t,-.23,.33)
    connected=[names.index(n+"_"+side) for n in ("upperarm","lowerarm","hand")]
    blend=weights[:,connected].sum(1)
    rise=np.where(blend>1.e-5,1.-np.clip(1.-blend,0.,1.)**(strength*dist),0.)
    follow=weights.copy()
    follow*=1.-rise[:,None]
    follow[:,connected]=weights[:,connected]
    follow[:,connected[0]]+=rise*(1.-blend)
    return follow


def hip_refine(weights,names,amount):
    """중간 지지 본을 다시 배분하지 않고 골반과 위쪽 허벅지에 이미 걸친 영향만 조절한다."""
    if not 0.<=amount<=1.:
        raise ValueError("허벅지와 골반의 추가 분담률이 잘못됐습니다.")
    result=weights.copy()
    center=names.index("pelvis")
    for side in ("l","r"):
        leg=names.index("thigh_"+side)
        share=amount*weights[:,center]*weights[:,leg]
        result[:,center]-=share
        result[:,leg]+=share
    return result


def reassign(weights, names, points, origin, length, *, sleeve=None, hip_transfer=0., fit=None):
    """원래 굽힘의 영향권 안에서만 이웃한 지지 본과 주관절 사이로 무게를 나눈다."""
    from .joint_envelope import assign
    source=sleeve_follow(weights,names,points,origin,*sleeve) if sleeve else weights.copy()
    w=assign(source,names,points,origin,fit)
    for side in ("l","r"):
        src="thigh_"+side
        i,j,h=names.index(src),names.index("pelvis"),names.index("Support_"+src)
        # 바깥쪽은 골반의 높은 모서리에서, 안쪽은 그보다 아래에서 허벅지로 넘어간다.
        shift = .186*(np.abs(points[:,0])-abs(origin[src][0]))
        depth=(origin[src][2]-points[:,2]+shift)/length
        use=(depth<.319)&(w[:,i]>0.)
        t=_curve(depth[use],.030,.096)
        delta=w[use,i]*(1.-t)
        w[use,i]-=delta
        w[use,h]=delta
        partial=w[use,j]*w[use,i]*t*.29
        w[use,j]-=partial
        w[use,i]+=partial
    return _compact(weights,hip_refine(w,names,hip_transfer) if hip_transfer else w,names)


def garment_weights(weights,names,factor):
    """양 허벅지에 걸친 천은 다리의 피부처럼 양쪽 보조 본을 한 번에 추가하지 않는다."""
    if not 0.<=factor<=1.:
        raise ValueError("천의 기존 허벅지 추종 비율이 범위를 벗어났습니다.")
    w=weights.copy()
    hips=names.index("pelvis")
    legs=[names.index("thigh_"+s)for s in ("l","r")]
    w[:,hips]+=(1.-factor)*w[:,legs].sum(1)
    w[:,legs]*=factor
    return _compact(weights,w,names)


def _compact(weights,w,names):
    changed=np.flatnonzero(np.any(np.abs(w-weights)>1.e-7,axis=1))
    new=w[changed]
    idx=np.argsort(-new,axis=1)[:,4:]
    np.put_along_axis(new,idx,0.,axis=1)
    new[new<1.e-6]=0.
    if (new.sum(1)<.82).any():
        at=int(np.argmin(new.sum(1)))
        ranked=sorted(((names[k],round(float(val),6)) for k,val in enumerate(w[changed[at]]) if val>1.e-6),
                      key=lambda entry:-entry[1])
        raise ValueError("네 본으로 줄이면 주요 가중치가 소실됩니다. "+str((int(changed[at]),ranked)))
    new/=new.sum(1,keepdims=True)
    return changed,new


def distribute(ctx,settings=None):
    """한 번만 바꾼다. 옷과 표면 윤곽이 같은 무릎·팔꿈치에 걸리면 같은 곡선을 사용한다."""
    settings=settings or {}
    rig=ctx.rig
    refine=float(rig.get("HipSupportTransfer",0.))
    if "hip_transfer" in settings and abs(float(settings["hip_transfer"])-refine)>1.e-6:
        raise ValueError("골반의 가중치 분담은 두상 후보 생성 전 install에 먼저 지정하세요.")
    initial=json.loads(rig.get("InitialHinges","{}"))
    for key,values in initial.items():
        if settings.get("hinge_fit",{}).get(key)!=values:
            raise ValueError(key+"의 가중치 설정이 후보 선발 때와 다릅니다.")
    labels=[b.name for b in rig.data.bones if b.use_deform]
    origin={b.name:np.array(b.head_local) for b in rig.data.bones}
    length=np.mean([sum(np.linalg.norm(origin[a+"_"+s]-origin[b+"_"+s])
                    for a,b in [("thigh","calf"),("calf","foot")]) for s in "lr"])
    targets={n for n,d,f in transitions()}
    if set(settings.get("inner_sleeve",{}))-set(settings.get("sleeves",{})):
        raise ValueError("소매 안쪽을 조정하기 전에 검사할 소매와 팔을 지정하세요.")
    if set(settings.get("leg_fit",{}))-set(settings.get("ankle_fit",{})):
        raise ValueError("밀착 원단과 함께 발목 추종 설정이 필요합니다.")
    for group in ("hinge_fit","ankle_fit"):
        if set(settings.get(group,{}))-set(ctx.objects):
            raise ValueError("밀착 의상의 등록 부위를 확인하세요.")
    for key,ob in ctx.objects.items():
        groups=ob.vertex_groups
        if ob.get("세 관절 지지") or not targets.intersection(groups.keys()):
            continue
        if not any(m.type=="ARMATURE" and m.object==rig for m in ob.modifiers):
            continue
        mesh=ob.data
        p=np.empty((len(mesh.vertices),3),dtype=np.float32)
        mesh.vertices.foreach_get("co",p.ravel())
        transform=np.asarray(rig.matrix_world.inverted()@ob.matrix_world)
        p=p@transform[:3,:3].T+transform[:3,3]
        w=np.zeros((len(p),len(labels)))
        codes={g.index:labels.index(g.name) for g in groups if g.name in labels}
        for v in mesh.vertices:
            for member in v.groups:
                if member.group in codes:
                    w[v.index,codes[member.group]]=member.weight
        try:
            if key in settings.get("ankle_fit",{}):
                from .flexion import match_ankle
                surface=ctx.objects[settings["skin"]]
                edited,values=reassign(w,labels,p,origin,length,hip_transfer=refine,
                                       fit=settings.get("hinge_fit",{}).get(key))
                aligned=w.copy()
                aligned[edited]=values
                close=match_ankle(rig,surface,p,aligned,labels,*settings["ankle_fit"][key])
                if key in settings.get("leg_fit",{}):
                    from .flexion import match_leg
                    fit=settings["leg_fit"][key]
                    if settings["ankle_fit"][key][0]!=fit["side"]:
                        raise ValueError("밀착 원단과 발목의 좌우가 다릅니다.")
                    close=match_leg(rig,surface,p,close,labels,fit)
                indices,values=_compact(w,close,labels)
            elif key in settings.get("skirts",()) and "leg_follow" in settings:
                indices,values=garment_weights(w,labels,settings["leg_follow"])
            else:
                sleeve=None
                if key in settings.get("sleeves",{}) and "sleeve_support"in settings:
                    sleeve=(settings["sleeves"][key][0],settings["sleeve_support"])
                if sleeve and settings.get("cloth_elbow"):
                    # 두꺼운 소매 원단은 피부와 다른 접힘 반경을 가진다. 진동선 추종만 더하고
                    # 이미 단독 팔꿈치에 맞춘 겉감의 전완 회전 분담을 보존한다.
                    cloth=sleeve_follow(w,labels,p,origin,*sleeve)
                    blend=settings["cloth_elbow"]
                    if not 0.<blend<=1.:
                        raise ValueError("소매 원단의 회전 분담률을 확인하세요.")
                    from .joint_envelope import assign
                    follow=assign(cloth.copy(),labels,p,origin)
                    indices,values=_compact(w,blend*cloth+(1.-blend)*follow,labels)
                else:
                    indices,values=reassign(w,labels,p,origin,length,sleeve=sleeve,
                                            hip_transfer=refine,fit=settings.get("hinge_fit",{}).get(key))
                if key in settings.get("inner_sleeve",{}):
                    from .joint_envelope import inner_sleeve
                    aligned=w.copy()
                    aligned[indices]=values
                    side=settings["sleeves"][key][0]
                    follow=inner_sleeve(p,aligned,labels,origin,side,settings["inner_sleeve"][key])
                    indices,values=_compact(w,follow,labels)
        except ValueError as error:
            raise ValueError(key+" · "+str(error)) from error
        if not len(indices):
            continue
        for name,before,after in zip(labels,w[indices].T,values.T,strict=True):
            if not np.any(np.abs(before-after)>1.e-8):
                continue
            group=groups.get(name) or groups.new(name=name)
            old=indices[before>0.]
            if len(old):
                group.remove(old.tolist())
            fixed=indices[after==1.]
            if len(fixed):
                group.add(fixed.tolist(),1.,"REPLACE")
            for k in np.flatnonzero((after>0.)&(after<1.)):
                group.add([int(indices[k])],float(after[k]),"REPLACE")
        if refine:
            ob["골반 추종 조절"]=float(refine)
        ob["세 관절 지지"]=int(len(indices))
        ob.update_tag()


def install(ctx,*,hip_transfer=0.,hinge_fit=None):
    import bpy
    rig=ctx.rig
    view=bpy.context.view_layer
    view.update()
    previous=view.objects.active
    hidden,selected=rig.hide_get(),rig.select_get()
    rig.hide_set(False)
    rig.select_set(True)
    view.objects.active=rig
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bones=rig.data.edit_bones
        for source,name,factor in transitions():
            main=bones[source]
            support=bones.new(name)
            support.parent=main.parent
            support.use_connect=False
            support.head=main.head
            support.tail=main.head+(main.tail-main.head)*.33
            support.roll=main.roll
            support.use_deform=True
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        view.objects.active=previous
        rig.select_set(selected)
        rig.hide_set(hidden)
    for source,name,factor in transitions():
        bone=rig.pose.bones[name]
        bone.rotation_mode="QUATERNION"
        bone["주관절"]=source
        bone["중간 회전"]=factor
    view.update()
    if hip_transfer:
        rig["HipSupportTransfer"]=float(hip_transfer)
    if hinge_fit:
        rig["InitialHinges"]=json.dumps(hinge_fit,sort_keys=True,allow_nan=False)
    distribute(ctx,{"hinge_fit":hinge_fit or {}})


def assist(ctx, action, hip_outward=0.):
    """이웃 본의 같은 슬롯에서 사원수 회전을 구한다. GLB에도 별도 회전 채널로 내보낸다."""
    from mathutils import Quaternion, Vector
    from .locomotion import _channel
    slot=next(s for s in action.slots if s.target_id_type=="OBJECT")
    bag=action.layers[0].strips[0].channelbag(slot)
    bones=ctx.rig.pose.bones
    first,last=map(int,action.frame_range)
    frames=np.arange(first,last+1,dtype=int)
    for src,dst,fraction in transitions():
        path=bones[src].path_from_id("rotation_quaternion")
        curves=[bag.fcurves.find(path,index=i)for i in range(4)]
        if not any(curves):
            continue
        if not all(curves):
            raise ValueError(src+"의 사원수 성분이 빠졌습니다.")
        seq=[]
        offsets=[]
        breadth=[]
        kind,side=src.rsplit("_",1)
        joint=bones[src].bone
        rest=joint.matrix_local.to_quaternion()
        if kind=="thigh" and hip_outward:
            if not 0.<=hip_outward<=.05:
                raise ValueError("고관절 옆 지지량은 대퇴 길이의 5%를 넘지 않게 지정하세요.")
            length=(bones["calf_"+side].bone.head_local-joint.head_local).length
            outward=Vector((1. if side=="l" else -1.,0.,0.))*length*hip_outward
        if kind in ("calf","lowerarm"):
            previous,following=(("thigh","foot")if kind=="calf" else ("upperarm","hand"))
            prox=bones[previous+"_"+side].bone.head_local-joint.head_local
            next_bone=bones[following+"_"+side].bone.head_local-joint.head_local
            size=min(prox.length,next_bone.length)
        for frame in frames:
            q=Quaternion(tuple(c.evaluate(float(frame))for c in curves)).normalized()
            sample=Quaternion().slerp(q,fraction)
            if seq and seq[-1].dot(sample)<0:
                sample.negate()
            seq.append(sample)
            if kind=="thigh" and hip_outward:
                # 형상 키를 끈 본 단독 자세에서도 깊은 굴곡의 옆쪽 단면을 유지한다.
                amount=max(0.,1.-q.w*q.w)
                offsets.append(rest.inverted()@(outward*amount))
            if kind in ("calf","lowerarm"):
                # 굽힘 안쪽의 피부가 뒤늦게 따라와 뼈에서 떨어지지 않도록, 두 뼈가 만나는
                # 모서리까지 연속적으로 옮긴다. 원래 무릎·팔꿈치와 신발 위치는 움직이지 않는다.
                turn=rest@q@rest.inverted()
                axis=(turn@next_bone.normalized())+prox.normalized()
                amount=max(0.,1.-q.w*q.w)
                strength=.065 if kind=="calf" else .051
                correction=axis*(size*strength*amount)
                offsets.append(rest.inverted()@correction)
                width=1.+(.095 if kind=="calf" else .044)*amount
                breadth.append((width,1.,width))
        if offsets:
            for field,rows in (("location",offsets),("scale",breadth)):
                if not rows:
                    continue
                for j,values in enumerate(np.asarray(rows).T):
                    _channel(bag,bones[dst].path_from_id(field),j,frames,values)
        for i,values in enumerate(np.asarray(seq).T):
            _channel(bag,bones[dst].path_from_id("rotation_quaternion"),i,frames,values)
