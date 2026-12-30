"""기본 피부의 일부를 복제해 만든 밀착 원단을 접힌 면의 바깥쪽으로 보정한다."""
import numpy as np


def outward(points, initial, triangles, support=.095):
    """인접한 모든 삼각형의 바깥 반공간 안으로 두께 방향을 반복 투영한다."""
    if not .0<support<.5 or points.shape!=initial.shape or points.ndim!=2 or points.shape[1]!=3:
        raise ValueError("밀착 원단의 위치·두께와 바깥 방향의 조건을 확인하세요.")
    a,b,c=points[triangles].transpose(1,0,2)
    normal=np.cross(b-a,c-a)
    area=np.linalg.norm(normal,axis=1,keepdims=True)
    length=np.linalg.norm(initial,axis=1,keepdims=True)
    if area.min()<1.e-12 or length.min()<1.e-8:
        raise ValueError("원단에 납작하게 접힌 면이나 두께 없는 점이 있습니다.")
    normal/=area
    v=initial/length
    for _ in range(36):
        dots=(v[triangles]*normal[:,None]).sum(2)
        if dots.min()>.96*support:
            break
        i,j=np.nonzero(dots<support)
        np.add.at(v,triangles[i,j],(.76*(support-dots[i,j]))[:,None]*normal[i])
        v/=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1.e-12)
    if not np.isfinite(v).all() or (v[triangles]*normal[:,None]).sum(2).min()<=0.:
        raise ValueError("두께 방향이 뒤집힙니다. 안쪽 피부의 접힘부터 확인하세요.")
    return v


def match(points,indices,back,faces,limit):
    """새 안단은 바로 아래에 있던 같은 원본 점과 면에만 연결한다."""
    if not 0.<limit<=.01 or len(points)<3 or len(points)>len(back):
        raise ValueError("피부와 밀착하는 한 겹의 원단만 지정하세요.")
    matches=[]
    for start in range(0,len(points),48):
        dist=np.sum((points[start:start+48,None,:]-back[None,:,:])**2,axis=2)
        matches.append(np.argmin(dist,axis=1))
    chosen=np.concatenate(matches)
    gap=np.linalg.norm(points-back[chosen],axis=1)
    if np.unique(chosen).size!=len(points) or not (0.<gap.min() and gap.max()<=limit):
        raise ValueError("피부 대응이 중복되거나 여유 두께가 설정과 다릅니다.")
    # 순환 순서만 같은 면을 허용한다. 뒷면까지 정렬해 방향 차이를 숨기지 않는다.
    def canonical(row):
        a,b,c=row
        return min((a,b,c),(b,c,a),(c,a,b))
    valid={canonical(f)for f in faces}
    if not all(canonical(f)in valid for f in chosen[indices]):
        raise ValueError("안단과 피부의 삼각형 분할 또는 면 방향이 다릅니다.")
    return chosen


def reduce_basis(offsets,tolerance):
    """최대 정점 오차를 제한해 공통 굽힘을 양·음의 0~1 키로 분리한다."""
    if offsets.ndim!=3 or offsets.shape[2]!=3 or not np.isfinite(offsets).all() or not 0.<tolerance<=.00015:
        raise ValueError("원단 굽힘의 보정 표본과 허용 오차를 확인하세요.")
    raw=offsets.reshape(len(offsets),-1).astype(float)
    rest=np.max(np.abs(raw),axis=1)<1.e-7
    raw[rest]=0.
    left,sv,vt=np.linalg.svd(raw,full_matrices=False)
    for i,(column,scale,row)in enumerate(zip(left.T,sv,vt,strict=True)):
        if i%2==0 and np.linalg.norm(raw.reshape(offsets.shape),axis=2).max()<tolerance:
            return
        component=scale*row
        column[rest]=0.
        raw-=column[:,None]*component
        for sign in (1.,-1.):
            wave=np.maximum(0.,sign*column)
            peak=wave.max()
            if peak>1.e-7:
                yield wave/peak,component.reshape(-1,3)*peak*sign
    if np.linalg.norm(raw.reshape(offsets.shape),axis=2).max()>tolerance:
        raise ValueError("보정 키로 실제 원단을 재구성하지 못했습니다.")


