"""선발 전 어깨와 앞판의 분담을 결정한다. 모프와 가동 채널은 조립 단계가 담당한다."""
import numpy as np


def _ease(t):
    u=np.clip(t,0.,1.)
    return u*u*(3.-2.*u)


def refine(points,weights,labels,anchors,amount):
    """어깨 아래에서는 상완이 움직이는 단면의 서로 다른 고리를 같은 비율로 보호한다."""
    if not 0.<=amount<=1. or not np.isfinite(weights).all() or (weights<0.).any():
        raise ValueError("위팔의 추종량·본 분담을 확인하세요.")
    w=weights.copy()
    spine=labels.index("spine_03")
    for side in ("l","r"):
        key="upperarm_"+side
        length=np.linalg.norm(anchors["lowerarm_"+side]-anchors[key])
        if length<1.e-5:raise ValueError("위팔 길이를 확인하세요.")
        z=(points[:,2]-anchors[key][2])/length
        cap=labels.index("clavicle_"+side)
        arm=labels.index(key)
        u=amount*_ease((-z-.078)/.185)*_ease((.605+z)/.225)*_ease((w[:,arm]-.44)/.35)
        w[:,arm]+=u*(w[:,spine]+w[:,cap])
        w[:,spine]*=1.-u
        w[:,cap]*=1.-u
    if not np.allclose(weights.sum(1),w.sum(1),atol=1.e-7):
        raise ValueError("위팔 가중치 합이 바뀌었습니다.")
    return w


def prepare(rig,ob,spec):
    """조형 후보가 등록되기 전에만 호출한다. 몸과 윤곽은 같은 설정을 쓴다."""
    from .flexion import _mesh
    from .garment_binding import set_weights
    labels=[b.name for b in rig.data.bones if b.use_deform]
    anchors={b.name:np.array(b.head_local) for b in rig.data.bones}
    _,p,w,_=_mesh(rig,ob,labels)
    updated=w
    if ob.name in spec["upper"]:
        updated=refine(p,w,labels,anchors,spec['share'])
        if np.max(abs(updated-w))<1.e-5:raise ValueError("위팔 가동 구역 누락 "+ob.name)
    if ob.name in spec["front"]:
        updated=front_panel(p,updated,labels,spec)
    set_weights(ob,labels,w,updated)


def front_panel(points,weights,labels,spec):
    """가슴 앞 중간은 팔의 벌림을 따라가지 않게 하고 세 개의 척추 본으로 완만하게 연결한다."""
    x,y,z=points.T
    a,b=spec['width_m']
    c,d=spec['depth_m']
    bottom,low,high,top=spec['height_m']
    base,peak=spec['spine_m']
    if not (0<a<b and 0<=c<d and bottom<low<=high<top and base<peak):
        raise ValueError("앞판의 폭·깊이·높이·척추 이행부를 확인하세요.")
    w=_ease((b-abs(x))/(b-a))*_ease((-y-c)/(d-c))*_ease((z-bottom)/(low-bottom))*_ease((top-z)/(top-high))
    out=weights.copy()
    arms=[labels.index(n+'_'+s) for n in ('clavicle','upperarm')for s in 'lr']
    spine=[labels.index('spine_0'+str(i)) for i in (1,2,3)]
    out[:,spine[-1]]+=w*weights[:,arms].sum(1)
    out[:,arms]*=(1.-w)[:,None]
    t=_ease((z-base)/(peak-base))
    arc=np.column_stack(((1.-t)**2,2*t*(1.-t),t*t))
    chest=out[:,spine].sum(1)
    out[:,spine]+=w[:,None]*(arc*chest[:,None]-out[:,spine])
    active=w>0
    if not np.any(active):return weights.copy()
    use=out[active]
    ids=np.argsort(use,axis=1)[:,:-4]
    np.put_along_axis(use,ids,0.,axis=1)
    if not np.isfinite(use).all() or (use.sum(1)<.82).any():
        raise ValueError("앞판의 본 분담을 네 개로 줄이면 주요 지지점이 사라집니다.")
    out[active]=use/use.sum(1,keepdims=True)
    return out
