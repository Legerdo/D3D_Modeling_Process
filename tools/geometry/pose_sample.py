"""전신 정지 검수 자세에서 저장 클립과 같은 가동 영역을 활성화한다."""
import numpy as np

from scripts.base import need
from . import pose_drape


def evaluate(objects, signals, layers, rules):
    """한 번에 한 포즈를 계산한다. 없는 쪽의 키나 병합된 키를 새로 추가하지 않는다."""
    values = []
    for prefix, rows in (("LayerFollow",layers),("FitMotion",rules)):
        for number, row in enumerate(rows):
            for side, axes in signals.items():
                curve = pose_drape.weight(row,axes)
                need(curve.shape==(1,), "정지 자세가 여러 시점을 포함합니다.")
                for name in row["parts"]:
                    data = objects[name].data.shape_keys
                    need(data is not None, "가동 영역이 없는 부품 "+name)
                    block = data.key_blocks.get(f"{prefix}_{number}_{side}")
                    if block is not None:
                        values.append((block,float(curve[0])))
    need(values, "등록한 가동 영역과 일치하는 변위 키가 없습니다.")
    for block, value in values:
        block.value = value


def apply(ctx, layers=(), rules=()):
    """동작 재생을 멈춘 검사 장면의 본 행렬에서 한 시점만 읽는다."""
    import bpy
    data = ctx.rig.animation_data
    need(not data or not data.action, "재생 중인 클립에 정지용 보정을 더하지 마세요.")
    bpy.context.view_layer.update()
    bones = ctx.rig.pose.bones
    order = ("pelvis","spine_03","head","clavicle_l","clavicle_r","upperarm_l","upperarm_r")
    rotation = np.array([[(bones[n].matrix @ bones[n].bone.matrix_local.inverted()).to_3x3()
                          for n in order]])
    evaluate(ctx.objects,pose_drape.signals(ctx.rig,rotation),layers,rules)
    bpy.context.view_layer.update()
