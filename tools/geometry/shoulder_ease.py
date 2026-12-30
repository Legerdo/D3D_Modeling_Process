"""팔을 앞으로 들거나 쇄골이 올라갈 때 등판과 목둘레에 필요한 여유를 같이 준다."""
import numpy as np
from .posture_cloth import _smooth, clearance_parts


def prepare(spec):
    """몸판·소매와 소체 전체의 교차를 두 형식 모두에서 확인한다."""
    cfg = spec["shoulder_fit"]
    layers = cfg["layers"]
    if not isinstance(layers, list) or not layers or len(set(layers)) != len(layers):
        raise ValueError("어깨에서 함께 움직일 원단 부품을 확인하세요.")
    if spec["skin"] in layers or spec["skin"] not in cfg["clear"]:
        raise ValueError("어깨 여유는 소체를 고정하고 원단만 변경합니다.")
    if any(not set(rule.get("parts", layers)) <= set(layers) for rule in cfg["rules"]):
        raise ValueError("이동할 조각을 어깨 원단에 먼저 등록하세요.")
    if not cfg["rules"] or any(band(0., rule["activation"]) != 0. for rule in cfg["rules"]):
        raise ValueError("중립 자세에서 어깨 여유는 0이어야 합니다.")
    watch = cfg.get("also_check", [])
    if not isinstance(watch, list) or len(set(layers + watch)) != len(layers) + len(watch):
        raise ValueError("원래 움직임을 유지할 추가 검사 부품은 보정할 원단과 구분하세요.")
    extra = dict(equipment=dict.fromkeys(layers + watch, 0), clear=cfg["clear"], native=True)
    groups = [*spec.get("clearance_pairs", []), extra]
    for pair in cfg.get("underlayers", []):
        inside, outer = pair["inside"], pair["outside"]
        if (not isinstance(outer, list) or not outer or not set(outer) <= set(layers + watch)
                or inside not in layers + watch or set(pair) - {"inside", "outside", "front"}):
            raise ValueError("안단과 겉옷은 소체와 함께 검사하는 원단에서 선택하세요.")
        group = dict(equipment={inside: 0}, clear=outer, native=True)
        if "front" in pair:
            group["outer"] = {inside: pair["front"]}
        groups.append(group)
    clearance_parts(groups)
    return dict(spec, clearance_pairs=groups)


