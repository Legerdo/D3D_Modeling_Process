"""부품의 같은 물질 고리를 따라간다. 길이 단위는 m, 각은 °, 비교량은 무차원."""
import numpy as np
import math


def require(flag,message):
    if not flag:
        raise ValueError(message)


def unit(p):
    v=np.asarray(p,dtype=float)
    n=np.linalg.norm(v)
    require(n>1e-10 and np.isfinite(n),"영벡터 또는 유효하지 않은 축")
    return v/n


def angle(a,b):
    u,v=unit(a),unit(b)
    return math.degrees(math.atan2(float(np.linalg.norm(np.cross(u,v))),float(u@v)))


def direction_angle(direction,axis):
    return math.degrees(math.asin(float(np.clip(unit(direction)@unit(axis),-1.,1.))))


def band_stats(rows):
    """닫힌 고리를 최적 평면에 투영하고 연속 두 고리를 삼각형으로 이어 양끝을 막은 부피를 잰다."""
    p=np.asarray(rows,dtype=np.float64)
    require(p.ndim==3 and p.shape[-1]==3 and p.shape[1]>=4 and p.shape[0]>=2 and np.isfinite(p).all(),
            "둘레 정점이 네 개 이상인 연속된 두 단면이 필요합니다.")
    means=p.mean(axis=1,keepdims=True)
    local=p-means
    # 평면의 법선을 따른 점 위치가 아니라, 회전과 평행이동에 불변인 같은 표면의 중심 단면을 사용한다.
    axes=np.linalg.svd(local,full_matrices=False)[2][:,:2,:]
    q=local@axes.transpose(0,2,1)
    e=np.roll(q,-1,axis=1)
    area=.5*np.abs((q[:,:,0]*e[:,:,1]-q[:,:,1]*e[:,:,0]).sum(axis=1))
    # 각 변에 수직으로 잰 평행 지지선의 폭 중 최솟값. 좌우 또는 세로 중 작은 값으로 대체하지 않는다.
    normal=(e-q)[:,:,[1,0]]*np.array([-1.,1.])
    norm=np.linalg.norm(normal,axis=2,keepdims=True)
    sy=q@(normal/np.maximum(norm,1.e-15)).transpose(0,2,1)
    distance=np.ptp(sy,axis=1)
    distance[norm[:,:,0]<1.e-12]=np.inf
    thin=distance.min(axis=1)
    thin[~np.isfinite(thin)]=0.
    v=p-p.mean(axis=(0,1))
    w=np.roll(v,-1,axis=1)
    def tetra(a,b,c):
        return float(np.sum(a*np.cross(b,c)))/6.
    # (i,j)→(i+1,j)→(i+1,j+1)와 나머지 삼각형, 양 뚜껑은 반대 방향.
    volume=tetra(v[:-1],w[:-1],w[1:])+tetra(v[:-1],w[1:],v[1:])
    volume+=tetra(v[-1].mean(axis=0),v[-1],w[-1])+tetra(v[0].mean(axis=0),w[0],v[0])
    return area,thin,volume


def compare_band(neutral,pose,limits):
    ar,th,vol=neutral
    require(ar.min()>1e-12 and th.min()>1.e-8 and abs(vol)>1.e-14,"기준 단면이 퇴화했거나 고리 순서 오류")
    a,t,v=pose
    area=a/ar
    width=t/th
    ratio=v/vol
    stats={"area_min":float(area.min()),"area_avg":float(np.mean(area)),
           "area_worst_row":int(area.argmin()),"width_min":float(width.min()),
           "width_worst_row":int(width.argmin()),"volume_ratio":float(ratio),
           "base_volume_ml":float(abs(vol)*1.e6),"base_width_mm":float(th[width.argmin()]*1000)}
    require(all(math.isfinite(x) for x in stats.values()),"비정상 단면 계측값")
    flags=[]
    if stats["area_min"]<limits["area_min"]:flags.append("area")
    if stats["width_min"]<limits["width_min"]:flags.append("width")
    if ratio<limits["volume_min"]:flags.append("loss")
    if ratio>limits["volume_max"]:flags.append("gain")
    if ratio<=0:flags.append("inversion")
    stats["flags"]=flags
    return stats


def signed_twist(quat,axis):
    """회전 쿼터니언의 지정 휴식축에 대한 부호 있는 비틀림 성분. 혼합 회전은 해부학적 각과 구분한다."""
    q=np.asarray(quat,float)
    p=float(q[1:]@unit(axis))
    if math.hypot(p,q[0])<1.e-8:
        return None
    return (2*math.degrees(math.atan2(p,float(q[0])))+180)%360-180


def limits_for(profile,band):
    limits={"area_min":.8,"width_min":.8,"volume_min":.85,"volume_max":1.2}
    limits.update(profile.get("limits",{}))
    limits.update(band.get("limits",{}))
    for name in ("area_min","width_min","volume_min"):
        require(0<limits[name]<=1,"부피·면적·폭 하한 오류 "+name)
    require(math.isfinite(limits["volume_max"]) and limits["volume_max"]>=1,"부피 상한 오류")
    return limits
