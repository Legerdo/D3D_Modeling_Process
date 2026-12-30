"""목표 변형의 잔차에 맞춰 필요한 대칭 의상 묶음만 높은 정밀도로 굽는다."""
import json
import math
from scripts.base import need


def split(support, parts, precision_mm):
    """기존 예산을 완화하지 않는다. 같은 표면이 두 번 구워지지 않게 전달할 부품을 분리한다."""
    regular=support["layers"]
    need(len(parts)==len(set(parts))>0 and len(regular)==len(set(regular)) and set(parts)<set(regular),
         "원래 선언한 어깨 지지 부위 중 일부만 별도로 지정하세요.")
    need(math.isfinite(precision_mm) and 0.<precision_mm<support["tolerance_mm"]<=.25,
         "원래 허용량보다 더 작은 양의 오차 한도가 필요합니다.")
    support["layers"]=[p for p in regular if p not in parts]
    return dict(support,layers=list(parts),tolerance_mm=precision_mm)


def finish(ctx,selection,*,gains=None,start=0,after=()):
    """기존 프레임과 의상 가동 순서를 보존한다. 빈 채널이나 채우기용 키를 추가하지 않는다."""
    import bpy
    from . import action_fit,reach
    details=json.loads(ctx.rig["OverheadSupport"])
    names=selection["layers"]
    need(names and not set(details).intersection(names),"팔 올림 중복 계산")
    clips=[bpy.data.actions[n] for n in selection['motions']]
    if gains is not None:
        need(set(gains)==set(selection["motions"]),"기존의 어깨 가동량 지정이 필요합니다.")
    with action_fit.remaining(ctx,start,after):
        batch=reach.bake(ctx,selection,clips)
    need(set(batch)==set(names),"어깨 지지 누락")
    if gains is not None:
        action_fit.support_mix(ctx,names,gains)
    for label in names:
        ob=ctx.objects[label]
        need(batch[label]["max_mm"]<=selection["tolerance_mm"]+.002,
             "가동 어깨의 목표면과 편차 초과 "+label)
        ob.data.update()
    details.update(batch)
    ctx.rig["OverheadSupport"]=json.dumps(details)
    return batch
