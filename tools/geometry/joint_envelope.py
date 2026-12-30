"""상체와 하체의 실제 뼈 길이로 관절 지지 폭을 정한다. 점과 관절은 같은 좌표계다."""
import numpy as np


def _unit(a):
    n=np.linalg.norm(a)
    if n<1.e-8:
        raise ValueError("길이가 없는 관절 구간")
    return a/n


def _profile(t):
    x=np.clip(t,0.,1.)
    return x*(.69+.31*x*(3.-2.*x))


def section(points, upper, hinge, lower, mode, *, width=None, plateau=None, bias=0.):
    """중심에서 위·아래 뼈 방향으로 이어지는 세 본의 혼합과 적용 구간.

    원래 관절의 웨이트는 영점이나 굽힘 중심의 위치가 아니다.
    관절 좌우 뼈 길이와 방향을 사용해 중심과 지지 구간을 구한다.
    """
    if mode not in ("calf","lowerarm"):
        raise ValueError("무릎·팔꿈치 구간만 지원합니다.")
    knee=mode=="calf"
    size=min(np.linalg.norm(hinge-upper),np.linalg.norm(lower-hinge))
    axis=_unit(_unit(hinge-upper)+_unit(lower-hinge))
    if not -.12<=bias<=.12:
        raise ValueError("밀착 의상 지지점 이동이 관절 구간을 벗어납니다.")
    d=(points-hinge)@axis/size+bias
    radius=np.linalg.norm((points-hinge)/size-(d-bias)[:,None]*axis,axis=1)
    reach=width if width is not None else (.156 if knee else .213)
    inner=plateau if plateau is not None else (.012 if knee else .054)
    if not 0<=inner<reach<.45:
        raise ValueError("지지 구간 설정 오류")
    u=_profile((-d-inner)/(reach-inner))
    v=_profile((d-inner)/(reach-inner))
    span=np.stack((u,1.-u-v,v),axis=1)
    # 인접 뼈 밖에서는 원래 등록한 손목과 발목, 종아리의 가중치로 돌아온다.
    influence=1.-_profile((abs(d)-.43)/.16)
    local=1.-_profile((radius-.37)/.14)
    return span,influence*local


def ankle(points,weights,knee,foot,*,share,center,width,slope=0.):
    """두 관절의 원래 몫을 보존하며 발목에서 발과 정강이의 회전을 나눈다."""
    size=np.linalg.norm(knee-foot)
    if not (size>1.e-6 and np.isfinite([size,share,center,width,slope]).all()
            and 0.<=share<=1. and -.3<=center<=.3 and .06<=width<=.65 and abs(slope)<=1.):
        raise ValueError("발목 가중치의 길이, 전환 중심·폭, 기울기와 분담률을 확인하세요.")
    if weights.shape!=(len(points),2) or not np.isfinite(weights).all() or (weights<0.).any():
        raise ValueError("정강이와 발의 원래 가중치가 필요합니다.")
    q=(np.asarray(points)-foot)/size
    h=q[:,2]+slope*q[:,1]
    def ease(t):
        t=np.clip(t,0.,1.)
        return t*t*(3.-2.*t)
    edge=ease((.48-np.linalg.norm(q,axis=1))/.19)
    target=ease((center-h)/width+.5)
    # 발가락 등 다른 본의 몫과 발목을 벗어난 점은 건드리지 않는다.
    amount=(weights.sum(axis=1)*target-weights[:,1])*share*edge
    return weights+np.column_stack((-amount,amount))


def assign(w,names,points,origin,options=None):
    for s in ("l","r"):
        for a,b,c in (("thigh","calf","foot"),("upperarm","lowerarm","hand")):
            k=b+"_"+s
            near=a+"_"+s
            indices=[names.index(x)for x in (near,"Support_"+k,k)]
            old=w[:,indices]
            total=old.sum(1)
            active=total>1.e-7
            if not np.any(active):
                continue
            params=(options or {}).get(b,{})
            mix,amount=section(points[active],origin[near],origin[k],origin[c+"_"+s],b,**params)
            blend=amount[:,None]
            new=old[active]+blend*(mix*total[active,None]-old[active])
            old[active]=new
            w[:,indices]=old
        if options and "foot" in options:
            src,dst="calf_"+s,"foot_"+s
            ids=[names.index(src),names.index(dst)]
            w[:,ids]=ankle(points,w[:,ids],origin[src],origin[dst],**options["foot"])
    return w