def samples(clip,mesh,frame_ids,indices,to_rig):
    """해당 동작 슬롯의 실제 피부 변위만 사용한다. 다른 액션의 키는 섞지 않는다."""
    from .ocular_rig import _read
    result=np.zeros((len(frame_ids),len(indices),3))
    if not mesh.shape_keys:
        return result
    keys=mesh.shape_keys
    slot=next((k for k in clip.slots if k.target_id_type=="KEY"and k.name_display==keys.name),None)
    if not slot:
        return result
    channel=clip.layers[0].strips[0].channelbag(slot)
    home=_read(keys.key_blocks[0].data)[indices]
    for k in list(keys.key_blocks)[1:]:
        fc=channel.fcurves.find(k.path_from_id("value"))
        if not fc:
            continue
        delta=(_read(k.data)[indices]-home)@to_rig.T
        if np.max(abs(delta))>1.e-9:
            weight=np.asarray([fc.evaluate(float(t))for t in frame_ids])
            result+=weight[:,None,None]*delta
    return result


def fold_pressure(points, travel, triangles, strength):
    """두께가 접힌 피부 쪽으로 기우는 곳과 바로 이웃한 모서리에서만 눌린다."""
    if not 0.<strength<=.5 or points.shape!=travel.shape:
        raise ValueError("원단의 압박 한도와 정점 대응을 확인하세요.")
    a,b,c=points[triangles].transpose(1,0,2)
    n=np.cross(b-a,c-a)
    area=np.linalg.norm(n,axis=1,keepdims=True)
    length=np.linalg.norm(travel,axis=1,keepdims=True)
    if not np.isfinite(area).all() or not np.isfinite(length).all() or area.min()<1.e-12 or length.min()<1.e-8:
        raise ValueError("눌린 원단의 삼각형과 바깥 방향이 필요합니다.")
    near=np.ones(len(points))
    raw=((n/area)[:,None]*(travel/length)[triangles]).sum(2)
    np.minimum.at(near,triangles,raw)
    # 이웃한 한 줄만 공유한다. 제자리와 완만한 굽힘은 두께와 면적을 보존한다.
    np.minimum.at(near,triangles,near[triangles].min(1)[:,None])
    t=np.clip((-near-.22)/.54,0.,1.)
    return (1.-strength*t*t*(3.-2.*t))[:,None]


def cut_coordinates(surface, triangles, cut, faces, count):
    """잘린 띠의 점을 원본 삼각형의 면적 좌표로 복원한다. 다른 겹은 끌어오지 않는다."""
    if type(count)!=int or count<=0 or len(cut)!=count or len(faces)!=count:
        raise ValueError("원단을 자른 뒤 붙는 점 수가 달라졌습니다.")
    a,b,c=surface[triangles[faces]].transpose(1,0,2)
    basis=np.stack((a-c,b-c),axis=2)
    if np.min(np.linalg.norm(np.cross(a-c,b-c),axis=1))<1.e-12:
        raise ValueError("잘린 띠의 기준 삼각형이 납작합니다.")
    v=(np.linalg.pinv(basis)@(cut-c)[...,None])[...,0]
    weights=np.column_stack([v,1.-v.sum(1)])
    weights[abs(weights)<1.e-5]=0.
    weights/=weights.sum(1,keepdims=True)
    support=triangles[faces]
    back=interpolate(surface,support,weights)
    if (not np.isfinite(weights).all() or weights.min()<0. or np.max(abs(back-cut))>5.e-7
            or len(np.unique(support[weights>0.]))!=len(surface)):
        raise ValueError("장착면 전체에서 안쪽 절단선과 모서리의 원래 위치를 복원할 수 없습니다.")
    return support,weights


def interpolate(points,anchors,weights):
    return np.einsum("ij,ijk->ik",weights,points[anchors])


