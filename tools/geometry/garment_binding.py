"""몸판 위의 끈과 그 위에 단 금속 장식의 움직임을 맞춘다."""

import numpy as np


def segments(count,ends):
    """지정된 각 부품은 서로 붙지 않은 하나의 단단한 장식이다."""
    if not ends or any(type(i)!=int for i in ends) or ends[-1]!=count:
        raise ValueError("장식의 끝 정점 번호를 확인하세요.")
    a=0
    for end in ends:
        if end-a<4:
            raise ValueError("버클 구간은 겹치지 않게 오름차순으로 등록하세요.")
        yield slice(a,end)
        a=end


def fit_offsets(vertices,binding,targets,matrices):
    """안쪽 천이 가리키는 위치에 강체를 맞추고, 원래 스킨 혼합의 역변환을 구한다."""
    w=binding.mean(axis=0)
    if np.abs(binding-w).max()>1.e-5 or abs(w.sum()-1.)>1.e-5:
        raise ValueError("각 장식의 본 분담은 해당 장식 전체에서 일정해야 합니다.")
    center=vertices.mean(axis=0)
    local=vertices-center
    if np.linalg.matrix_rank(local)<2:
        raise ValueError("회전을 정하려면 일직선에 있지 않은 장착점이 필요합니다.")
    if not np.allclose(targets.sum(1),1.,atol=1.e-5) or (targets<0.).any():
        raise ValueError("몸판 가중치를 확인하세요.")
    # 같은 천을 따르는 지점의 중심과 공분산만 프레임마다 필요하다.
    vertices4=np.column_stack((vertices,np.ones(len(vertices))))
    moment=targets[:,:,None]*vertices4[:,None,:]
    centroid=np.einsum("jk,tjik->ti",moment.mean(0),matrices)
    tensor=np.einsum("na,njk->ajk",local,moment)
    covariance=np.einsum("ajk,tjik->tai",tensor,matrices)
    left,_,right=np.linalg.svd(covariance)
    mirrored=np.linalg.det(left@right)<0.
    right[mirrored,-1,:]*=-1.
    rigid=(left@right).transpose(0,2,1)
    existing=np.einsum("j,tjik->tik",w,matrices)
    if np.min(np.linalg.det(existing[:,:,:3]))<.15:
        raise ValueError("버클의 원래 스킨 혼합이 지나치게 눌립니다.")
    inv=np.linalg.inv(existing[:,:,:3])
    move=(inv@(centroid-existing[:,:,3])[...,None])[...,0]-center
    mapping=np.concatenate((inv@rigid-np.eye(3),move[...,None]),axis=2)
    return np.column_stack((local,np.ones(len(local)))),mapping


def bases(tables,tolerance):
    """장식별 아핀 보정의 공통 성분을 나누고 실제 정점 최대 오차로 끝을 정한다."""
    if not 0.<tolerance<=.0002 or not tables:
        raise ValueError("장식의 정점 허용 오차는 0.2 mm 이내로 지정하세요.")
    scales=[]
    for local,_ in tables:
        scale=np.maximum(np.abs(local).max(0),.0005)
        scales.append(np.tile(scale,3))
    scales=np.hstack(scales)
    record=np.hstack([m.reshape(len(m),12) for _,m in tables])*scales
    if not np.isfinite(record).all():
        raise ValueError("장식의 회전과 위치가 유효하지 않습니다.")
    u,values,vt=np.linalg.svd(record,full_matrices=False)
    residue=record.copy()
    for wave,scale,base in zip(u.T,values,vt,strict=True):
        # 모든 원래 점에 대한 보수적인 상한이다. 강한 축과 약한 축을 독립적으로 잰다.
        upper=np.linalg.norm(np.abs(residue.reshape(len(residue),-1,3,4)).sum(3),axis=2)
        if upper.max()<tolerance:
            return
        direction=base*scale
        residue-=wave[:,None]*direction
        matrices=(direction/scales).reshape(-1,3,4)
        shift=np.vstack([pts@m.T for (pts,_),m in zip(tables,matrices,strict=True)])
        for sign in (1.,-1.):
            lifted=np.maximum(wave*sign,0.)
            peak=lifted.max()
            if peak>1.e-8:
                yield lifted/peak,shift*(sign*peak)


