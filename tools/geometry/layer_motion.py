"""팔의 몸통 상대 운동으로 안쪽 원단, 겉옷과 모발 자유단에 가동 여유를 준다."""
import numpy as np
from scripts.base import need
from . import shoulder_ease


def check(plan, rules):
    allowed = {q['id'] for st in plan['stages'] if st['id'] in ('hair', 'clothes') for q in st['parts']}
    parts = []
    need(rules, "가동 여유를 줄 원단 설정이 없습니다.")
    for q in rules:
        ids = q['parts']
        need(isinstance(ids, list) and ids and len(ids)==len(set(ids)) and set(ids)<=allowed,
             "가동 여유는 중복 없는 모발과 옷·장식에 한정합니다.")
        need(q['driver'] in {'reach','spread','lift','raise'} and shoulder_ease.band(0.,q['activation'])==0.,
             "중립에서 가동 여유가 적용되거나 지정한 움직임이 없습니다.")
        parts.extend(ids)
    return list(dict.fromkeys(parts))


def shapes(rest, origin, name, rules):
    result = {}
    for j, rule in enumerate(rules):
        if name not in rule['parts']:
            continue
        for side, sign in (('l',1),('r',-1)):
            amount=shoulder_ease.panel(rest-origin,sign,rule)
            if np.max(np.abs(amount))>1.e-8:
                result[f'ShoulderEase_{j}_{side}']=amount
    need(result, name+" 가동 구역에 해당하는 점이 없습니다.")
    return result


def bake(ctx,greeting,rules):
    """선행 접힘·도약의 키를 유지하고, 본의 실제 회전에서 구한 값을 추종한다."""
    import bpy
    from .locomotion import _bag, _channel, _store
    from .strides import LENGTHS
    from .transplant import vertices
    parts=check(ctx.plan,rules)
    clips=[bpy.data.actions[k]for k in [*LENGTHS,greeting]]
    need(ctx.rig.animation_data.action==clips[-1],"활성 인사가 다릅니다.")
    rates=[shoulder_ease.drivers(ctx.rig,clip,dict(rules=rules))for clip in clips]
    anchor=np.array(ctx.rig.data.bones['pelvis'].head_local)
    for name in parts:
        ob=ctx.objects[name]
        need(np.allclose(ob.matrix_world,np.eye(4),atol=1.e-6),"가동 옷의 원점을 확인하세요.")
        if not ob.data.shape_keys:
            ob.shape_key_add(name='Basis',from_mix=False)
        data=ob.data.shape_keys
        rest=vertices(data.key_blocks[0].data)
        values=shapes(rest,anchor,name,rules)
        paths={}
        for key,offset in values.items():
            label=key.replace('ShoulderEase_','LayerFollow_')
            need(label not in data.key_blocks,name+" 원단 여유 키 중복")
            block=ob.shape_key_add(name=label,from_mix=False)
            block.data.foreach_set("co",np.ascontiguousarray(rest+offset,'f4').ravel())
            block.value=0.
            paths[key]=block.path_from_id("value")
        for clip,table in zip(clips,rates,strict=True):
            frames=np.arange(int(clip.frame_range[0]),int(clip.frame_range[1])+1)
            slots=[q for q in clip.slots if q.target_id_type=='KEY' and q.name_display==data.name]
            need(len(slots)<=1,name+" 동일 움직임의 슬롯 중복")
            if slots:
                slot=slots[0]
                bag=clip.layers[0].strips[0].channelbag(slot)
            else:
                slot,bag=_bag(clip,"KEY",data.name)
            for key,data_path in paths.items():
                signal=table[key]
                need(len(signal)==len(frames) and np.isfinite(signal).all(), name+" 가동 키 표본 확인")
                _channel(bag,data_path,0,frames,signal)
            if not slots:
                if clip.name==greeting:
                    ad=data.animation_data_create()
                    ad.action=clip
                    ad.action_slot=slot
                else:
                    _store(data,clip,slot)
        ob.data.update()
