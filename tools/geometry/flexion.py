"""고관절과 무릎이 깊이 접혀도 같은 소체의 앞뒤 표면이 서로 통과하지 않게 한다."""
from math import radians, sin, cos
import numpy as np

# 표정과 같은 슬롯에서 이웃하는 두 보정량만 섞는다. 앞 구간은 원래 관절 지지가 담당한다.
STOPS=(42,61,76,88,99,109)


def cubic(x):
    v=np.clip(x,0.,1.)
    return v*v*(3.-2.*v)


def channel(degrees):
    """굽힘 각도별로 인접한 보정 키로 분배한다."""
    degrees=np.asarray(degrees,float)
    if not np.isfinite(degrees).all() or np.any(degrees<0.):
        raise ValueError("무릎 굽힘은 0 이상의 유한한 각도여야 합니다.")
    return {stop:np.interp(degrees,STOPS,np.equal(STOPS,stop).astype(float))
            for stop in STOPS[1:]}


def _unit(v):
    n=np.linalg.norm(v)
    if n<1.e-7:
        raise ValueError("무릎 굽힘의 기준 축이 비었습니다.")
    return v/n


def _turn(axis,angle):
    x,y,z=axis
    product=np.array([[0.,-z,y],[z,0.,-x],[-y,x,0.]])
    return np.eye(3)+sin(angle)*product+(1.-cos(angle))*(product@product)


def folded(points,angle,scale):
    """굽힘의 이등분면을 사이에 두고 위·아래 표면이 자기 쪽에 머물게 한다.

    이등분면 좌표에서 뒤쪽 깊이가 r인 점을 그냥 회전하면 두 면의 세로 간격이
    2 (|t| cos(각/2) - r sin(각/2))가 된다. 이 값이 음수가 되기 전부터
    원래 간격의 일부를 남긴다. 새 위치를 각 면에 투영해 깎인 두께도 돌려준다.
    """
    x,r,t=(points/scale).T
    s,c=sin(angle*.5),cos(angle*.5)
    height=np.abs(t)
    plain=c*height-s*r
    lower=height*.19
    kept=.5*(plain+lower+np.hypot(plain-lower,.004))
    kept*=np.sign(t)
    depth=(r+s*np.hypot(kept,.004))/c
    gate=cubic((r+.003)/.025)*cubic((.245-height)/.086)*cubic((.170-t)/.046)
    gate*=cubic((np.degrees(angle)-42.)/35.)
    return np.column_stack((x,depth,kept))*scale,gate


def offsets(points,weights,pivots,side,degree,fraction):
    """소체나 옷 한 겹에 대해 기존 세 관절의 선형 혼합을 역으로 풀어 중립 키를 얻는다."""
    if side not in ("l","r") or degree not in STOPS:
        raise ValueError("무릎의 방향 또는 굽힘 표본이 잘못됐습니다.")
    hip,knee,foot=pivots
    size=min(np.linalg.norm(hip-knee),np.linalg.norm(foot-knee))
    if size<=1.e-6:
        raise ValueError("무릎 지지 길이가 부족합니다.")
    # 양 무릎은 발끝을 따라 약간 바깥으로 향한다. 실제 다축 자세는 다시 교차 검사한다.
    axis=_unit(np.array([1.,.084 if side=="l" else -.084,0.]))
    rear=np.array([0.,1.,0.])
    rear=_unit(rear-axis*(rear@axis))
    basis=np.column_stack((axis,rear,np.cross(axis,rear)))
    angle=radians(degree)
    initial=points-knee
    target,amount=folded(initial@basis,angle,size/.35)
    desired=target@basis.T@_turn(axis,angle*.5).T
    # 지지 본 회전·폭·이동은 articulation.assist와 같은 단위다.
    rotation=_turn(axis,angle)
    shin=_unit(foot-knee)
    peak=sin(angle*.5)**2
    shift=(rotation@shin+_unit(hip-knee))*(size*.065*peak)
    stretch=np.eye(3)+(.095*peak)*(np.eye(3)-np.outer(shin,shin))
    support=_turn(axis,fraction*angle)@stretch
    m=(weights@np.stack([np.eye(3),rotation,support]).reshape(3,9)).reshape(-1,3,3)
    current=(m@initial[...,None])[...,0]+weights[:,2:3]*shift
    if not np.isfinite(m).all() or np.any(np.linalg.det(m)<.08):
        raise ValueError("무릎 보정에 필요한 원래 회전 혼합이 불안정합니다.")
    return np.linalg.solve(m,(desired-current)[...,None])[...,0]*amount[:,None]