def cut_map(sheet,tri,points,first,count):
    """메시에 역면과 운동복이 함께 있으면 독립된 운동복 범위에서만 찾는다."""
    from mathutils.bvhtree import BVHTree
    if type(first)!=int or not 0<=first<len(points):
        raise ValueError("이너의 시작 번호를 확인하세요.")
    tree=BVHTree.FromPolygons(sheet.tolist(),tri.tolist(),all_triangles=True)
    nearest=[tree.find_nearest(p,2.5e-7) for p in points[first:]]
    matches=[(first+i,h[2])for i,h in enumerate(nearest) if h[2] is not None]
    if not matches:
        raise ValueError("피부와 원단 사이에 일치하는 절단선이 없습니다.")
    ids,faces=np.asarray(matches,dtype=int).T
    tri_ids,weights=cut_coordinates(sheet,tri,points[ids],faces,count)
    return ids,tri_ids,weights


def add_bake(ob,neutral,ids,history,limit,clips,frame_ids,prefix):
    """기존 관절 키가 있으면 같은 슬롯에 더하고 별도 동작 트랙을 중복시키지 않는다."""
    from .locomotion import _bag,_channel,_store
    if not ob.data.shape_keys:
        ob.shape_key_add(name="Basis",from_mix=False)
        ob.data.shape_keys.name="Lining."+ob.name
    keys=ob.data.shape_keys
    curves=[]
    for i,(values,shift) in enumerate(reduce_basis(np.stack(history),limit),1):
        name=prefix+"_%03d"%i
        if name in keys.key_blocks:
            raise ValueError("중복 밀착 보정 키 "+name)
        block=ob.shape_key_add(name=name,from_mix=False)
        data=neutral.copy()
        data[ids]+=shift
        block.data.foreach_set("co",np.ascontiguousarray(data,"f4").ravel())
        block.value=0.
        curves.append((block,values))
    if not curves:
        raise ValueError("주어진 가동 범위에 별도 밀착 보정이 필요하지 않습니다. "+ob.name)
    at=0
    for clip,frames in zip(clips,frame_ids,strict=True):
        existing=[s for s in clip.slots if s.target_id_type=="KEY" and s.name_display==keys.name]
        if existing:
            if len(existing)!=1:
                raise ValueError("이너의 동작 슬롯이 중복됐습니다. "+clip.name)
            bag=clip.layers[0].strips[0].channelbag(existing[0])
        else:
            slot,bag=_bag(clip,"KEY",keys.name)
            if clip==clips[0]:
                anim=keys.animation_data_create()
                anim.action=clip
                anim.action_slot=slot
            else:
                _store(keys,clip,slot)
        for block,wave in curves:
            _channel(bag,block.path_from_id("value"),0,frames,wave[at:at+len(frames)])
        at+=len(frames)
    ob["밀착 대응점"]=len(ids)
    ob.data.update()


def require_layers(settings,body,groups):
    """한 겹을 더 연결한 경우 편집본과 교환본에서 필요한 세 경계를 빠짐없이 등록한다."""
    for outer,fit in settings.items():
        if "underlayer" not in fit:
            continue
        spec=fit["underlayer"]
        name=spec["part"]
        if len({body,name,outer})!=3:
            raise ValueError("안쪽 피부·이너·겉단을 서로 다른 부품으로 지정하세요.")
        registered=any(r.get("after",{}).get(name)==spec["first"] and name in r["equipment"] and
                       {body,outer}<=set(r["clear"])for r in groups)
        closed=any(outer in r.get("self",[]) and body in r["clear"]for r in groups)
        if not registered or not closed:
            raise ValueError("이너 양쪽과 겉단의 자기 접힘·피부 교차를 모두 등록하세요.")


