"""목과 허리, 상완의 실제 상대 회전을 읽어 착장 끝단에 국소 여유를 준다."""
import numpy as np
from scripts.base import need
from . import shoulder_ease as shoulder


def components(r, sign):
    """순서가 고정된 회전에서 앞굽힘, 옆굽힘과 수평 회전을 도 단위로 구한다."""
    need(r.ndim==3 and r.shape[1:]==(3,3) and sign in (1,-1) and np.isfinite(r).all(),
         "부품의 상대 회전이나 좌우 방향이 없습니다.")
    need(np.max(abs(r.transpose(0,2,1)@r-np.eye(3)))<1.e-4 and np.min(np.linalg.det(r))>.9999,
         "부품 기준에 반전 또는 크기 변환이 있습니다.")
    scale=np.hypot(r[:,0,0],r[:,1,0])
    need(scale.min()>.001,"직각으로 꺾인 자세의 축을 확인하세요.")
    return dict(flex=np.degrees(np.arctan2(r[:,2,1],r[:,2,2])),
                bank=sign*np.degrees(np.arctan2(-r[:,2,0],scale)),
                turn=sign*np.degrees(np.arctan2(r[:,1,0],r[:,0,0])))


def signals(rig, mat):
    """같은 동작의 쇄골과 팔, 골반과 두상을 한 번만 읽는다."""
    root,chest,head=mat[:,0],mat[:,1],mat[:,2]
    inv=chest.transpose(0,2,1)
    result={}
    for i,(s,sign) in enumerate((("l",1),("r",-1))):
        info={}
        for zone,m in (("neck",inv@head),("waist",root.transpose(0,2,1)@chest)):
            for key,val in components(m,sign).items():
                info[zone+"_"+key]=val
        bones=rig.data.bones
        axis=np.array(bones["lowerarm_"+s].head_local)-np.array(bones["upperarm_"+s].head_local)
        for driver in ("reach","lift","spread","raise"):
            info[driver]=shoulder.control(inv@mat[:,5+i],inv@mat[:,3+i],axis,sign,driver)
        result[s]=info
    return result


def weight(row,axes):
    """같은 면에 여러 조건이 작용해도 이중 적용하지 않는다."""
    if "triggers" in row:
        need("driver" not in row and "activation" not in row,"여유 제어의 단일·복합 기준 중복")
        controls=row["triggers"]
    else:
        controls={row["driver"]:row["activation"]}
    need(isinstance(controls,dict) and controls and not set(controls)-set(axes),"가동 여유 기준 축을 확인하세요.")
    need(all(shoulder.band(0.,v)==0. for v in controls.values()),"중립에서 움직이는 보정입니다.")
    value=np.maximum.reduce([shoulder.band(axes[k],v)for k,v in controls.items()])
    need(np.isfinite(value).all() and value.min()>=0 and value.max()<=1,"여유 계수가 범위 밖입니다.")
    return value


def sources(rig,act):
    from .garment_binding import arm_transforms
    names=["pelvis","spine_03","head","clavicle_l","clavicle_r","upperarm_l","upperarm_r"]
    return signals(rig,arm_transforms(rig,act,names)[:,:,:3,:3])


def drivers(rig,act,cfg,cache=None):
    fields=sources(rig,act) if cache is None else cache
    return {f"ShoulderEase_{i}_{s}":weight(spec,axes)
            for i,spec in enumerate(cfg["rules"])for s,axes in fields.items()}



def regroup(fields, tables):
    """같은 부품에서 모든 동작 파형이 일치할 때에만 변위장을 합친다."""
    groups={}
    for key,delta in fields.items():
        series=tuple(np.asarray(t[key],dtype="f4").tobytes()for t in tables)
        if series not in groups:
            groups[series]=[key,delta.copy()]
        else:
            groups[series][1]+=delta
    return dict(groups.values())


def bake(ctx,greeting,rules):
    """기존 슬롯을 그대로 쓰고, 한 시점의 골격을 여러 장착물에 공용한다."""
    import bpy
    from .layer_motion import shapes
    from .locomotion import _bag,_channel,_store
    from .strides import LENGTHS
    from .transplant import vertices
    allowed={part["id"] for s in ctx.plan["stages"] if s['id'] in {"hair","clothes"} for part in s["parts"]}
    for row in rules:
        names=row["parts"]
        need(isinstance(names,list) and names and set(names)<=allowed and len(names)==len(set(names)),
             "모발·옷 이외의 부품이나 중복된 부품이 있습니다.")
    clips=[bpy.data.actions[n]for n in [*LENGTHS,greeting]]
    need(rules and ctx.rig.animation_data.action==clips[-1],"자세 여유 또는 활성 인사 확인")
    tables=[drivers(ctx.rig,act,dict(rules=rules))for act in clips]
    anchor=np.array(ctx.rig.data.bones['pelvis'].head_local)
    saved={}
    for name in dict.fromkeys(n for row in rules for n in row['parts']):
        ob=ctx.objects[name]
        need(np.allclose(ob.matrix_world,np.eye(4),atol=1.e-6),"기준 좌표가 다른 부품 "+name)
        if not ob.data.shape_keys:
            ob.shape_key_add(name="Basis",from_mix=False)
        keys=ob.data.shape_keys
        base=vertices(keys.key_blocks[0].data)
        fields=shapes(base,anchor,name,rules)
        packed=regroup(fields,tables)
        saved[name]=dict(before=len(fields),after=len(packed))
        paths={}
        for key,delta in packed.items():
            label=key.replace('ShoulderEase_', 'FitMotion_')
            need(label not in keys.key_blocks and np.isfinite(delta).all(),"중복 또는 비정상 변위 "+name)
            block=ob.shape_key_add(name=label,from_mix=False)
            block.data.foreach_set("co",np.ascontiguousarray(base+delta,"f4").ravel())
            block.value=0.
            paths[key]=block.path_from_id('value')
        for act,table in zip(clips,tables,strict=True):
            frames=np.arange(int(act.frame_range[0]),int(act.frame_range[1])+1)
            slots=[s for s in act.slots if s.target_id_type=='KEY' and s.name_display==keys.name]
            need(len(slots)<=1,"같은 부품의 중복 동작 슬롯 "+name)
            if slots:
                bag=act.layers[0].strips[0].channelbag(slots[0])
            else:
                slot,bag=_bag(act,"KEY",keys.name)
                if act.name==greeting:
                    anim=keys.animation_data_create()
                    anim.action=act
                    anim.action_slot=slot
                else:
                    _store(keys,act,slot)
            for k,path in paths.items():
                need(len(frames)==len(table[k]),"표본 길이 불일치 "+name)
                _channel(bag,path,0,frames,table[k])
        ob.data.update()
    return saved