def _mesh(rig,ob,labels):
    data=ob.data
    p=np.empty((len(data.vertices),3),dtype="f4")
    data.vertices.foreach_get("co",p.ravel())
    matrix=np.asarray(rig.matrix_world.inverted()@ob.matrix_world)
    weights=np.zeros((len(p),len(labels)))
    ids={group.index:labels.index(group.name)for group in ob.vertex_groups if group.name in labels}
    for v in data.vertices:
        for g in v.groups:
            if g.group in ids:
                weights[v.index,ids[g.group]]=g.weight
    return p,p@matrix[:3,:3].T+matrix[:3,3],weights,np.linalg.inv(matrix[:3,:3])


def match_ankle(rig,skin,points,weights,labels,side,share):
    """발등을 덮은 두꺼운 옷도 발목을 지난 뒤에는 종아리에서 발로 넘어간다."""
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    if side not in ("l","r") or not 0.<share<=1.:
        raise ValueError("발목의 방향 또는 소체 추종량이 잘못됐습니다.")
    bones=["calf_"+side,"foot_"+side]
    _,base,binding,_=_mesh(rig,skin,bones)
    ankle=np.array(rig.data.bones[bones[1]].head_local)
    length=np.linalg.norm(ankle-np.array(rig.data.bones[bones[0]].head_local))
    tri=np.array([t.vertices[:] for t in skin.data.loop_triangles])
    use=tri[np.linalg.norm(base[tri].mean(1)-ankle,axis=1)<length*.68]
    tree=BVHTree.FromPolygons(base.tolist(),use.tolist(),all_triangles=True)
    columns=[labels.index(name)for name in bones]
    result=weights.copy()
    along=cubic((.49-np.linalg.norm(points-ankle,axis=1)/length)/.12)
    for i in np.flatnonzero(along>0.):
        location,_,index,_=tree.find_nearest(points[i])
        face=use[index]
        mix=np.array(poly_3d_calc(base[face].tolist(),location))@binding[face]
        if mix.sum()<.998:
            continue
        old=weights[i,columns]
        result[i,columns]+=share*along[i]*(old.sum()*mix/mix.sum()-old)
    return result


def leg_surface_range(points,pivots):
    """무릎 위쪽과 허벅지 끝의 두 구간만 안쪽 표면을 추종한다."""
    hip,knee,foot=pivots
    length=np.linalg.norm(hip-knee)
    if not length>1.e-6:
        raise ValueError("허벅지 길이가 필요합니다.")
    q=(points[:,2]-knee[2])/length
    knee_zone=cubic((q+.047)/.153)*cubic((.389-q)/.153)
    top=cubic((q-.635)/.15)*cubic((1.-q)/.115)
    return knee_zone+top


def leg_space(points,pivots,side,spec):
    """허벅지 앞·발목 바깥쪽의 여유를 뼈 길이의 비율로 지정한다."""
    if side not in ("l","r") or side!=spec.get("side") or set(spec)-{"side","upper","ankle","knee_share","foot_share"}:
        raise ValueError("밀착 원단의 좌우와 여유 항목을 확인하세요.")
    if not all(0.<=spec.get(k,0.)<=.04 for k in ("upper","ankle")):
        raise ValueError("밀착 원단 여유는 뼈 길이의 4% 이내로 지정하세요.")
    hip,knee,foot=pivots
    thigh=np.linalg.norm(hip-knee)
    shin=np.linalg.norm(knee-foot)
    if not min(thigh,shin)>1.e-6:
        raise ValueError("정강이와 허벅지 길이가 필요합니다.")
    sign=1 if side=="l" else -1
    x,_,z=((points-foot)/shin).T
    ankle=np.zeros_like(points,dtype=float)
    outer=cubic((sign*x-.012)/.053)*cubic((z-.053)/.088)*cubic((.351-z)/.088)
    ankle[:,0]=sign*shin*spec.get("ankle",0.)*outer
    _,y,z=((points-hip)/thigh).T
    upper=np.zeros_like(ankle)
    front=cubic((z+.364)/.141)*cubic((-.096-y)/.117)*cubic(-z/.10)
    upper[:,1]=-thigh*spec.get("upper",0.)*front
    return {"Ankle":ankle,"Fold":upper}


