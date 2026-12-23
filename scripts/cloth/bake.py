"""점 캐시를 재생 가능한 모프로 바꾼다. 같은 장면에서만 쓰는 Blender 도구."""
import numpy as np
from scripts.base import need


def compress(delta, tolerance_mm, rank):
    """시간축 기저를 양·음으로 나눠 각 키의 강도를 [0,1]로 제한한다."""
    samples = np.asarray(delta, dtype=np.float64)
    need(samples.ndim == 3 and samples.shape[-1] == 3 and len(samples) >= 2 and np.isfinite(samples).all() and
         tolerance_mm > 0 and 1 <= rank <= 128, "형상 보정 자료 또는 허용 오차 문제")
    values = samples.reshape(len(samples), -1)
    remainder = values.copy()
    def error():
        return float(np.linalg.norm(remainder.reshape(-1, 3), axis=1).max()) * 1000
    if error() <= tolerance_mm:
        return [], error()
    _, basis = np.linalg.eigh(values @ values.T)
    keys = []
    for coeff in basis[:, ::-1].T[:rank]:
        shape = coeff @ values
        for sign in (-1, 1):
            positive = np.maximum(sign * coeff, 0)
            if positive.max() <= 1e-8:
                continue
            weights = positive / positive.max()
            shift = shape * sign * positive.max()
            remainder -= weights[:, None] * shift[None, :]
            keys.append((shift.reshape(-1, 3), weights))
        if error() <= tolerance_mm:
            break
    # 부호별 기저가 실제 자세보다 많을 때는 정확한 형상을 그대로 보관하는 편이 작다.
    used = np.flatnonzero(np.any(values != 0., axis=1))
    if len(used) <= 2 * rank and (len(used) < len(keys) or error() > tolerance_mm):
        return [(samples[i], (np.arange(len(samples)) == i).astype(float)) for i in used], 0.
    need(error() <= tolerance_mm, "모프 개수 한도에서 위치 오차가 큽니다. 구간을 나누거나 rank를 늘리세요.")
    return keys, error()


def insert(obj, delta, start, *, tolerance_mm=.03, rank=32, prefix="Cloth", action=None):
    """변위는 스킨 적용 전 로컬 공간이다. 기존 키를 덮어쓰지 않는다."""
    need(delta.shape[1:] == (len(obj.data.vertices), 3), "모프 대상 정점 수 불일치")
    keys, err = compress(delta, tolerance_mm, rank)
    if not keys:
        return dict(targets=0, residual_mm=err)
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    keyset = obj.data.shape_keys
    need(keyset.use_relative and not any(k.name.startswith(prefix + "_") for k in keyset.key_blocks),
         "상대 키 전용이며 같은 이름의 모프를 덮어쓰지 않습니다.")
    if action is not None:
        ad = keyset.animation_data_create()
        need(not ad.action or ad.action == action, "기존 키 동작이 다릅니다.")
        if not ad.action:
            slot = action.slots.new("KEY", keyset.name)
            ad.action = action
            ad.action_slot = slot
    base = np.empty((len(obj.data.vertices), 3), np.float32)
    keyset.reference_key.data.foreach_get("co", base.ravel())
    for k, (shift, weights) in enumerate(keys):
        block = obj.shape_key_add(name=f"{prefix}_{k+1:03d}", from_mix=False)
        block.data.foreach_set("co", np.ascontiguousarray(base + shift, np.float32).ravel())
        for frame, value in enumerate(weights, start):
            block.value = float(value)
            block.keyframe_insert("value", frame=frame, group=prefix)
        block.value = 0.
    obj.data.update()
    return dict(targets=len(keys), residual_mm=err)