def collar_weights(weights, index, width, rows, starts):
    """목 시보리와 맞닿는 첫 줄은 같은 본을 따르고 아래에서 기존 원단 하중으로 돌아온다."""
    if (type(width) is not int or width < 2 or type(rows) is not int or rows < 2
            or not starts or not 0 <= index < weights.shape[1]):
        raise ValueError("목둘레의 단면과 연결 행 수를 확인하세요.")
    used = np.zeros(len(weights), bool)
    result = weights.copy()
    for offset in starts:
        n = width * (rows + 1)
        if type(offset) is not int or not 0 <= offset <= len(weights) - n or used[offset:offset+n].any():
            raise ValueError("목둘레의 정점 열이 겹치거나 메시를 벗어났습니다.")
        used[offset:offset+n] = True
        t = _smooth(np.arange(n) // width, 0., rows)
        area = result[offset:offset+n]
        area *= t[:, None]
        area[:, index] += 1. - t
    if (not np.isfinite(result).all() or np.min(result) < 0. or
            np.max(np.count_nonzero(result > 0., axis=1)) > 4 or
            not np.allclose(result.sum(axis=1), 1., atol=2.e-6, rtol=1.e-6)):
        raise ValueError("목둘레의 하중이 정규화되지 않았거나 네 본을 초과합니다.")
    return result


def band(values, knots):
    """단방향 전이 두 점 또는 오르내리는 네 점. 좌표는 골반 기준 mm다."""
    if (len(knots) not in (2, 4) or not np.isfinite(knots).all() or knots[0] == knots[1]
            or len(knots) == 4 and not knots[0] < knots[1] <= knots[2] < knots[3]):
        raise ValueError("이행 범위에는 겹치지 않는 높이·너비·깊이 좌표가 필요합니다.")
    w = _smooth(values, knots[0], knots[1])
    if len(knots) == 4:
        w *= _smooth(values, knots[3], knots[2])
    return w


def panel(points, sign, rule):
    """옆선과 소매를 나눠 구워도 공유점에는 같은 이동량을 적용한다."""
    x, y, z = (points * [sign, 1., 1.] * 1000.).T
    w = band(x, rule["x_mm"]) * band(y, rule["y_mm"]) * band(z, rule["z_mm"])
    if sign not in (-1, 1) or np.any(w[x <= 0.] != 0.):
        raise ValueError("반대쪽이나 중심선까지 원단을 밀지 마세요.")
    move = np.asarray(rule["offset_mm"], float)
    if move.shape != (3,) or not np.isfinite(move).all():
        raise ValueError("어깨 이동량은 미터법 세 축으로 지정하세요.")
    delta = w[:, None] * move * [sign, 1., 1.]
    if "ramp_z_mm" in rule:
        delta[:, 2] *= band(z, rule["ramp_z_mm"])
    return delta * .001


def control(arm, clavicle, direction, sign, driver):
    """가슴 좌표에서 앞쪽 팔꿈치와 쇄골 기울기를 읽는다. 전체 기울기·회전과 분리한다."""
    length = np.linalg.norm(direction)
    if length < 1.e-6 or not np.isfinite(length):
        raise ValueError("위팔의 기준 축이 없습니다.")
    u = np.asarray(direction) / length
    path = arm @ u
    if driver == "reach":
        return u[1] - path[:, 1]
    if driver == "lift":
        return sign * clavicle[:, 2, 0]
    if driver == "spread":
        return sign * (path[:, 0] - u[0])
    if driver == "raise":
        return path[:, 2] - u[2]
    raise ValueError("앞뻗기·쇄골 기울기·벌림·팔 높이 중 해당 기준을 정하세요.")


def drivers(rig, clip, cfg):
    from .garment_binding import arm_transforms
    names = ["spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r"]
    matrices = arm_transforms(rig, clip, names)[:, :, :, :3]
    relative = np.linalg.inv(matrices[:, :1]) @ matrices
    bones = rig.data.bones
    values = {}
    for i, (side, sign) in enumerate((("l", 1), ("r", -1)), 1):
        axis = np.array(bones["lowerarm_"+side].head_local) - np.array(bones["upperarm_"+side].head_local)
        for j, rule in enumerate(cfg["rules"]):
            t = control(relative[:, i+2], relative[:, i], axis, sign, rule["driver"])
            values[f"ShoulderEase_{j}_{side}"] = band(t, rule["activation"])
    return values


def mount(ctx, solver, cfg):
    from .flexion import _mesh
    from .garment_binding import set_weights
    rig = ctx.rig
    labels = [b.name for b in rig.data.bones if b.use_deform]
    binding = cfg.get("collar")
    if binding and binding["layer"] not in cfg["layers"]:
        raise ValueError("목둘레를 등록한 원단에서 찾지 못했습니다.")
    out = {}
    for name in cfg["layers"]:
        obj = ctx.objects[name]
        _, points, old, _ = _mesh(rig, obj, labels)
        if binding and name == binding["layer"]:
            new = collar_weights(old, labels.index(binding["bone"]), binding["width"],
                                 binding["rows"], binding["starts"])
            set_weights(obj, labels, old, new)
        data = {}
        for j, rule in enumerate(cfg["rules"]):
            if name not in rule.get("parts", cfg["layers"]):
                continue
            for side, sign in (("l", 1), ("r", -1)):
                delta = panel(points - np.asarray(solver.home), sign, rule)
                if np.max(np.linalg.norm(delta, axis=1)) > .0001:
                    data[f"ShoulderEase_{j}_{side}"] = delta
        if not data:
            raise ValueError("지정한 어깨 범위와 원단 정점이 겹치지 않습니다. " + name)
        out[name] = data
    return out


def greet(ctx, active, cfg):
    """인사와 시험 액션에서 각각 실제로 저장한 회전을 사용한다."""
    from .locomotion import _bag, _channel
    if not active:
        raise ValueError("어깨를 확인할 인사 클립이 없습니다.")
    values = drivers(ctx.rig, active, cfg)
    start, end = map(int, active.frame_range)
    frames = np.arange(start, end+1)
    for name in cfg["layers"]:
        keys = ctx.objects[name].data.shape_keys
        channels = [k for k in keys.key_blocks if k.name in values]
        ad = keys.animation_data
        if not channels or not ad or ad.action and ad.action != active:
            raise ValueError("어깨 보정의 원단 키 또는 인사 연결이 잘못되었습니다. " + name)
        if ad.action:
            slot = ad.action_slot
            bag = active.layers[0].strips[0].channelbag(slot)
        else:
            slot, bag = _bag(active, "KEY", keys.name)
        for block in channels:
            _channel(bag, block.path_from_id("value"), 0, frames, values[block.name])
        ad.action = active
        ad.action_slot = slot