def close_hinges(points,weights,labels,pivots,spec):
    """단독 회전 때에도 무릎 뒤와 발목 겉감이 피부를 가로지르지 않도록 분담한다."""
    side=spec["side"]
    back=spec.get("knee_share",0.)
    edge=spec.get("foot_share",0.)
    if side not in ("l","r") or not (0.<=back<=.35 and 0.<=edge<=.35):
        raise ValueError("밀착 원단의 무릎·발목 회전 분담을 확인하세요.")
    hip,knee,foot=pivots
    shin=np.linalg.norm(foot-knee)
    if shin<1.e-6:
        raise ValueError("발목 지지점이 필요합니다.")
    sign=1 if side=="l" else -1
    _,y,z=((points-knee)/shin).T
    rear=cubic((y-.029)/.061)*cubic((z+.231)/.099)*cubic((.026-z)/.064)
    x,_,z=((points-foot)/shin).T
    outer=cubic((sign*x-.023)/.044)*cubic((z-.056)/.085)*cubic((.328-z)/.102)
    calf=labels.index("calf_"+side)
    support=labels.index("Support_calf_"+side)
    ankle=labels.index("foot_"+side)
    w=weights.copy()
    knee_part=w[:,support]*back*rear
    ankle_part=w[:,ankle]*edge*outer
    w[:,support]-=knee_part
    w[:,ankle]-=ankle_part
    w[:,calf]+=knee_part+ankle_part
    return w


def hip_area(group_names):
    """골반과 같은 높이에 내려온 손·손목은 고관절 가동의 일부가 아니다."""
    return {i for i,name in enumerate(group_names)
            if name in ("pelvis","spine_01","spine_02","spine_03")
            or name.startswith(("thigh_","Support_thigh_","calf_","Support_calf_"))}


def match_leg(rig,skin,points,weights,labels,spec):
    """소체의 가장 가까운 같은 쪽 삼각형에서 세 점의 웨이트를 보간한다."""
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    side=spec["side"]
    if side not in ("l","r"):
        raise ValueError("밀착 원단의 좌우를 확인하세요.")
    pivots=np.asarray([rig.data.bones[k+"_"+side].head_local for k in ("thigh","calf","foot")])
    fraction=leg_surface_range(points,pivots)
    _,base,binding,_=_mesh(rig,skin,labels)
    skin.data.calc_loop_triangles()
    tri=np.asarray([t.vertices[:] for t in skin.data.loop_triangles])
    sign=1 if side=="l" else -1
    center=base[tri].mean(1)
    length=np.linalg.norm(pivots[0]-pivots[1])
    inside=(sign*center[:,0]>0.) & (sign*center[:,0]<sign*pivots[0,0]+length*.35)
    use=tri[inside & (center[:,2]>pivots[2,2]) & (center[:,2]<pivots[0,2]+.14*length)]
    if not len(use) or not np.any(fraction>0.):
        raise ValueError("원단과 비교할 다리 표면이 없습니다.")
    tree=BVHTree.FromPolygons(base.tolist(),use.tolist(),all_triangles=True)
    result=weights.copy()
    for i in np.flatnonzero(fraction>0.):
        location,_,idx,dist=tree.find_nearest(points[i])
        face=use[idx]
        if dist>length*.08:
            raise ValueError("다리에 밀착한 원단에만 표면 추종을 지정하세요.")
        blend=np.maximum(0.,np.array(poly_3d_calc(base[face].tolist(),location))@binding[face])
        if blend.sum()<.998:
            raise ValueError("안쪽 표면의 웨이트가 누락되었습니다.")
        result[i]+=fraction[i]*(blend/blend.sum()-result[i])
    return close_hinges(points,result,labels,pivots,spec)


