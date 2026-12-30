"""높은 굽을 벗겨도 정강이가 늘어나지 않도록 발바닥 기준과 발목의 이행부를 맞춘다."""
import numpy as np

from scripts.base import need


PROPERTY = "UnshodPlaneM"


def _ramp(x, start, end):
    t = np.clip((x-start)/(end-start), 0., 1.)
    return t*t*(3.-2.*t)


def transfer(points, weights, labels, interval, share):
    """발에서 같은 쪽 종아리로만 하중을 옮긴다. 발가락과 무릎 위의 분담은 보존한다."""
    a,b,c,d = interval
    need(0 < a < b <= c < d and 0. < share <= 1. and points.shape == (len(weights),3)
         and weights.shape == (len(points),len(labels)) and np.isfinite(points).all()
         and np.isfinite(weights).all() and (weights >= 0.).all(), "발목의 높이와 회전 분담 확인")
    out = weights.copy()
    x,_,z = points.T
    band = _ramp(z,a,b)*_ramp(z,d,c)*share
    for side,sign in (("l",1.),("r",-1.)):
        foot = labels.index("foot_"+side)
        leg = labels.index("calf_"+side)
        moved = weights[:,foot]*band*(sign*x > 0.)
        out[:,leg] += moved
        out[:,foot] -= moved
    need(np.allclose(weights.sum(1),out.sum(1),rtol=0.,atol=1.e-7)
         and (out>=0.).all() and np.all((out>0.).sum(1)<=4), "발목의 하중 합 또는 영향 본 수 확인")
    return out


def reference(ctx, name, floor):
    """본체 원형의 원래 맨발 높이를 쓴다. 검사할 ShoeOff의 결과로 기준면을 정하지 않는다."""
    from .transplant import vertices
    obj = ctx.objects[name]
    keys = obj.data.shape_keys.key_blocks
    home = vertices(keys[0].data)
    points = home.copy()
    for key, value in ctx.plan["form"]["body"]["weights"][name].items():
        need(key != "ShoeOff", "소체 복원과 신발 해제는 별도 상태입니다.")
        points += value*(vertices(keys[key].data)-home)
    h = float(points[:,2].min())
    need(0. < h-floor < ctx.plan["integration"]["footwear"]["transition_m"][0],
         "소체 발바닥과 밑창 높이를 대조하세요.")
    for sign in (1.,-1.):
        need(abs(float(points[points[:,0]*sign>0.,2].min())-h)<.0005,"좌우 맨발의 기준면 불일치")
    return h


def bind(ctx, names, *, interval, share):
    """소체는 선발 전에, 옷은 원래의 관절 분담을 설치한 다음 한 번만 맞춘다."""
    from .flexion import _mesh
    from .garment_binding import set_weights
    rig=ctx.rig
    labels = [b.name for b in rig.data.bones if b.use_deform]
    shoe=ctx.plan["integration"]["footwear"]
    need(set(names)<=set(shoe["affected"]+shoe["hide"]), "높은 굽에 연결할 부품을 확인하세요.")
    for name in names:
        obj=ctx.objects[name]
        need(not obj.get("HeelAdjusted"),"발목의 중복 분담 "+name)
        _,v,w,_ = _mesh(rig,obj,labels)
        revised=transfer(v,w,labels,interval,share)
        if np.any(abs(w-revised)>1.e-7):
            set_weights(obj,labels,w,revised)
        obj["HeelAdjusted"]=True


def align_floor(ctx, names, *, floor=0.):
    """몸을 원래 위치에 두고 신발 해제 때만 상대 높이를 복원한다."""
    from .transplant import vertices
    rig = ctx.rig
    skin = ctx.plan["integration"]["body_skin"]
    spec = ctx.plan["integration"]["footwear"]
    need(skin in spec.get("sole_surfaces",()) and len(names)==len(set(names))
         and set(names)<=set(spec["affected"]+spec["hide"]), "높은 굽의 발바닥 또는 장착 부품 확인")
    if skin in names:
        need(PROPERTY not in rig, "신발 해제 기준을 두 번 정했습니다.")
        rig[PROPERTY]=reference(ctx,skin,floor)
    need(PROPERTY in rig,"피부의 원래 맨발 위치가 없습니다.")
    height = float(rig[PROPERTY])-floor
    lower,upper = spec["transition_m"]
    for name in names:
        obj=ctx.objects[name]
        need(np.allclose(obj.matrix_world,np.eye(4),atol=1.e-6) and not obj.get("HeelOrigin"),
             "공통 좌표의 원래 발목 부품을 한 번만 조정합니다. "+name)
        if name in spec["affected"]:
            mesh=obj.data
            v=vertices(mesh.vertices)
            block=mesh.shape_keys.key_blocks["ShoeOff"]
            shape=vertices(block.data)
            shape[:,2]+=height*_ramp(v[:,2],upper,lower)
            block.data.foreach_set("co",shape.ravel())
            mesh.update()
            obj["HeelOrigin"]=True


def plane(g, plan, original):
    """선택 정보가 없는 기존 인계는 원래 지면을 그대로 쓴다."""
    declared=[n["extras"][PROPERTY] for n in g.nodes if PROPERTY in n.get("extras",{})]
    if not declared:
        return original
    role=plan["integration"]
    skin=role["body_skin"]
    shoe=role["footwear"]
    need(len(declared)==1 and skin in shoe.get("sole_surfaces",()) and
         type(declared[0]) in (float,int) and 0.<declared[0]-original<shoe["transition_m"][0],
         "맨발 높이의 선언과 노출된 발바닥 확인")
    expected=plan["form"]["body"]["weights"][skin]
    need(expected and "ShoeOff" not in expected, "맨발의 독립 기준이 필요합니다.")
    z=min(float(g.sample(item,expected,normals=False)[0][:,1].min()) for item in g.parts[skin])
    need(abs(z-declared[0])<1.e-5,"GLB의 복원 발바닥이 등록한 지면과 다릅니다.")
    return float(declared[0])
