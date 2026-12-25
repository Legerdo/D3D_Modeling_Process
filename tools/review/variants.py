"""기존 후보의 유효성과 별도로 실제로 겹치는 영역을 읽기 전용으로 확인한다."""

import numpy as np

from scripts.base import finite, need, read, safe, sha, token
from scripts.appearance.glb import GLB
from scripts.candidates import geometry, registry
from scripts.form import comparison, shape, states
from scripts.workflow import locked
from .assets import delivery


def weights(inputs, available):
    result = {}
    for value in inputs:
        name, sep, raw = value.rpartition("=")
        need(sep and name in available and name not in result, "GLB에 없거나 중복된 키입니다. 이름=수치를 확인하세요.")
        level = float(raw)
        need(finite(level) and 0 <= level <= 1, "모프 계수는 0~1입니다.")
        result[name] = level
    return result


def transition(folder, capture, path, part, points, groups, inputs):
    data = safe(capture, "appearance/mapping.npz", file=True)
    index = read(folder, "delivery.json")["files"]
    need(index.get(data.relative_to(folder).as_posix()) == sha(data), "인계 당시 GLB 분할점 대응표와 다릅니다.")
    glb = GLB(path)
    with np.load(data, allow_pickle=False) as arrays:
        key = part + "__vertex"
        need(key in arrays, "기존 인계본에 이 부품의 분할 정점 대응이 없습니다.")
        source = arrays[key]
    need(np.array_equal(np.unique(source), np.arange(len(points))), "선발 부품과 인계 본체의 원래 점이 다릅니다.")
    original = states.samples(glb, part, {})
    need(len(original) == len(source), "인계 정점 수와 대응표가 다릅니다.")
    settings = weights(inputs, glb.parts[part][0].targets)
    tests = [({name: val}, name) for name, val in settings.items()]
    if len(settings) > 1:
        tests.append((settings, None))
    output = []
    for controls, name in tests:
        posed = states.samples(glb, part, {part: controls})
        change = np.linalg.norm(posed - original, axis=1) * 1000.
        areas = {}
        for group, mask in groups.items():
            if not mask.any():
                continue
            rule = dict(id=group, part=part, vertices=np.flatnonzero(mask).tolist(), max_mm=0)
            values = states.protect(original, posed, source, rule)
            ids = np.unique(source[(change > .001) & mask[source]])
            areas[group] = dict(vertices=values["count"], moved_over_micron=len(ids),
                                max_mm=values["max_mm"], worst_native=values["worst"])
        output.append(dict(key=name, controls=controls, whole_max_mm=float(change.max()), areas=areas))
    return dict(part=part, samples=output, pose="GLB neutral skeleton; specified target weights only")


def check(arg, target, focus, morphs=None):
    folder, _, capture, path = delivery(arg)
    plan, _ = locked(folder)
    reg = registry.registry(folder, plan, token(target))
    d, req, choice = registry.record(folder, reg)
    stamp = read(capture, "measurements.json")["candidates"]["selections"][target]
    need(choice and choice["id"] and stamp == sha(d.parent/"registry.json"), "선발과 인계본의 이력이 다릅니다.")
    with np.load(safe(d, "surfaces.npz", file=True), allow_pickle=False) as data:
        m = data["matrix"].astype(float)
        world = {k: data[k] @ m[:3,:3].T + m[:3,3] for k in req["recipes"]}
        if focus == "selected":
            need("focus" in data, "구형 비교는 --focus lower_face 또는 region을 지정하세요.")
            mask = data["focus"]
        elif focus == "region":
            mask = data["mask"]
        else:
            guide = read(folder, "appearance.json")["cheek"]
            need(req["profile"] == "face" and guide and guide["part"] == req["object"],
                 "얼굴의 실제 입·눈선과 홍채 위치가 필요합니다.")
            region = geometry.Region(world["cand_01"], data["edges"], data["mask"], data["gain"] == 0,
                                     dict(rings=0), guide)
            mask = shape.focus_mask(region, dict(focus="lower_face"))
    table = comparison.pairs({k:xyz[mask] for k,xyz in world.items()})
    result = dict(diagnostic_only=True, focus=focus, vertices=int(mask.sum()), selected=choice["id"],
                  matching=[k for k, value in table.items() if not value["distinct"]], pairs=table)
    if morphs:
        groups = {"focus": mask}
        base = world["cand_01"]
        if focus == "lower_face":
            x, y, z = base.T
            front = region.mask & (y < y[region.mask].mean())
            dx = abs(x - guide["mid_x_m"]) / guide["iris_dx_m"]
            dz = (z - guide["eye_z_m"]) / (guide["eye_z_m"] - guide["mouth_z_m"])
            groups["eye_level"] = front & (abs(dz) < .15) & (dx < 1.2)
            groups["forehead"] = front & (dz > .2) & (dx < .65)
        result["transition"] = transition(folder, capture, path, req["object"], base, groups, morphs)
    return result
