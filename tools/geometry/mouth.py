"""얇은 입 표면의 전면 여유와 다중 모프 깊이 보정. 안쪽으로 들어가는 실제 구강은 대상 밖이다."""
from itertools import product

from scripts.base import need


def levels(roles, values=(0.,1.)):
    """입 역할의 결합 끝과 중간을 만든다. 가동 방향이 없는 키는 넣지 않는다."""
    import math
    need(1 <= len(roles) <= 7 and len(set(roles))==len(roles),"입 역할 목록 오류")
    need(2 <= len(values) <= 3 and values[0]==0 and values[-1]==1
         and all(math.isfinite(v) and 0<=v<=1 for v in values)
         and len(set(values))==len(values),"표본은 0, 선택한 중간값 하나, 1입니다.")
    for amounts in product(values,repeat=len(roles)):
        yield dict(zip(roles,amounts,strict=True))


def clearance(tree, points, origin_depth, length):
    """같은 XY의 피부와 색면 깊이 차. GLB 정면 +Z, 단위는 입력과 같다. 미검출은 NaN이다."""
    import numpy as np

    xyz = np.asarray(points,dtype=float)
    need(xyz.ndim==2 and xyz.shape[1]==3 and len(xyz) and np.isfinite(xyz).all()
         and np.isfinite(origin_depth) and np.isfinite(length) and length>0
         and origin_depth>xyz[:,2].max(), "입 표면의 광선 위치·길이 오류")
    def ray(point):
        hit = tree.ray_cast((point[0],point[1],origin_depth),(0,0,-1),length)[0]
        return float(point[2]-hit[2]) if hit is not None else np.nan
    return np.array([ray(p) for p in xyz.tolist()])


def share_depth(weights, minimum, margin, *, preference=None):
    """여러 키를 더할 때 피부 뒤로 사라지는 표면 부속의 깊이 부족분을 원래 모프에 배분한다.

    weights[자세, 키]는 0~1 가중치다. minimum[자세, 열]은 해당 자세에서 같이 움직여야 하는
    점 묶음의 가장 작은 전면 여유다. 열마다 같은 단위인 목표 여유를 준다. 결과는 [키, 열]이다.
    """
    import numpy as np
    a = np.asarray(weights,dtype=float)
    measured = np.asarray(minimum,dtype=float)
    need(a.ndim==measured.ndim==2 and a.size and measured.size and len(a)==len(measured)
         and np.isfinite(measured).all() and np.all((a>=0)&(a<=1)),"표면 가중치와 깊이 표본 오류")
    goal = np.broadcast_to(np.asarray(margin,float),(measured.shape[1],))
    need(np.all(np.isfinite(goal)&(goal>=0)), "표면 목표 여유는 양수 또는 0입니다.")
    priority = np.ones(a.shape[1]) if preference is None else np.asarray(preference,dtype=float)
    need(priority.shape==(a.shape[1],) and np.all(np.isfinite(priority)&(priority>=0)),
         "보정에 쓸 키별 비율을 확인하세요.")
    # 열별 가장 부족한 표본을 먼저 채운다. 비음수이므로 다른 자세의 여유를 깎지 않는다.
    force = a*priority
    norm2 = np.sum(a*force,axis=1)
    missing = goal-measured
    need(not np.any(missing[norm2==0]>0),"중립 또는 고정한 키에서 이미 파묻힌 표면을 먼저 고치세요.")
    change = np.zeros((a.shape[1],measured.shape[1]))
    columns = np.arange(measured.shape[1])
    for _ in range(len(a)+1):
        gap = missing-np.einsum("ik,kj->ij",a,change)
        ix = np.argmax(gap,axis=0)
        amount = np.maximum(gap[ix,columns],0.)
        if not np.any(amount>1.e-10):
            return change
        change += (force[ix]*np.divide(amount,norm2[ix],out=np.zeros_like(amount),
                                      where=norm2[ix]>0)[:,None]).T
    raise ValueError("깊이 보정이 수렴하지 않았습니다. 가동 범위와 표면을 다시 확인하세요.")
