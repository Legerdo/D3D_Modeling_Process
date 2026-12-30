"""입 주변의 자세와 골격을 보존하며 사선에서 드러나는 볼과 하악의 접선을 맞춘다."""
from contextlib import contextmanager
from pathlib import Path
import json
import numpy as np


def _ease(x, lo, hi):
    u=np.clip((x-lo)/(hi-lo),0.,1.)
    return u*u*(3.-2.*u)


def relief(p, cheek, eye, *, cheek_forward=0., jaw_width=0., cheek_width=0.,
           arch_forward=0., arch_width=0., oral_side=0., chin_side=0., upper_side=0.,
           depth_only=False, cheek_level=.285, cheek_spread=.36, cheek_inner=0.):
    """오른쪽·위·앞이 양수인 좌표(mm)에서 필요한 변위만 반환한다.

    눈 사이 반폭은 가로·깊이의 단위, 눈에서 입까지의 거리는 세로 단위다.
    중심선, 뒤통수, 목과 안구 근처는 지킨다. 조형량 0이 기본이다.
    """
    p=np.asarray(p,dtype=float)
    mouth=cheek["mouth_z_m"]*1000.
    width=cheek["iris_dx_m"]*1000.
    height=cheek["eye_z_m"]*1000.-mouth
    values=[cheek_forward,jaw_width,cheek_width,arch_forward,arch_width,oral_side,chin_side,upper_side]
    if (p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all() or width<=0. or height<=0.
            or not np.isfinite([width,height,mouth,eye["r"],eye["z"],*eye["c"],*values]).all()
            or eye["r"]<=0 or max(map(abs,values))>.24):
        raise ValueError("볼 조형의 눈·입 좌표와 변위 범위를 확인하세요.")
    if not (.1<=cheek_level<=.7 and .1<=cheek_spread<=.55):
        raise ValueError("볼 지지 높이와 확산 폭을 눈과 입 사이에 맞추세요.")
    if not 0.<=cheek_inner<=1.5 or (cheek_inner and not depth_only):
        raise ValueError("안쪽 보호 폭은 깊이 단독 모드에서 양안 반폭의 0~1.5배 사이입니다.")
    if not isinstance(depth_only,bool):
        raise ValueError("볼 깊이만 조정할지는 참 또는 거짓으로 정합니다.")
    if depth_only and any((jaw_width,cheek_width,arch_width,chin_side)):
        raise ValueError("볼 깊이만 조정할 때 폭 또는 턱끝 조형은 함께 쓸 수 없습니다.")
    x,y,depth=p.T
    center_x=1000.*cheek.get("mid_x_m",0.)
    a=np.abs(x-center_x)
    v=(y-mouth)/height
    ratio=a/width
    theta=np.arctan2(a,depth)
    # 코와 눈구멍은 밀지 않는다. 바탕과 눈꺼풀 겉단에는 같은 연속장을 쓴다.
    inside=_ease(depth/width,.30,1.07)*_ease(ratio,.485,.732)
    focus=[a-eye["c"][0],y-eye["z"],depth-eye["c"][1]]
    gap=np.linalg.norm(np.column_stack(focus),axis=1)-eye["r"]
    shell=_ease(gap,2.5,12.)
    # 눈 높이를 넘어가는 이마, 목 아래와 반대편 손가락 등은 가동 영역에서 제외한다.
    region=_ease(v,1.035,.84)*_ease(v,-.51,-.39)*_ease(ratio,2.55,2.05)
    # 양쪽 볼의 앞면, 광대의 깊이, 아래턱의 가로 폭을 따로 다룬다.
    pad=np.exp(-np.square((v-cheek_level)/cheek_spread))*_ease(v,-.14,.125)*_ease(v,1.,.63)
    across=_ease(theta,.252,.64)*_ease(theta,1.4,.85)
    arch=np.exp(-np.square((v-.718)/.29))
    lower=_ease(v,-.51,-.198)*_ease(v,.30,-.045)*_ease(theta,.383,.82)*_ease(theta,1.5,1.13)
    foremost=pad*across*cheek_forward+arch*across*arch_forward
    side=pad*across*cheek_width+lower*jaw_width+arch*across*arch_width
    # 입 가까운 전환부에는 낮은 융기를 더하되 입술 중심이나 턱끝 자체는 옮기지 않는다.
    beside=_ease(ratio,1.36,.95)*np.exp(-np.square((v-.27)/.18))*_ease(v,.04,.2)*oral_side
    bottom=_ease(ratio,.22,.61)*_ease(ratio,1.21,.55)*_ease(depth/width,.76,1.5)
    bottom*=_ease(v,-.42,-.237)*_ease(v,-.065,-.21)*chin_side
    high=_ease(ratio,.78,1.30)*_ease(depth/width,.77,1.22)*_ease(theta,1.4,1.)*arch*upper_side
    if depth_only:
        # 아래턱 전체와 정면 폭을 고정한다. 입선 위에서만 시작해 관자와 귀 앞에서 소멸한다.
        region*=_ease(v,0.,.10)*_ease(v,.92,.59)*_ease(theta,1.14,.866)*_ease(ratio,2.03,1.46)
        if cheek_inner:
            # 입 모양을 붙이기 위한 피부점이 다른 높이의 볼 조정으로 변하지 않게 한다.
            region*=_ease(ratio,cheek_inner,cheek_inner+.26)
        result=np.zeros_like(p)
        result[:,2]=width*region*shell*(inside*(foremost+beside)+high)
        return result
    return width*(region*shell)[:,None]*np.column_stack((
        np.sign(x-center_x)*(side*inside+bottom*.35),np.zeros_like(a),
        inside*(foremost+beside)+bottom+high))


