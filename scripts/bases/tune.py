"""공개 소체의 휴식 자세·안쪽 접힘을 정리한다. 납품 작업에는 이 보정값을 적용하지 않는다."""
import numpy as np
from mathutils.bvhtree import BVHTree

from scripts.base import ROOT, need, read
from scripts.bases.sections import section, shape, unit


def contacts(points, faces):
    tree = BVHTree.FromPolygons(points, faces)
    pairs = np.asarray(tree.overlap(tree), dtype=np.int32).reshape(-1, 2)
    pairs = pairs[pairs[:, 0] < pairs[:, 1]]
    a, b = faces[pairs[:, 0]], faces[pairs[:, 1]]
    separated = ~np.any(a[:, :, None] == b[:, None, :], axis=(1, 2))
    return pairs[separated].tolist()


def hinge(data, name, inside, settings):
    """기준 단면의 반지름 단위로 안팎의 하중 분포를 조절한다. 이웃 관절의 가중치는 남긴다."""
    bias, slope, spread, extra, shift, strength = settings
    parent, center, end, roll = data.bones[name]
    grand, start, _, angle = data.bones[parent]
    axis = unit(unit(center - start) + unit(end - center))
    ring = section(data.xyz, data.faces, center, axis)
    radius = np.sqrt(shape(data.xyz, ring)[0] / np.pi)
    offset = (data.xyz - center) / radius
    x, y = offset @ axis, offset @ inside
    ramp = (x - bias - slope * y) / (spread + extra * np.maximum(y, 0))
    weights = .5 + .5 * np.tanh(ramp)
    for i in np.flatnonzero(np.abs(x) < 3):
        row = dict(data.weights[i])
        pair = row.get(name, 0) + row.get(parent, 0)
        if pair <= .98:
            continue
        blend = strength * min(1, 3 - abs(x[i]))
        row[name] = row.get(name, 0) * (1 - blend) + pair * weights[i] * blend
        row[parent] = pair - row[name]
        data.weights[i] = [(k, w) for k, w in row.items() if w > 1e-6]
    if shift:
        updated = center + shift * radius * inside
        data.bones[parent] = grand, start, updated, angle
        data.bones[name] = parent, updated, end, roll


def expressions(data):
    # 위아래 입술과 눈꺼풀은 대상마다 틈이 다르다. 고정 배율로 과도하게 밀지 않는다.
    data.xyz += .045 * data.deltas["JawOpen"]
    data.deltas["Smile"] = data.deltas["Smile"] * .8 + data.deltas["JawOpen"] * .042
    data.deltas["JawOpen"] *= .34
    faces = data.faces[data.xyz[data.faces, 2].mean(axis=1) > .83 * data.xyz[:, 2].max()]
    row, col = faces.ravel(), np.roll(faces, -1, axis=1).ravel()
    degree = np.maximum(1, np.bincount(row, minlength=len(data.xyz)))
    need(not contacts(data.xyz, faces), "중립 얼굴 교차")
    # 평면이 아닌 사각면은 교환할 때 다른 대각선으로 나뉠 수 있다.
    variants = [faces, np.vstack((faces[:, [0, 1, 2]], faces[:, [0, 2, 3]])),
                np.vstack((faces[:, [0, 1, 3]], faces[:, [1, 2, 3]]))]
    for key, delta in data.deltas.items():
        amount = np.ones(len(data.xyz))
        for _ in range(32):
            trial = data.xyz + amount[:, None] * delta
            for surface in variants:
                pairs = contacts(trial, surface)
                if pairs:
                    break
            if not pairs:
                break
            ids = np.unique(surface[np.asarray(pairs).ravel()])
            amount[ids] *= .92
            nearby = np.bincount(row, weights=amount[col], minlength=len(degree)) / degree
            amount = np.minimum(amount, .5 * (amount + nearby))
        need(not pairs, "표정 충돌 " + key)
        delta *= amount[:, None]


def tune(data, key):
    rules = read(ROOT, "bases/tuning.json")[key]
    for side in ("_l", "_r"):
        for bone, settings in rules.items():
            name = bone + side
            parent, joint, tip, _ = data.bones[name]
            start = data.bones[parent][1]
            axis = unit(unit(joint - start) + unit(tip - joint))
            turn = np.array([1, 0, 0]) if bone == "calf" else unit(np.cross(joint - start, [0, -1, 0]))
            hinge(data, name, unit(np.cross(turn, axis)), settings)
        if data.deltas:
            for finger in ("middle", "ring", "pinky", "index"):
                name = finger + "_02" + side
                parent, joint, tip, _ = data.bones[name]
                palm = data.bones["pinky_01" + side][1] - data.bones["index_01" + side][1]
                inside = unit(np.cross(palm, tip - joint)) * (1 if side == "_l" else -1)
                hinge(data, name, inside, (0, 0, .84, .26, 0, .85))
    if data.deltas:
        expressions(data)
        # 발끝 인접면이 서로 파고드는 원자료의 좁은 홈을 완화한다.
        toes = [i for i, row in enumerate(data.weights)
                if any(n.startswith("ball_") and w > .6 for n, w in row)]
        row, col = data.faces.ravel(), np.roll(data.faces, -1, axis=1).ravel()
        for _ in range(5):
            avg = np.column_stack([np.bincount(row, weights=a[col]) / np.bincount(row) for a in data.xyz.T])
            data.xyz[toes] += .38 * (avg[toes] - data.xyz[toes])
        data.xyz[:, 2] -= data.xyz[:, 2].min()
