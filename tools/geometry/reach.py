"""머리 위로 팔을 들어 올릴 때 쇄골에서 위팔로 이어지는 피부와 소매의 곡선을 유지한다."""
import numpy as np


def _ease(t):
    u=np.clip(t,0.,1.)
    return u*u*(3.-2.*u)


def region(points,pivot,axis,side,fullness=.155):
    """머리를 향한 어깨 안쪽은 닫히고 겨드랑이 쪽은 펼쳐지는 원호를 잡는다."""
    length=np.linalg.norm(axis)
    if length<1.e-5 or side not in (-1,1) or pivot[0]*side<=0:
        raise ValueError("어깨 기준점의 좌우·길이 확인")
    x,y,z=((points-pivot)/length).T
    x=x*side
    # 목 둘레와 반대 어깨로 넘어가지 않게 지지 범위를 끊는다.
    w=_ease((x+.40)/.156)*_ease((z+.249)/.176)*_ease((.434-y)/.307)*_ease((.600+y)/.38)
    w*=_ease((.86-x)/.32)*_ease((.50-z)/.19)*_ease(points[:,0]*side/(.12*length))
    angle=(165.-np.degrees(np.arctan2(z,x)))%360.
    blend=np.minimum(angle/214.,(360.-angle)/146.)
    if not 0<=fullness<=.25:raise ValueError("어깨 마루의 지지량을 확인하세요.")
    v=points-pivot
    d=np.linalg.norm(v,axis=1)/length
    # 가장 안쪽은 목 시보리 고정점이다. 보정이 목둘레까지 번지지 않게 감쇠한다.
    # 어깨 뒤의 겨드랑이 주름은 등판의 지지선으로 돌아간다.
    support=fullness*(1.-.43*_ease((y-.128)/.106))
    cap=points+v*(support*_ease((.525-d)/.213)*_ease((x+.255)/.135))[:,None]
    return w,blend,cap


def weight(rotation,axis,s):
    """몸통의 기울기를 제거한 상완이 바깥으로 벌어지며 올라갈 때만 작동한다."""
    forward=rotation@(axis/np.linalg.norm(axis))
    return _ease((s*forward[0]-.36)/.24)*_ease((forward[2]+.37)/.60)


def bend(points,pivot,fraction,clavicle,arm):
    """쇄골의 움직이는 좌표계에서 각 정점까지의 거리를 보존하며 팔 회전을 분담한다."""
    Q=clavicle[:,:3].T@arm[:,:3]
    a=np.array([Q[2,1]-Q[1,2],Q[0,2]-Q[2,0],Q[1,0]-Q[0,1]])
    norm=np.linalg.norm(a)
    theta=np.arctan2(norm,np.trace(Q)-1.)
    if theta>np.deg2rad(165.):
        raise ValueError("쇄골과 위팔의 상대 회전이 너무 커서 이동 방향이 뒤집힙니다.")
    direction=a/max(norm,1.e-10)
    r=points-pivot
    phi=(fraction*theta)[:,None]
    d=np.cos(phi)
    y=r*d+np.cross(direction,r)*np.sin(phi)+(r@direction)[:,None]*(1.-d)*direction+pivot
    return y@clavicle[:,:3].T+clavicle[:,3]


def decompose(field,tolerance):
    """모든 표본의 최대 좌표 잔차를 직접 검사하고 GLB가 보간하는 0~1 키로 분리한다."""
    if field.ndim!=3 or not len(field) or not np.isfinite(field).all() or not 0<tolerance<=.00025:
        raise ValueError("동작의 좌표 또는 허용 오차 확인")
    vec=field.reshape(len(field),-1)
    error=vec.copy()
    gram=vec@vec.T
    _,waves=np.linalg.eigh(gram)
    small=[]
    for wave in waves.T[::-1]:
        if np.max(np.abs(error))<=tolerance and np.max(np.linalg.norm(error.reshape(field.shape),axis=2))<=tolerance:
            break
        coef=wave@vec
        error-=wave[:,None]*coef
        # 각 좌표의 주성분은 양·음 부호가 있으나 재생기의 키 입력은 0~1로 유지한다.
        # 음의 부분이 작은 축을 뒤집은 다음 공통 기준 파형 하나에만 상쇄량을 더한다.
        sign=1. if wave.max()>=-wave.min() else -1.
        wave=wave*sign
        coef*=sign
        small.append((wave,coef))
    if np.max(np.abs(error))>tolerance:raise ValueError("어깨 보정의 잔차가 너무 큽니다.")
    if not small:return
    base=np.maximum.reduce([np.abs(t)/t.max()for t,_ in small])
    lift=np.zeros_like(vec[0])
    for t,coef in small:
        k=max(0.,-np.min(t/np.maximum(base,1.e-14)))
        gain=np.maximum(t+k*base,0.)
        lift-=k*coef
        yield gain/gain.max(),(coef*gain.max()).reshape(-1,3)
    if np.max(abs(lift))>1.e-10:yield base,lift.reshape(-1,3)

def values(keys,clip,rows,indices):
    """직전 공정의 천 여유와 팔꿈치·골반 보정이 걸린 상태의 점만 읽는다."""
    slot=next((s for s in clip.slots if s.target_id_type=="KEY" and s.name_display==keys.name),None)
    if slot is None:raise ValueError("어깨가 움직이는 메시의 슬롯 누락 "+keys.name)
    bag=clip.layers[0].strips[0].channelbag(slot)
    base=np.empty((len(keys.key_blocks[0].data),3),np.float32)
    keys.key_blocks[0].data.foreach_get("co",base.ravel())
    blocks={b.path_from_id("value"):b for b in list(keys.key_blocks)[1:]}
    result=np.broadcast_to(base[indices],(len(rows),len(indices),3)).copy()
    for curve in bag.fcurves:
        key=blocks.get(curve.data_path)
        if not key:continue
        if key.relative_key!=keys.key_blocks[0] or key.vertex_group or key.mute:
            raise ValueError("기저형 기준의 보정 키만 지원합니다. "+key.name)
        v=np.empty_like(base)
        key.data.foreach_get("co",v.ravel())
        diff=v[indices]-base[indices]
        if np.max(abs(diff))>1.e-9:
            gain=np.array([curve.evaluate(i)for i in rows])
            result+=gain[:,None,None]*diff
    return result,bag