def arm_transforms(rig,clip,names):
    """편집본 Action의 실제 FK와 휴식 축을 조합한다. 월드 평행이동은 공통으로 상쇄된다."""
    from mathutils import Quaternion
    slot=next(s for s in clip.slots if s.target_id_type=="OBJECT")
    bag=clip.layers[0].strips[0].channelbag(slot)
    a,b=map(int,clip.frame_range)
    frames=range(a,b+1)
    ident=np.broadcast_to(np.eye(4),(len(frames),4,4))
    cache={}
    def chain(name):
        if name in cache:
            return cache[name]
        bone=rig.pose.bones[name]
        prev=chain(bone.parent.name) if bone.parent else ident
        if bone.rotation_mode!="QUATERNION" and any(
                bag.fcurves.find(bone.path_from_id("rotation_euler"),index=i) for i in range(3)):
            raise ValueError("장식이 붙는 관절은 회전 사원수로 구워야 합니다.")
        local=ident.copy()
        path=bone.path_from_id("rotation_quaternion")
        curves=[bag.fcurves.find(path,index=i)for i in range(4)]
        if any(curves):
            if not all(curves):
                raise ValueError("회전 성분이 누락된 장착 관절입니다. "+name)
            local[:,:3,:3]=np.asarray([Quaternion(tuple(c.evaluate(t)for c in curves)).normalized().to_matrix()
                                        for t in frames])
        for i in range(3):
            c=bag.fcurves.find(bone.path_from_id("location"),index=i)
            if c:
                local[:,i,3]=[c.evaluate(t)for t in frames]
            c=bag.fcurves.find(bone.path_from_id("scale"),index=i)
            if c:
                local[:,:3,i]*=np.asarray([c.evaluate(t)for t in frames])[:,None]
        rest=np.asarray(bone.bone.matrix_local)
        cache[name]=prev@rest@local@np.linalg.inv(rest)
        return cache[name]
    return np.stack([chain(k)[:,:3,:] for k in names],1)


def surface_weights(rig,fabric,xyz,labels,first,limit):
    """안단을 제외한 몸판의 겉면에서 가까운 삼각형을 찾는다."""
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    from .flexion import _mesh
    from .posture_cloth import exposed
    from .articulation import _compact
    if not .0<limit<=.05 or type(first)!=int or first<0:
        raise ValueError("안쪽 천의 겉면 범위와 최대 거리를 확인하세요.")
    _,surface,skin,_=_mesh(rig,fabric,labels)
    mesh=fabric.data
    mesh.calc_loop_triangles()
    faces=exposed(np.asarray([f.vertices[:] for f in mesh.loop_triangles]),first)
    tree=BVHTree.FromPolygons(surface.tolist(),faces.tolist(),all_triangles=True)
    hits=[tree.find_nearest(p)for p in xyz]
    if not hits or max(d for p,n,i,d in hits)>limit:
        raise ValueError("장식과 추종할 원단의 최대 거리가 설정을 넘습니다.")
    corners=faces[[i for p,n,i,d in hits]]
    blend=np.array([poly_3d_calc(surface[tri].tolist(),row[0]) for tri,row in zip(corners,hits,strict=True)])
    w=np.maximum(0.,np.einsum("ij,ijk->ik",blend,skin[corners]))
    if w.sum(1).min()<.999:
        raise ValueError("피부 겉면에 필요한 가중치가 없습니다.")
    idx,values=_compact(np.zeros_like(w),w,labels)
    if len(idx)!=len(xyz):
        raise ValueError("겉면 정점 누락")
    return values


def set_weights(ob,labels,old,new):
    for i,name in enumerate(labels):
        if not np.any(np.abs(old[:,i]-new[:,i])>1.e-7):
            continue
        g=ob.vertex_groups.get(name) or ob.vertex_groups.new(name=name)
        ids=np.flatnonzero(old[:,i]>0.)
        if len(ids):
            g.remove(ids.tolist())
        for j in np.flatnonzero(new[:,i]>0.):
            g.add([int(j)],float(new[j,i]),"REPLACE")
    ob.update_tag()


