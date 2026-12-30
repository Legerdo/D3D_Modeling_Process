"""양쪽 옆구리 신전에서 디딤 다리와 펴는 무릎부터 빠르게 확인한다."""
import math

from scripts.base import need


def choose(sample, initial, limits, *, increment=.005, attempts=10):
    """가까운 간격을 먼저 찾고 여유가 남는 설정을 선호한다."""
    need(0.<initial<.5 and 0.<increment<.05 and 1<=attempts<=40,"보폭 예측 범위를 확인하세요.")
    history=[]
    def enough(test, slack=0.):
        return all(q[0]>=limits["knee_deg"]+slack and q[1]<=limits["extended_deg"]-slack for q in test)
    for i in range(attempts+1):
        # 펴는 쪽이 많이 굽은 경우부터 바깥으로 조금씩 벌린다.
        for offset in ((0,) if i==0 else (i,-i)):
            width=round(initial+offset*increment,7)
            if not .15<=width<=.36:
                continue
            pair=sample(width)
            need(len(pair)==2 and all(len(q)==2 for q in pair)
                 and all(math.isfinite(v) and 0.<=v<=180. for q in pair for v in q),
                 "좌우 지지와 신전 각도 모두 필요합니다.")
            history.append(dict(width=width,left=pair[0],right=pair[1]))
            if enough(pair, .5):
                return dict(width=width,samples=history)
    for row in history:
        if enough((row["left"],row["right"])):
            return dict(width=row["width"],samples=history)
    raise ValueError("양쪽 무릎 조건을 만족하는 보폭이 없습니다. 지지 높이와 골반 이동도 확인하세요.")


def predict(ctx, settings, grounding, activity):
    """옷을 입힌 리그와 밑창으로 두 구도만 푼다. 결과는 GLB 실측에서 확인한다."""
    from . import dynamic_pose,locomotion,strides,yoga
    solver=locomotion.Stride(ctx,settings,grounding)
    marks={q['id']:q['frame']-1 for q in yoga.marks()}
    def sample(width):
        angles=[]
        for left in (True,False):
            idx=marks["side_l" if left else "side_r"]
            pose=dynamic_pose.yoga_body(idx,strides.gesture("Yoga",idx),dict(settings, side_width=width))
            solver.lower(pose)
            row=[]
            for side in (("l","r") if left else ("r","l")):
                top,knee,ankle=[solver.head(b+"_"+side)for b in ("thigh","calf","foot")]
                hi=solver.delta["thigh_"+side]@(knee-top)
                lo=solver.delta["calf_"+side]@(ankle-knee)
                row.append(math.degrees(hi.angle(lo)))
            angles.append(row)
        return angles
    return choose(sample, settings.get("side_width",.255),activity)