def _bake_piece(ob,rig,labels,motions,zone,tolerance):
    from .flexion import _mesh
    from .locomotion import _channel
    neutral,points,skin,local=_mesh(rig,ob,labels)
    keys=ob.data.shape_keys
    if keys is None or not np.allclose(local,np.eye(3)) or not np.allclose(neutral,points):
        raise ValueError("기존 가동 키와 리그 좌표의 소재가 필요합니다. "+ob.name)
    mask=np.logical_or.reduce([q[0]>0. for q in zone])
    ids=np.flatnonzero(mask)
    if not len(ids):raise ValueError("어깨 지지 범위 밖의 부품 "+ob.name)
    w=skin[ids]
    use=w.max(0)>0
    w=w[:,use]
    if not np.allclose(w.sum(1),1.,atol=1.e-6):raise ValueError("어깨의 본 분담이 비었습니다.")
    series=[]; slots=[];used=[]
    for clip,frames,matrices,states in motions:
        sel=np.flatnonzero(np.maximum.reduce([s[0] for s in states])>1.e-8)
        posed,bag=values(keys,clip,frames[sel],ids)
        slots.append((frames,bag,sel))
        for i,f in enumerate(sel):
            A=matrices[f]
            mix=(w@A[use].reshape(int(use.sum()),12)).reshape(len(w),3,4)
            now=np.einsum("nij,nj->ni",mix[:,:,:3],posed[i])+mix[:,:,3]
            diff=np.zeros_like(now)
            for (where,fraction,cap),(drive,c,u,origin) in zip(zone,states,strict=True):
                if drive[f]<=1.e-8:continue
                target=bend(cap[ids],origin,fraction[ids],A[c],A[u])
                diff+=(target-now)*(drive[f]*where[ids,None])
            if np.min(abs(np.linalg.det(mix[:,:,:3])))<.02:raise ValueError("어깨 역스키닝의 특이점")
            series.append(np.linalg.solve(mix[:,:,:3],diff[:,:,None])[:,:,0])
    if not series:raise ValueError("팔 올리기 표본이 없습니다.")
    # 계산은 모든 표본으로 한다. 동작이 없는 정점은 저장하기 전에 원래 좌표로 둔다.
    field=np.array(series)
    recon=np.zeros_like(field)
    for i,(gain,offset) in enumerate(decompose(field,tolerance),1):
        name=f"Reach_{i:02d}"
        if name in keys.key_blocks:raise ValueError("어깨 가동 키 이름 중복 "+name)
        block=ob.shape_key_add(name=name,from_mix=False)
        co=neutral.copy()
        co[ids]+=offset
        block.data.foreach_set("co",co.ravel())
        block.value=0.
        recon+=gain[:,None,None]*(co[ids]-neutral[ids])
        a=0
        for frames,bag,sel in slots:
            channel=np.zeros(len(frames))
            channel[sel]=gain[a:a+len(sel)]
            _channel(bag,block.path_from_id("value"),0,frames,channel)
            a+=len(sel)
        used.append(name)
    peak=float(np.max(np.linalg.norm(field-recon,axis=2)))
    if peak>tolerance+.000002:raise ValueError("어깨 보정 내보내기 전 잔차 한도 초과")
    ob.data.update()
    return dict(keys=len(used),vertices=len(ids),poses=len(series),max_mm=peak*1000.)


def bake(ctx,settings,clips):
    """동작별 보정량을 계산한 뒤 공통 키로 저장한다. 중립이나 다른 클립에는 섞지 않는다."""
    from .garment_binding import arm_transforms
    rig=ctx.rig
    labels=[b.name for b in rig.data.bones if b.use_deform]
    def head(n):return np.array(rig.data.bones[n].head_local)
    sides=[]
    for s,side in ((1,"l"),(-1,"r")):
        c=labels.index("clavicle_"+side)
        u=labels.index("upperarm_"+side)
        p=head(labels[u])
        axis=head("lowerarm_"+side)-p
        sides.append((s,c,u,p,axis))
    motions=[]
    for clip in clips:
        frames=np.arange(int(clip.frame_range[0]),int(clip.frame_range[1])+1)
        matrices=arm_transforms(rig,clip,labels)
        spine=matrices[:,labels.index("spine_03"),:,:3]
        states=[]
        for s,c,u,p,axis in sides:
            rel=np.swapaxes(spine,1,2)@matrices[:,u,:,:3]
            gain=np.array([weight(q,axis,s) for q in rel])
            if max(gain[0],gain[-1])>1.e-8:raise ValueError("팔 올림의 복귀가 필요합니다.")
            states.append((gain,c,u,p))
        motions.append((clip,frames,matrices,states))
    from .flexion import _mesh
    data={}
    for name in settings["layers"]:
        ob=ctx.objects[name]
        _,points,_,_=_mesh(rig,ob,labels)
        zones=[region(points,p,axis,s,settings.get("fullness",.155))for s,c,u,p,axis in sides]
        data[name]=_bake_piece(ob,rig,labels,motions,zones,settings["tolerance_mm"]*.001)
    if not data:raise ValueError("어깨·소매 표본이 없습니다.")
    return data