def _range(settings):
    a,b=settings.get("start_angle",30.),settings.get("full_angle",77.)
    if not 0.<=a<b<=100. or b-a<10.:
        raise ValueError("고관절 지지 시작과 끝을 확인하세요.")
    return a,b


def hip_waves(rotations,side,settings=None):
    """골반 기준의 허벅지 회전에서 굽힘과 모음을 분리한다."""
    sign=1 if side=='l' else -1
    if side not in ('l','r') or not np.isfinite(rotations).all():
        raise ValueError("고관절 축 또는 회전을 확인하세요.")
    turn=np.degrees(np.arctan2(rotations[:,1,2],rotations[:,2,2]))
    inward=sign*np.degrees(np.arcsin(np.clip(rotations[:,0,2],-1.,1.)))
    start,full=_range(settings or {})
    return {"Fold":cubic((turn-start)/(full-start)),"Cross":cubic((inward-4.)/9.),
            "Kick":cubic((-turn-13.)/22.),
            "Spread":cubic((turn-4.)/76.)}


def hip_deltas(points,root,hip,knee,weights,side,settings):
    """체격에 맞춰 국소적으로 골반 앞쪽 압축과 양쪽 허벅지 안쪽의 긴장을 나눈다."""
    scale=np.linalg.norm(knee-hip)/.356
    if side not in ("l","r") or scale<1.e-5:
        raise ValueError("고관절 보정의 방향과 다리 길이를 확인하세요.")
    sign=1 if side=="l" else -1
    x,y,z=((points-root)/scale).T
    u=np.abs(x)
    limits=dict(lift=.004,press=.013,open=.010,fan=.004,upper=.022,
                ceiling=.009,depth=.041,crease=.065,blend=.75,width=1.,drop=0.,kick=0.,room=0.,
                start_angle=30.,full_angle=77.,side_pad=0.,rear_pad=0.,crest_raise=0.)
    if set(settings)-set(limits):
        raise ValueError("등록되지 않은 고관절 보정값이 있습니다.")
    limits.update(settings)
    if not (all(np.isfinite(d)for d in limits.values()) and limits["depth"]>0.
            and 0.<=limits["blend"]<=1. and .5<=limits["width"]<=2.):
        raise ValueError("고관절 보정의 깊이와 강도를 확인하세요.")
    _range(limits)
    if not all(0.<=limits[k]<=.025 for k in ("side_pad","rear_pad","crest_raise")):
        raise ValueError("골반 뒤쪽·옆쪽의 보정량을 확인하세요.")
    gate=cubic((.098-u/limits["width"])/.060)*cubic((-y+.010)/.055)
    gate*=cubic((limits["ceiling"]-z)/limits["depth"])*cubic((z+.175)/.093)
    edge=cubic((z+limits["crease"]-.22*u+.028)/.056)
    bias=cubic((sign*x+.017)/.034)
    fold=np.column_stack((sign*limits["fan"]*cubic(sign*x/.026),
                          bias*((1.-edge)*limits["press"]+edge*limits["upper"]),
                          bias*(edge*limits["lift"]+(1.-edge)*limits["drop"])))
    fold*=scale*gate[:,None]
    if limits["side_pad"] or limits["rear_pad"] or limits["crest_raise"]:
        # 접힌 고관절 앞의 압축을 옆과 뒤, 이어진 허리로 분산한다. 좌우 영향 합은 1이다.
        side_bias=cubic((sign*x+.038)/.076)
        belt=cubic((z+.11)/.085)*cubic((.157-z)/.134)
        rear=cubic((y+.01)/.082)
        outer=cubic((u-.06)/.065)
        high=cubic((z+.058)/.084)*cubic((.169-z)/.115)
        away=cubic((y+.094)/.067)
        fold+=np.column_stack((np.sign(x)*limits["side_pad"]*belt*outer,
                               limits["rear_pad"]*belt*rear,
                               limits["crest_raise"]*high*away))*side_bias[:,None]*scale
    leg=cubic(sign*x/.008)*cubic((.064-u)/.041)*cubic((-.042-z)/.043)
    leg*=cubic((z+.198)/.078)*cubic((.073-np.abs(y))/.047)
    cross=np.zeros_like(points)
    # 안쪽 접촉을 피할 때 바깥쪽 피부도 같은 쪽으로 이동해야 둘레가 눌리지 않는다.
    reach=cubic((sign*x-.014)/.055)*cubic((.20-u)/.055)
    reach*=cubic((-.022-z)/.056)*cubic((z+.278)/.112)*cubic((.150-np.abs(y))/.074)
    cross[:,0]=sign*scale*(leg*limits["open"]+reach*limits["room"])
    # 두 다리의 경계에서는 작은 모서리 하나가 크게 늘어날 수 있다. 정점 위치를
    # 평활화하지 않고, 이웃 피부의 변위만 사용해 경계의 당김을 분담한다.
    power=cubic((.037-u)/.027)*cubic((.064-np.abs(y-.012))/.042)
    power*=cubic((-.022-z)/.038)*cubic((z+.14)/.048)*limits["blend"]
    ids=np.flatnonzero(power>0.)
    neighbors=np.flatnonzero((u<.078)&(z<.012)&(z>-.176)&(np.abs(y)<.116))
    smooth=np.zeros_like(points)
    delta=_turn(np.array([-1.,0.,0.]),radians(68.))-np.eye(3)
    support=_turn(np.array([-1.,0.,0.]),radians(68.*.351))-np.eye(3)
    a,b=weights.T
    local=points-hip
    movement=(local@delta.T)*a[:,None]+(local@support.T)*b[:,None]
    for start in range(0,len(ids),256):
        p=ids[start:start+256]
        dist=(points[p,None]-points[neighbors])/(scale*.010)
        g=np.exp(-.5*np.sum(dist*dist,axis=2))
        g/=g.sum(1,keepdims=True)
        diff=(g@movement[neighbors]-movement[p])*power[p,None]
        transform=np.eye(3)+a[p,None,None]*delta+b[p,None,None]*support
        smooth[p]=np.linalg.solve(transform,diff[...,None])[...,0]
    kick=np.zeros_like(points)
    if limits["kick"]:
        # 뒤로 찬 다리에서만 엉덩이 아래와 허벅지 위를 벌린다.
        back=cubic((.085-np.abs(sign*x-.069))/.053)*cubic((y-.008)/.050)
        back*=cubic((z+.147)/.065)*cubic((.037-z)/.053)
        level=cubic((z+.069)/.054)
        kick[:,2]=scale*back*(level-.5)*limits["kick"]
    return {"Fold":fold,"Cross":cross,"Spread":smooth,"Kick":kick}