def underarm(points,shoulder,elbow,upper_weight,amount=.052,outward=.33):
    """중립에서 지나치게 가까운 위팔 안쪽과 몸통의 간격을 본 길이에 맞춰 연다.

    리그의 +Z가 위, 왼팔이 +X인 정면을 쓴다. 위팔과 등판이 한 장으로
    이어진 표면만 대상으로 하고, 반환한 변위를 같은 몸의 윤곽에도 적용한다.
    """
    size=np.linalg.norm(elbow-shoulder)
    if (not 0.<=amount<=.1 or not 0.<=outward<=1. or not np.isfinite(size)
            or size<1.e-7 or abs(shoulder[0])<1.e-6
            or upper_weight.shape!=(len(points),) or not np.isfinite(upper_weight).all()
            or np.any(upper_weight<0.) or np.any(upper_weight>1.0001)):
        raise ValueError("겨드랑이 기준점과 위팔 가중치를 확인하세요.")
    def ease(x):
        v=np.clip(x,0.,1.)
        return v*v*(3.-2.*v)
    sign=np.sign(shoulder[0])
    x,y,z=((points-shoulder)/size).T
    x=x*sign
    area=ease((x+.34)/.215)*ease((.146-x)/.121)
    area*=ease((.04-z)/.21)*ease((z+.702)/.282)
    area*=np.exp(-np.square((y+.042)/.233)**2)
    share=ease((upper_weight-.13)/.86)
    delta=np.zeros_like(points,dtype=float)
    delta[:,0]=sign*size*amount*area*(share-(1.-outward))
    return delta


def sleeve_clearance(points,center,reach,amount):
    """뒤쪽이 +Y인 제작 좌표에서 양쪽 진동과 소매가 공유하는 후면 여유분을 구한다."""
    p=np.asarray(points,dtype=float)
    c=np.asarray(center,dtype=float)
    r=np.asarray(reach,dtype=float)
    if (p.shape[-1:]!=(3,) or c.shape!=(3,) or r.shape!=(3,) or
            not all(np.isfinite(z).all()for z in (p,c,r)) or not (r>0.).all() or
            c[0]<=0. or not np.isfinite(amount) or not 0.<=amount<=r[1]*.5):
        raise ValueError("소매 뒤 기준점과 반경, 외곽 이동을 확인하세요.")
    delta=p-c
    delta[...,0]=np.abs(p[...,0])-c[0]
    return amount*np.exp(-np.square(delta/r).sum(axis=-1))


def inner_sleeve(points,weights,names,origin,side,share):
    """몸통과 겨드랑이에 닿는 안쪽 가장자리에서만 위팔의 몫을 일부 되돌린다."""
    upper=0.
    if isinstance(share,dict):
        if set(share)!={"inner","upper"}:
            raise ValueError("소매 윗단과 안쪽의 분담을 함께 지정하세요.")
        share,upper=share["inner"],share["upper"]
    if side not in ("l","r") or not (0.<=share<=.5 and 0.<=upper<=.35):
        raise ValueError("소매 안쪽의 좌우와 몸통 추종량을 확인하세요.")
    start=origin["upperarm_"+side]
    span=np.linalg.norm(origin["lowerarm_"+side]-start)
    if span<1.e-6:
        raise ValueError("소매를 대조할 위팔 길이가 없습니다.")
    sign=1 if side=="l" else -1
    x,_,z=((points-start)/span).T
    def smooth(t):
        u=np.clip(t,0.,1.)
        return u*u*(3.-2.*u)
    rate=smooth((.15-sign*x)/.197)*smooth((.508+z)/.179)*share
    arm=names.index("upperarm_"+side)
    result=weights.copy()
    if upper:
        axis=origin["lowerarm_"+side]-start
        height=(points-start)@axis/(axis@axis)
        cap=upper*smooth((.72-height)/.298)*result[:,arm]
        result[:,arm]-=cap
        result[:,names.index("spine_03")]+=.84*cap
        result[:,names.index("clavicle_"+side)]+=.16*cap
    change=rate*result[:,arm]
    result[:,arm]-=change
    result[:,names.index("spine_03")]+=.807*change
    result[:,names.index("clavicle_"+side)]+=.193*change
    return result


def finger_scale(profile):
    """리그가 다른 손에서 엄지부터 새끼손가락까지 굽힘 분담을 별도로 맞춘다."""
    names=("thumb","index","middle","ring","pinky")
    if not isinstance(profile,dict) or set(profile)-set(names):
        raise ValueError("손가락별 굽힘 설정의 이름 오류")
    values={name:profile.get(name,1.) for name in names}
    if not all(type(v)in (int,float) and .25<=v<=1.2 for v in values.values()):
        raise ValueError("손가락의 굽힘 비율은 0.25~1.2입니다.")
    return values