def bind(ctx,config,clips):
    """부드러운 끈은 웨이트로, 금속은 단위 회전과 이동의 보정 키로 연결한다."""
    from .flexion import _mesh
    from .locomotion import _channel,_bag,_store
    rig=ctx.rig
    labels=[b.name for b in rig.data.bones if b.use_deform]
    times=[np.arange(int(a.frame_range[0]),int(a.frame_range[1])+1)for a in clips]
    for name,spec in config.items():
        ob=ctx.objects[name]
        backing=ctx.objects[spec["base"]]
        if backing==ob or backing.data.shape_keys or ob.data.shape_keys:
            raise ValueError("같은 물체나 기존 표정이 있는 천의 장식은 별도 결합이 필요합니다.")
        neutral,xyz,existing,local=_mesh(rig,ob,labels)
        target=surface_weights(rig,backing,xyz,labels,spec.get("front",0),spec["distance_m"])
        if "ends" not in spec:
            set_weights(ob,labels,existing,target)
            continue
        sel=(np.maximum(existing.max(0),target.max(0))>0.)
        names=[k for k,ok in zip(labels,sel,strict=True)if ok]
        matrices=np.concatenate([arm_transforms(rig,action,names) for action in clips])
        tables=[]
        for s in segments(len(neutral),spec["ends"]):
            tables.append(fit_offsets(xyz[s],existing[s][:,sel],target[s][:,sel],matrices))
        ob.shape_key_add(name="Basis",from_mix=False)
        keys=ob.data.shape_keys
        keys.name="Hardware."+name
        curves=[]
        for i,(wave,shift) in enumerate(bases(tables,spec.get("tolerance_m",.00005)),1):
            block=ob.shape_key_add(name=f"Fastening_{i:02}",from_mix=False)
            value=(neutral+shift@local.T).astype("f4")
            block.data.foreach_set("co",value.ravel())
            block.value=0.
            curves.append((block,wave))
        if not curves:
            raise ValueError("장식을 움직일 보정 키가 없습니다. "+name)
        start=0
        for clip,frames in zip(clips,times,strict=True):
            slot,bag=_bag(clip,"KEY",keys.name)
            for block,values in curves:
                _channel(bag,block.path_from_id("value"),0,frames,values[start:start+len(frames)])
            if clip!=clips[0]:
                _store(keys,clip,slot)
            start+=len(frames)
        active=next(s for s in clips[0].slots if s.target_id_type=="KEY"and s.name_display==keys.name)
        anim=keys.animation_data
        anim.action=clips[0]
        anim.action_slot=active
        ob["장식 구간"]=spec["ends"]
        ob.data.update()


def residual(points,now):
    """최적 강체 운동을 빼고 남는 최대 변형을 mm로 반환한다."""
    p=points-points.mean(axis=0)
    q=now-now.mean(axis=0)
    u,_,v=np.linalg.svd(p.T@q)
    if np.linalg.det(u@v)<0.:
        v[-1]*=-1.
    return float(1000.*np.linalg.norm(p@(u@v)-q,axis=1).max())


def waist(points,weights,index,lower,upper):
    """위쪽은 원래 몸판을 따르고, 밑단만 골반에 묶인 치마와 같은 방향으로 보낸다."""
    from .posture_cloth import _smooth
    if not 0.<upper-lower<.5 or not 0<=index<weights.shape[1]:
        raise ValueError("허리와 옷단의 높이 또는 골반 주관절이 잘못됐습니다.")
    fraction=_smooth(points[:,2],upper,lower)
    result=weights*(1.-fraction[:,None])
    result[:,index]+=fraction
    return result


