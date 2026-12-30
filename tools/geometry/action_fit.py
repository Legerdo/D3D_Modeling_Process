"""가동 의상에 필요한 어깨 지지와 직물 여유의 적용 순서를 정한다."""
from contextlib import contextmanager
import json
import numpy as np
from scripts.base import need


@contextmanager
def programs(config):
    """기존 천의 앞뻗기 채널에서도 새 인사와 신전의 실제 제스처를 읽는다.

    작업별 Blender 프로세스에서 계산하는 동안만 사용자 지정 인사 이름을 연결한다.
    일반 걷기 등의 기존 동작 길이표와 원래 함수는 변경하지 않는다.
    """
    from . import strides,dynamic_pose
    key = config["greeting"]
    original = strides.gesture
    def select(name,frame,*args,**kwargs):
        if name==key:
            return dynamic_pose.greeting(frame,config)
        pose=original(name,frame,*args,**kwargs)
        if name=="Yoga" and config.get("motion_style")=="active":
            return dynamic_pose.yoga_body(frame,pose,config)
        return pose
    if not any(config.get(k) for k in ("armhole_parts","coat_room","sash")):
        yield
        return
    need(key not in strides.LENGTHS,"기본 동작과 새 인사 이름이 같습니다.")
    strides.gesture = select
    try:
        yield
    finally:
        strides.gesture = original


def support_mix(ctx, names, gains):
    """고정 자세의 영향은 0으로 두고 인사와 요가의 기존 키에 각각 다른 비율을 준다."""
    import bpy
    for action_name,fraction in gains.items():
        need(0.<fraction<=1.,"팔 지지 분담은 0보다 크고 1 이하여야 합니다.")
        clip=bpy.data.actions[action_name]
        for name in names:
            keys=ctx.objects[name].data.shape_keys
            slot,=[q for q in clip.slots if q.target_id_type=='KEY' and q.name_display==keys.name]
            bag=clip.layers[0].strips[0].channelbag(slot)
            paths={b.path_from_id('value')for b in keys.key_blocks if b.name.startswith('Reach_')}
            changed=set()
            for curve in bag.fcurves:
                if curve.data_path not in paths:
                    continue
                for point in curve.keyframe_points:
                    point.co[1]*=fraction
                curve.update()
                changed.add(curve.data_path)
            need(paths and changed==paths,"팔 지지 키와 시간표가 다릅니다. "+name)


@contextmanager
def remaining(ctx,start,rules):
    """한 번 구운 팔 동작 중 최종 여유분은 표면 회전 계산 뒤에 더한다.

    움직임마다 키나 슬롯을 복제하지 않는다. 기저에서 지지하는 천은 먼저
    놓고 최종 여유량은 잠시 보관한다. 겉면을 두 번 미는 것을 방지한다.
    """
    from .transplant import vertices
    delayed=[]
    try:
        for i,rule in enumerate(rules,start):
            for name in rule['parts']:
                data=ctx.objects[name].data.shape_keys
                for side in ("l","r"):
                    block=data.key_blocks.get(f"LayerFollow_{i}_{side}")
                    if block is not None:
                        delayed.append((block,vertices(block.data)))
                        block.data.foreach_set("co",vertices(data.key_blocks[0].data).ravel())
        yield
    finally:
        for block,points in delayed:
            block.data.foreach_set("co",points.ravel())


def apply(ctx, config, reach_spec, before, after, gains):
    """버클을 먼저 고정한 옷, 기저 피부와 옷 위 장식의 어깨 호를 함께 계산한다."""
    import bpy
    from . import reach,layer_motion
    hello=config['greeting']
    need(set(gains)==set(reach_spec['motions']) and len(set(reach_spec['layers']))==len(reach_spec['layers']),
         "어깨 지지의 클립·원단 등록 오류")
    if before or after:
        layer_motion.bake(ctx,hello,[*before,*after])
    clips=[bpy.data.actions[k] for k in reach_spec["motions"]]
    with remaining(ctx,len(before),after):
        details=reach.bake(ctx,reach_spec,clips)
    support_mix(ctx,reach_spec["layers"],gains)
    ctx.rig['OverheadSupport']=json.dumps(details)
    for name in set(reach_spec["layers"])|{k for q in after for k in q["parts"]}:
        ctx.objects[name].data.update()