def rim_return(u,rows,*,full,release,center,extra,radius):
    """입 주변 별도 역면의 노출된 윗단만 원래 피부 속으로 되돌릴 거리.

    u는 중앙 0, 양쪽 끝 ±1이다. 세로 행은 아래로 증가한다.
    입술 접근 전에 변위를 완전히 풀어 모프 간 차이를 유지한다.
    """
    u,rows=np.broadcast_arrays(np.asarray(u,dtype=float),np.asarray(rows,dtype=float))
    if (not np.isfinite([full,release,center,extra,radius]).all() or release<=full or
            center<0. or extra<0. or radius<=0. or not np.isfinite(rows).all() or
            not np.isfinite(u).all() or np.any(abs(u)>1.+1.e-7)):
        raise ValueError("입 주변 윤곽 면의 폭과 복귀 구간을 확인하세요.")
    return _ease(rows,release,full)*(center+extra*(1.-np.exp(-np.square(u/radius))))


def _shift(p,cheek,cfg,params):
    axis=np.array([1.,1.,-1.])
    world=p[:,[0,2,1]]*axis*1000.
    delta=relief(world,cheek,cfg,**params)
    return delta[:,[0,2,1]]*[.001,-.001,.001]


def _directions(mesh):
    normals=np.empty((len(mesh.loops),3),np.float32)
    mesh.corner_normals.foreach_get("vector",normals.ravel())
    return normals


def _changed(obj,delta):
    from .ocular_rig import _all,_read,_write
    normals=_directions(obj.data)
    for vertices in _all(obj.data):
        _write(vertices,_read(vertices)+delta)
    obj.data.update()
    obj.data.normals_split_custom_set(normals.tolist())
    obj.data.update()
    obj.update_tag()


def _config(file):
    folder=Path(file).resolve().parent
    cheek=json.loads((folder.parent/"appearance.json").read_text(encoding="utf8"))["cheek"]
    cfg=json.loads((folder/"optics.json").read_text(encoding="utf8"))
    return cheek,cfg


def socket_depth(points,cheek,retreat_mm,fade=(.365,.487)):
    """거울상인 양 안와 아래의 역면에만 쓸 복귀량이다. 입력은 오른쪽·위·앞, mm다."""
    p=np.asarray(points,dtype=float)
    width=cheek["iris_dx_m"]*1000.
    height=(cheek["eye_z_m"]-cheek["mouth_z_m"])*1000.
    offset=cheek.get("mid_x_m",0.)*1000.
    mouth=cheek["mouth_z_m"]*1000.
    if (p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all() or
            not np.isfinite([width,height,mouth,offset,retreat_mm]).all() or
            width<=0 or height<=0 or not 0.<retreat_mm<min(width,height)):
        raise ValueError("안와 아래 윤곽의 기준 좌표와 복귀 깊이를 확인하세요.")
    side=np.abs(p[:,0]-offset)/width
    level=(p[:,1]-mouth)/height
    if (not isinstance(fade,(list,tuple)) or len(fade)!=2 or not .2<=fade[0]<fade[1]<=.65):
        raise ValueError("입술과 눈꺼풀 사이에서 윤곽 복귀의 하한과 상한을 확인하세요.")
    band=_ease(level,*fade)*_ease(level,.87,.65)
    band*=_ease(side,.23,.62)*_ease(side,1.74,1.40)
    band*=_ease(p[:,2]/height,.61,1.03)
    return band*retreat_mm


def settle_socket(ctx,file,retreat_mm,fade=(.365,.487)):
    """안와를 위해 도려낸 역면의 절단선이 표정에서 피부 앞으로 튀어나오는 경우에만 적용한다."""
    from .ocular_rig import _read
    cheek,cfg=_config(file)
    name=cfg["ink"]
    obj=ctx.objects[name]
    if name in ctx.plan["gaze"]["skin"] or not obj.get("외곽선") or obj.get("안와 윤곽 복귀 mm"):
        raise ValueError("잘라낸 안와의 별도 역면에 한 번만 적용하세요.")
    if not np.allclose(np.asarray(obj.matrix_world),np.eye(4),atol=1.e-6):
        raise ValueError("역면과 안와의 원점을 일치시키세요.")
    p=_read(obj.data.vertices).astype(float)
    world=p[:,[0,2,1]]*[1000.,1000.,-1000.]
    back=socket_depth(world,cheek,retreat_mm,fade)
    mask=back>1.e-5
    if not np.any(mask):
        raise ValueError("복귀할 안와의 윤곽이 없습니다.")
    after=world[mask].copy()
    after[:,0]=np.abs(after[:,0])
    after[:,2]-=back[mask]
    center=[cfg["c"][0],cfg["z"],cfg["c"][1]]
    if np.linalg.norm(after-center,axis=1).min()<=cfg["r"]:
        raise ValueError("윤곽 복귀로 가동 안구와 겹칩니다. 깊이를 줄이세요.")
    delta=np.zeros_like(p)
    delta[:,1]=back*.001
    _changed(obj,delta)
    obj["안와 윤곽 복귀 mm"]=float(retreat_mm)
    obj["안와 윤곽 복귀 구간"]=list(fade)


