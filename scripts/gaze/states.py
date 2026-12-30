"""평소 머리 축에서 GLB 시선 본의 로컬 회전과 단계별 눈꺼풀 값을 만든다."""
import math

import numpy as np

from ..base import need
from .contract import SIDES, drive, required, validate


def _mul(a, b):
    return np.r_[a[3]*b[:3] + b[3]*a[:3] + np.cross(a[:3], b[:3]),
                 a[3]*b[3]-a[:3] @ b[:3]]


def _axis(v, degrees):
    t = math.radians(degrees) / 2
    return np.r_[v*math.sin(t), math.cos(t)]


def inspect(glb, g):
    validate(g)
    need(required(g) <= set(glb.parts), "GLB에 시선 부품이 빠졌습니다.")
    parent = {i: k for k in glb.matrices for i in glb.nodes[k].get("children", [])}

    def find(name):
        choices = [k for k in glb.matrices if glb.nodes[k].get("name") == name]
        need(len(choices) == 1, "시선 본 누락 또는 이름 중복 " + name)
        return choices[0]

    head = find(g["head"])
    result = {}
    for k in SIDES:
        eye = g["eyes"][k]
        node = find(eye["bone"])
        info = glb.nodes[node]
        need(parent.get(node) == head and "matrix" not in info,
             f"{k} 시선 본은 머리 직계 자식의 회전 노드로 만드세요.")
        for i in (head, node):
            block = glb.matrices[i][:3,:3]
            scale = np.linalg.svd(block, compute_uv=False)
            need(np.linalg.det(block) > 0 and scale.max() <= scale.min()*(1.+1.e-5), "시선 계층의 비균일 축척·전단·반전은 지원하지 않습니다.")
        part = eye["part"]
        for p in glb.parts[part]:
            need(p.skin is not None, f"{part} 시선 가중치 누락")
            ids, w, labels = p.skin
            need(eye["bone"] in labels and np.all(np.abs(np.where(ids == labels.index(eye["bone"]),
                 w, 0.).sum(axis=1)-1.) < 1.e-5), f"{part} 전체가 하나의 시선 본을 따라야 합니다.")
            for key, attrs in p.targets.items():
                need("POSITION" not in attrs or not np.any(glb.array(attrs["POSITION"])),
                     f"안구 자체를 변형하는 키 {part}/{key}")
        result[k] = node
    for part, routes in g["lids"].items():
        p = glb.parts[part][0]
        for route in routes.values():
            keys = route["blink"] + [v for k, v in route.items() if k != "blink"]
            for key in keys:
                need(key in p.targets and p.weights[list(p.targets).index(key)] == 0,
                     f"눈꺼풀 키가 없거나 기본값이 중립이 아닙니다. {part}/{key}")
    return head, result


def controls(glb, g, x, y, blink, rig=None):
    head, nodes = rig if rig is not None else inspect(glb, g)
    x, y, changes = drive(g, x, y, blink)
    basis = glb.matrices[head][:3,:3]
    basis = basis / np.linalg.norm(basis, axis=0)
    # 좌우는 +Y, 위쪽은 -X. 본 롤이 두 눈에서 달라도 부모 좌표로 변환한 뒤 적용한다.
    delta = _mul(_axis(basis[0], -y), _axis(basis[1], x))
    rotations = {}
    for idx in nodes.values():
        start = np.asarray(glb.nodes[idx].get("rotation", [0,0,0,1]))
        q = _mul(delta, start)
        rotations[str(idx)] = (q / np.linalg.norm(q)).tolist()
    weights = {}
    for name, effect in changes.items():
        part = glb.parts[name][0]
        weights[str(part.node)] = [effect.get(key, w) for key, w in zip(part.targets, part.weights, strict=True)]
    return dict(rotations=rotations, weights=weights)


def frame(glb, g, rig):
    """중립 홍채 중심과 두 시선 본의 간격에서 검수 구도만 정한다."""
    l, r = [np.array(g["eyes"][k]["iris_xz_m"]) for k in SIDES]
    distance = float(np.linalg.norm(l-r))
    z = [float(glb.matrices[i][2,3]) for i in rig[1].values()]
    center = [float((l[0]+r[0])/2), float((l[1]+r[1])/2), sum(z)/2]
    return center, distance


def pictures(add, glb, plan, cfg):
    g = plan["gaze"]
    rig = inspect(glb, g)
    center, distance = frame(glb, g, rig)
    cam = (cfg.get("perspective") or {}).get("distance_m") or distance*9
    b = g["limits_deg"]
    cases = [
        ("center", 0., 0., 0., [0, 45, -45, 60, -60, 90, -90]),
        ("left", -b["left"], 0., 0., [0, 45]),
        ("right", b["right"], 0., 0., [0, -45]),
        ("up", 0., b["up"], 0., [0, 60]),
        ("down", 0., -b["down"], 0., [0, -60]),
        ("half", -b["left"], b["up"], .5, [45]),
        ("shut", b["right"], -b["down"], 1., [0, -45, 90]),
        ("return", 0., 0., 0., [0]),
    ]
    state = "base" if plan.get("wardrobe") else "worn"
    for key, x, y, blink, angles in cases:
        for angle in angles:
            target = list(center)
            if angle:
                eye = g["eyes"]["L" if angle > 0 else "R"]
                target[0], target[1] = eye["iris_xz_m"]
            span = distance * (1.53 if angle else 2.24)
            add(f"gaze_{key}_{angle % 360:03d}", "gaze", state, angle, (target, span), track=True,
                vfov=math.degrees(2*math.atan2(span/2, cam)), distance_m=cam, near_m=cam*.01,
                gaze=[x,y,blink], **controls(glb, g, x, y, blink, rig))
