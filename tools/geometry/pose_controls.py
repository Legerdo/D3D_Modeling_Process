"""가동 인물 편집을 위한 손목·발목 목표와 동작 보존 내보내기."""
import math

import numpy as np
from scripts.base import need

def controls(ctx, *, hair_prefix='', arm_length=.246):
    import bpy
    from mathutils import Vector
    from scripts.blender.assembly import object_in
    rig=ctx.rig
    rig.hide_set(False)
    sets={key:rig.data.collections.new(key)for key in ['01 · 축','02 · 팔다리','03 · 손가락','04 · 두 눈','05 · 머릿결']}
    for bone in rig.data.bones:
        if bone.name.startswith(('ring_','middle_','pinky_','thumb_','index_')):i=2
        elif bone.name in {q['bone'] for q in ctx.plan['gaze']['eyes'].values()}:i=3
        elif hair_prefix and bone.name.startswith(hair_prefix):i=4
        elif bone.name.endswith(('_l','_r')):i=1
        else:i=0
        list(sets.values())[i].assign(bone)
        bone.color.palette=['THEME04','THEME03','THEME09','THEME01','THEME05'][i]
    def handle(key,center,kind,scale,side):
        item=object_in(key,None,group='Handles • Pose')
        item.parent=rig
        item.location=center;item.empty_display_type=kind;item.empty_display_size=scale
        item.show_in_front=True;item.hide_render=True
        item.color=(.054,.782,.91,1.)if side=='L' else (1.,.375,.22,1.)
        return item
    for k,b in [('L','l'),('R','r')]:
        for label,anchor,hinge,end in [('Wrist','upperarm_','lowerarm_','hand_'),('Ankle','thigh_','calf_','foot_')]:
            a=rig.data.bones[anchor+b].head_local
            b0=rig.data.bones[hinge+b].head_local
            c=rig.data.bones[end+b].head_local
            axis=(c-a).normalized();bend=b0-a-(b0-a).dot(axis)*axis
            arrow=handle('Goal.'+label+'.'+k,c,'CIRCLE'if label=='Wrist'else 'CUBE',.044,k)
            if label=='Wrist':arrow.rotation_euler[0]=math.pi*.5
            pole=handle('Pole.'+label+'.'+k,b0+bend.normalized()*arm_length,'SPHERE',.026,k)
            arrow['IK']=0.
            arrow.id_properties_ui('IK').update(description='0은 FK · 1은 손목 또는 발목 목표',min=0.,max=1.)
            pb=rig.pose.bones[hinge+b]
            ik=pb.constraints.new('IK')
            ik.name='D3D · '+label+' '+k
            ik.target=arrow;ik.pole_target=pole;ik.chain_count=2;ik.use_stretch=False;ik.iterations=64
            # 영점에서 관절이 튀지 않도록 폴 각도를 보정한다.
            ik.influence=1.
            def displacement(angle):
                ik.pole_angle=float(math.atan2(math.sin(angle),math.cos(angle)))
                rig.update_tag();bpy.context.view_layer.update()
                ob=rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
                arm=ob.pose.bones[anchor+b]
                fore=ob.pose.bones[hinge+b]
                return sum(sum((v.matrix.to_3x3().col[i]-v.bone.matrix_local.to_3x3().col[i]).length_squared for i in range(3)) for v in (arm,fore))
            seeds=[0.,math.pi*.5,math.pi,-math.pi*.5]
            a0,a1,a2,a3=[displacement(t) for t in seeds]
            center=math.atan2(a3-a1,a2-a0)
            displacement(center)
            ik.influence=0.
            d=ik.driver_add('influence').driver
            d.type='AVERAGE';link=d.variables.new();link.type='SINGLE_PROP';link.name='weight'
            link.targets[0].id=arrow;link.targets[0].data_path='["IK"]'
            rig.update_tag();bpy.context.view_layer.update()