def shape(ctx,file,parameters,marks=()):
    """후보 생성 전에 원래 위상·가중치·표정 차를 유지하며 피부와 동반 부품을 같이 조형한다."""
    from .ocular_rig import _read
    cheek,cfg=_config(file)
    names=[cfg["body"],cfg["ink"],cfg["rim"]+"L",cfg["rim"]+"R",*marks]
    if not parameters or len(set(names))!=len(names) or set(names)-ctx.objects.keys():
        raise ValueError("볼과 함께 조형할 실제 피부·눈매·부속을 확인하세요.")
    if hasattr(ctx,"cheek_setup"):
        raise ValueError("같은 조립체의 볼은 중복 이동할 수 없습니다.")
    basis={}
    for name in names:
        ob=ctx.objects[name]
        if not np.allclose(np.asarray(ob.matrix_world),np.eye(4),atol=1.e-6):
            raise ValueError(name+" 피부와 부속의 미터 원점이 다릅니다.")
        p=_read(ob.data.vertices).astype(float)
        delta=_shift(p,cheek,cfg,parameters)
        if name==cfg["body"] and np.max(np.abs(delta))<.00001:
            raise ValueError("조형 조건에 맞는 볼 피부 정점이 없습니다.")
        _changed(ob,delta)
        basis[name]=(ob,delta)
    ctx.cheek_setup=(cheek,cfg,parameters,basis)


@contextmanager
def preserve(ctx):
    """입술을 원래 단면에서 접합하고, 마감 때 다시 만든 윤곽에 같은 지지량을 전달한다."""
    from .ocular_rig import _all,_read,_write
    cheek,cfg,params,initial=ctx.cheek_setup
    obj,delta=initial[cfg["body"]]
    ids=np.flatnonzero(np.any(delta!=0.,axis=1))
    saved=[]
    for pts in _all(obj.data):
        p=_read(pts)
        start=p[ids].copy()
        p[ids]-=delta[ids]
        saved.append((start,p[ids].copy()))
        _write(pts,p)
    obj.data.update()
    try:
        yield
    finally:
        original=_directions(obj.data)
        for pts,(start,flat) in zip(_all(obj.data),saved,strict=True):
            p=_read(pts)
            p[ids]=start+(p[ids]-flat)
            _write(pts,p)
        obj.data.update()
        obj.data.normals_split_custom_set(original.tolist())
        obj.data.update()
        obj.update_tag()
    for name,(old,_) in initial.items():
        current=ctx.objects[name]
        if current is old:
            continue
        if name==cfg["body"]:
            raise ValueError("볼을 조형한 소체가 교체되었습니다.")
        _changed(current,_shift(_read(current.data.vertices),cheek,cfg,params))


def finish_light(ctx,blend=.35):
    """보정된 방향과 원래 캐릭터의 그림자 방향을 섞는다. 윤곽을 바꾸지 않는다."""
    from .ocular_rig import _read
    if not 0.<=blend<=1.:
        raise ValueError("법선 강도는 0에서 1 사이입니다.")
    cheek,cfg,params,initial=ctx.cheek_setup
    ob,delta=initial[cfg["body"]]
    mesh=ob.data
    p=_read(mesh.vertices).astype(float)-delta
    changed=np.flatnonzero(np.linalg.norm(delta,axis=1)>1.e-7)
    active=p[changed]
    j=np.column_stack([_shift(active+v,cheek,cfg,params)-_shift(active-v,cheek,cfg,params)
                       for v in np.eye(3)*.0001]).reshape(-1,3,3)/.0002
    inverse_t=np.linalg.inv(j+np.eye(3))
    if not np.isfinite(inverse_t).all() or np.any(np.linalg.det(inverse_t)<=0.):
        raise ValueError("하관 조형의 국소 단면이 뒤집힙니다.")
    ids=np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",ids)
    corners=np.empty((len(ids),3),np.float32)
    mesh.corner_normals.foreach_get("vector",corners.ravel())
    lookup=np.full(len(p),-1,dtype=int)
    lookup[changed]=np.arange(len(changed))
    k=lookup[ids]
    selected=k>=0
    n=corners[selected].astype(float)
    target=np.einsum("nij,nj->ni",inverse_t[k[selected]],n)
    # 그림자 방향은 원래 안구와 이어지는 맞춤 방향에 무게를 둔다.
    n+=blend*.24*(target-n)
    corners[selected]=n/np.maximum(1.e-10,np.linalg.norm(n,axis=1,keepdims=True))
    mesh.normals_split_custom_set(corners.tolist())
    mesh.update()