def add_keys(ob,neutral,local,entries,name,side,label,index,offset):
    if not len(offset) or np.abs(offset).max()<.000001:
        return
    if not ob.data.shape_keys:
        ob.shape_key_add(name="Basis",from_mix=False)
        ob.data.shape_keys.name="Flex."+ob.name
    if name in ob.data.shape_keys.key_blocks:
        raise ValueError("중복된 관절 보정 키 "+name)
    block=ob.shape_key_add(name=name,from_mix=False)
    data=neutral.copy()
    data[index]+=offset@local.T
    block.data.foreach_set("co",data.ravel())
    block.value=0.
    entries.append((block,side,label))


def attach(ctx,parts,hips=(),settings=None,leg_fit=None):
    """선발된 기준 메시와 기존 표정 채널을 고정하고 부위별로 새 키만 덧붙인다."""
    rig=ctx.rig
    out=[]
    bones=rig.data.bones
    if len(set(parts))!=len(parts) or set(parts)-set(ctx.objects):
        raise ValueError("무릎과 함께 움직일 재료에 중복 또는 누락이 있습니다.")
    if len(set(hips))!=len(hips) or set(hips)-set(ctx.objects):
        raise ValueError("고관절과 함께 움직일 재료에 중복 또는 누락이 있습니다.")
    leg_fit=leg_fit or {}
    if set(leg_fit)-(set(hips)&set(parts)):
        raise ValueError("밀착 원단을 무릎·고관절과 함께 등록하세요.")
    for name in dict.fromkeys([*parts,*hips]):
        ob=ctx.objects[name]
        labels=[key+side for side in ("l","r") for key in ("thigh_","calf_","Support_calf_")]
        neutral,xyz,weights,local=_mesh(rig,ob,labels)
        entries=[]
        support_groups=hip_area([group.name for group in ob.vertex_groups])
        hip_mask=np.array([any(m.group in support_groups and m.weight>0. for m in v.groups)
                           for v in ob.data.vertices],dtype=bool)
        for i,side in enumerate(("l","r")):
            pivots=np.array([bones[k+"_"+side].head_local for k in ("thigh","calf","foot")])
            fraction=float(rig.pose.bones["Support_calf_"+side]["중간 회전"])
            w=weights[:,3*i:3*i+3]
            # 보정이 끝나는 구간 바깥의 발목과 고관절은 원래 제어를 따른다.
            active=np.flatnonzero(w.sum(1)>.999)
            if name in parts:
                if not len(active):
                    continue
                for degree in STOPS[1:]:
                    add=offsets(xyz[active],w[active],pivots,side,degree,fraction)
                    add_keys(ob,neutral,local,entries,f"KneeFold_{side}_{degree:03d}",side,degree,active,add)
            if name in hips:
                root=np.array(bones['pelvis'].head_local)
                prior=np.zeros((len(xyz),2))
                mapping={g.index:i for i,k in enumerate(("thigh_"+side,"Support_thigh_"+side))
                         if (g:=ob.vertex_groups.get(k)) is not None}
                for v in ob.data.vertices:
                    for g in v.groups:
                        if g.group in mapping:
                            prior[v.index,mapping[g.group]]=g.weight
                values=hip_deltas(xyz,root,*pivots[:2],prior,side,settings or {})
                for value in values.values():
                    value[~hip_mask]=0.
                if name in leg_fit and leg_fit[name]["side"]==side:
                    room=leg_space(xyz,pivots,side,leg_fit[name])
                    values["Fold"]+=room["Fold"]
                    values["Ankle"]=room["Ankle"]
                for label,shift in values.items():
                    add_keys(ob,neutral,local,entries,"Hip"+label+"_"+side,side,label,slice(None),shift)
        if not entries:
            raise ValueError("등록한 하체 굽힘 재료에 작동하는 점이 없습니다. "+name)
        out.append((ob.data.shape_keys,entries))
    return out