def arm_edge(points,spec):
    """어깨와 맞닿는 천의 좌우·앞뒤·위아래 범위를 따로 제한한다."""
    from .posture_cloth import _smooth
    lo,hi=spec["side_m"]
    near,far=spec["depth_m"]
    bottom,low,high,top=spec["height_m"]
    gain=spec["share"]
    if not (0.<=lo<hi and 0.<=near<far and bottom<low<=high<top and 0.<gain<=1.):
        raise ValueError("어깨 원단을 안쪽에 맞추는 범위를 확인하세요.")
    x,y,z=points.T
    cutoff=_smooth(np.abs(x),lo,hi)*_smooth(np.abs(y),far,near)
    return gain*cutoff*_smooth(z,bottom,low)*_smooth(z,top,high)


def strap_weight(points,spec):
    """고정 브래킷은 장치에 두고 몸판에 박은 쪽만 기준 피부의 회전을 분담한다."""
    from .posture_cloth import _smooth
    side=spec["side"]
    center=spec["inside_m"]
    edge=spec["outside_m"]
    stop=spec.get("fixed",0)
    if (side not in ("l","r") or not 0.<=center<edge or type(stop)!=int
            or not 0<=stop<len(points)):
        raise ValueError("어깨끈의 좌우, 단단한 부분과 피부에 잇는 구간을 확인하세요.")
    x=points[:,0]*(1 if side=="l" else -1)
    output=_smooth(x,edge,center)
    output[:stop]=0.
    if not np.any(output>.99):
        raise ValueError("몸판에 남기는 끈의 고정점이 없습니다.")
    return output


def align(ctx,settings):
    """가슴과 치마의 서로 다른 추종량을 구간별로 분리한다. 외곽선 부속에도 같은 규칙을 적용한다."""
    from .flexion import _mesh
    from .articulation import _compact
    waist_cfg=settings.get("waist_follow",{})
    upper_cfg=settings.get("arm_edges",{})
    skirt=waist_cfg.get("parts",[])
    straps=settings.get("tethers",{})
    if set(straps).intersection(upper_cfg):
        raise ValueError("같은 원단에 어깨와 끈 연결을 이중 적용하지 마세요.")
    if set(skirt)-set(settings.get("skirts",[])):
        raise ValueError("허리의 겉단은 안쪽 원단과 같은 접힘 동작이 필요합니다.")
    rig=ctx.rig
    skin=ctx.objects[settings["skin"]]
    labels=[b.name for b in rig.data.bones if b.use_deform]
    for name in dict.fromkeys([*skirt,*upper_cfg,*straps]):
        ob=ctx.objects[name]
        if ob==skin:
            raise ValueError("몸판 추종으로 기준 피부를 바꿀 수 없습니다.")
        _,p,original,_=_mesh(rig,ob,labels)
        result=original.copy()
        if name in skirt:
            result=waist(p,result,labels.index(settings.get("hips","pelvis")),*waist_cfg["height_m"])
        if name in upper_cfg or name in straps:
            spec=upper_cfg[name]if name in upper_cfg else straps[name]
            frac=arm_edge(p,spec)if name in upper_cfg else strap_weight(p,spec)
            rows=frac>1.e-7
            if not np.any(rows):
                raise ValueError(name+"의 어깨 맞춤 범위에 원단이 없습니다.")
            close=surface_weights(rig,skin,p[rows],labels,0,spec["distance_m"])
            result[rows]+=(close-result[rows])*frac[rows,None]
        idx,revised=_compact(original,result,labels)
        result[idx]=revised
        set_weights(ob,labels,original,result)


def shoulder_slide(rotation,settings):
    """팔을 들면서 비틀 때만 어깨의 강체 장착물을 지지대 방향으로 민다."""
    from .posture_cloth import _smooth
    x,y=settings["swing"]
    z,w=settings["twist"]
    direction=np.asarray(settings["offset_m"],float)
    if not (-1.<=x<y<=1. and -1.<=z<w<=1. and direction.shape==(3,) and
            np.isfinite(direction).all() and 0.<np.linalg.norm(direction)<=.04):
        raise ValueError("어깨 장식의 회전 구간과 이동량을 확인하세요.")
    gain=_smooth(rotation[0][2],x,y)*_smooth(rotation[2][1],z,w)
    return gain*direction