class glTF2ExportUserExtension:
    """키가 많은 메시의 노드 이름과 동작 이름을 분리한다. 모프 법선은 유지한다."""
    def gather_node_name_hook(self,hook,ob,export_settings):
        if ob is None or ob.type!='MESH':return
        if ob.get('d3d_part')!=ob.name:return
        keys=ob.data.shape_keys
        if keys and keys.animation_data and len(keys.animation_data.nla_tracks)>0:
            hook.name='Affect.'+ob.name
    def post_export_hook(self,export_settings):
        remove_export_names()
def export_names():
    # 별도 공장 초기화 배경 프로세스 안에서만 공식 GLTF 확장 훅을 연결한다.
    # 설정 저장이나 애드온 설치 없이 내보내기 직후 해제한다.
    import bpy
    if not bpy.app.background:return
    if not bpy.app.factory_startup:return
    collection=bpy.context.preferences.addons
    if __name__ not in collection:
        item=collection.new()
        item.module=__name__
def remove_export_names():
    import bpy
    collection=bpy.context.preferences.addons
    if __name__ in collection:collection.remove(collection[__name__])


def stills(ctx):
    """중립 검토용 사본에서만 활성 액션을 같은 슬롯의 비활성 트랙으로 보관한다."""
    ad=ctx.rig.animation_data
    if ad is None or ad.action is None:return
    actions=[ad]+[k.animation_data for ob in ctx.objects.values()
         if (k:=ob.data.shape_keys) and k.animation_data and k.animation_data.action]
    for item in actions:
        action=item.action;slot=item.action_slot
        track=item.nla_tracks.new();track.name=action.name
        track.mute=True
        strip=track.strips.new(action.name,1,action)
        strip.action_slot=slot
        strip.extrapolation='NOTHING'
        item.action=None
    export_names()


def sole_supports(points,transition,strokes,*,up=2):
    """복원선 아래쪽만 움직인다. 발 길이와 발가락 형태, 좌우 간격을 보존한다."""
    lo,hi=transition
    need(0<lo<hi and len(strokes)==2 and 0<max(strokes)<=lo and -lo<=min(strokes)<0,
         "발목의 이행 구간과 양방향 보정 범위를 확인하세요.")
    need(up in (1,2) and points.ndim==2 and points.shape[1]==3 and np.isfinite(points).all(),
         "발 받침은 3차원 좌표가 필요합니다.")
    u=np.clip((hi-points[:,up])/(hi-lo),0.,1.)
    effect=u*u*(3.-2.*u)
    need(np.all(np.abs(points[effect>0,0])>1.e-6),"발의 좌우 경계를 확인하세요.")
    output={}
    for s,side in ((1,'L'),(-1,'R')):
        w=effect*(points[:,0]*s>0.)
        if not w.any():continue
        for sign,extent in zip(('Lower','Raise'),strokes,strict=True):
            delta=np.zeros_like(points)
            delta[:,up]=w*extent
            output['Sole'+sign+'_'+side]=delta
    return output


def install_footwear(ctx,strokes):
    """후보 단계의 키·가중치와 메시 순서를 보존하고 실제 발 받침을 후속 키로 추가한다."""
    from .transplant import vertices
    role=ctx.plan["integration"]["footwear"]
    need(strokes[0]<0<strokes[1],"하강·상승 순서를 확인하세요.")
    for name in role["affected"]:
        ob=ctx.objects[name]
        keys=ob.data.shape_keys
        need(keys and "ShoeOff" in keys.key_blocks and np.allclose(ob.matrix_world,np.eye(4),atol=1.e-6),
             "신발 해제 키와 미터 좌표계가 필요합니다. "+name)
        base=vertices(keys.key_blocks[0].data)
        corrections=sole_supports(base,role['transition_m'],strokes)
        need(corrections,"보정할 발의 영역이 없습니다. "+name)
        for label,delta in corrections.items():
            need(label not in keys.key_blocks,"발 받침 중복 "+label)
            block=ob.shape_key_add(name=label,from_mix=False)
            block.data.foreach_set('co',np.ascontiguousarray(base+delta,dtype='f4').ravel())
            block.value=0.
        ob.data.update()