def bake(clip,frames,items,poses,solver):
    """눈꺼풀과 무릎이 한 메시라면 같은 액션 슬롯에 기록한다."""
    from .locomotion import _channel,_bag,_store
    if not items:
        return
    curves={}
    for side in ("l","r"):
        angles=[np.degrees(2.*np.arccos(np.clip(abs(p["calf_"+side].w),0.,1.))) for p in poses]
        curves[side]=channel(angles)
        ankle=[np.degrees(2.*np.arccos(np.clip(abs(p["foot_"+side].w),0.,1.))) for p in poses]
        curves[side]["Ankle"]=cubic((np.asarray(ankle)-2.)/12.)
        joint="thigh_"+side
        rest=solver.rest[joint]
        rotations=np.array([(rest@p[joint]@rest.inverted()).to_matrix() for p in poses])
        curves[side].update(hip_waves(rotations,side,solver.cfg.get("hip_fit")))
    for keys,entries in items:
        slot=next((s for s in clip.slots if s.target_id_type=="KEY" and s.name_display==keys.name),None)
        new=slot is None
        if new:
            slot,bag=_bag(clip,"KEY",keys.name)
        else:
            bag=clip.layers[0].strips[0].channelbag(slot)
        for block,side,degree in entries:
            _channel(bag,block.path_from_id("value"),0,frames,curves[side][degree])
        if new:
            _store(keys,clip,slot)