class Underlayer:
    """피부와 겉단 사이의 운동복. 절단선이 있어 겉단의 점 개수와 다를 수 있다."""

    def __init__(self,ctx,labels,setting,ref,gap,tri):
        from .flexion import _mesh
        self.ratio=setting["ratio"]
        self.limit=setting["tolerance_m"]
        if not .05<self.ratio<.95 or set(setting)!={"part","ratio","tolerance_m","first","count"}:
            raise ValueError("이너의 두께 비와 절단선 등록을 확인하세요.")
        self.obj=ctx.objects[setting["part"]]
        self.neutral,p,w,self.local=_mesh(ctx.rig,self.obj,labels)
        self.ids,self.anchors,self.bary=cut_map(ref+self.ratio*gap,tri,p,setting["first"],setting["count"])
        self.points=p[self.ids]
        self.weights=w[self.ids]
        self.history=[]

    def moves(self,clip,frames):
        return samples(clip,self.obj.data,frames,self.ids,np.linalg.inv(self.local))

    def record(self,skin,cloth,matrices,delta):
        target=interpolate(skin+self.ratio*(cloth-skin),self.anchors,self.bary)
        local=np.linalg.solve(matrices[:,:,:3],(target-matrices[:,:,3])[...,None])[...,0]
        corr=(local-self.points-delta)@self.local.T
        # 면적 좌표의 단정도 왕복 오차만 있는 휴식 자세에는 보정 신호를 주지 않는다.
        self.history.append(corr if np.abs(corr).max()>=5.e-7 else np.zeros_like(corr))

    def finish(self,clips,frames):
        add_bake(self.obj,self.neutral,self.ids,self.history,self.limit,clips,frames,"Interlayer")


def fasten(ctx,anchor,settings,clips):
    from .flexion import _mesh
    from .garment_binding import arm_transforms
    rig=ctx.rig
    body=ctx.objects[anchor]
    labels=[b.name for b in rig.data.bones if b.use_deform]
    _,skin,skin_w,back=_mesh(rig,body,labels)
    to_rig=np.linalg.inv(back)

    def topology(obj):
        obj.data.calc_loop_triangles()
        return np.asarray([face.vertices[:]for face in obj.data.loop_triangles],dtype=int)
    base=topology(body)
    frame_ids=[np.arange(int(clip.frame_range[0]),int(clip.frame_range[1])+1) for clip in clips]
    for name,fit in settings.items():
        ob=ctx.objects[name]
        if ob.data.shape_keys:
            raise ValueError("밀착 겉단은 피부의 동작을 따릅니다. 원단 자체의 활성 키를 먼저 분리하세요.")
        neutral,p,weights,local=_mesh(rig,ob,labels)
        tri=topology(ob)
        ids=match(p,tri,skin,base,fit["limit_m"])
        ref=skin[ids]
        gap=p-ref
        thickness=np.linalg.norm(gap,axis=1,keepdims=True)
        mid=Underlayer(ctx,labels,fit["underlayer"],ref,gap,tri) if "underlayer" in fit else None
        if set(fit)-{"underlayer","limit_m","support","tolerance_m","pressure"}:
            raise ValueError("밀착 보정의 설정 이름을 확인하세요.")
        select=np.maximum(weights.max(0),skin_w[ids].max(0))>1.e-8
        if mid:
            select|=mid.weights.max(0)>1.e-8
        names=[s for s,yes in zip(labels,select,strict=True)if yes]
        inner=skin_w[ids][:,select]
        outer=weights[:,select]
        history=[]
        for clip,frames in zip(clips,frame_ids,strict=True):
            transform=arm_transforms(rig,clip,names)
            moves=samples(clip,body.data,frames,ids,to_rig)
            under=mid.moves(clip,frames) if mid else None
            for j,(delta,matrix) in enumerate(zip(moves,transform,strict=True)):
                m=(inner@matrix.reshape(len(names),12)).reshape(-1,3,4)
                s=(m[:,:,:3]@(ref+delta)[...,None])[...,0]+m[:,:,3]
                w=(outer@matrix.reshape(len(names),12)).reshape(-1,3,4)
                v=(w[:,:,:3]@gap[...,None])[...,0]
                direction=outward(s,v,tri,fit.get("support",.095))
                compression=fold_pressure(s,v,tri,fit["pressure"]) if "pressure" in fit else 1.
                target=s+direction*thickness*compression
                if mid:
                    trans=(mid.weights[:,select]@matrix.reshape(len(names),12)).reshape(-1,3,4)
                    mid.record(s,target,trans,under[j])
                local_target=np.linalg.solve(w[:,:,:3],(target-w[:,:,3])[...,None])[...,0]
                history.append((local_target-p)@local.T)
        add_bake(ob,neutral,np.arange(len(p)),history,fit.get("tolerance_m",.00008),clips,frame_ids,"Lining")
        if mid:
            mid.finish(clips,frame_ids)
