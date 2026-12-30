"""표정 시험에서 눈썹과 속눈썹, 등록 입선의 간격을 본다. Blender 좌표 대응을 추측하지 않는다."""
import numpy as np

from scripts.base import need
from scripts.form.lips import gaps
from scripts.gaze.contract import SIDES


def indices(spec, native):
    """편집본 입술 번호를 실제 GLB 대응으로 바꿀 수 있을 때만 사용한다."""
    if native is None:
        return {}
    result = {}
    for rule in spec["closures"]:
        for side in ("upper","lower"):
            part = rule[side]["part"]
            key = part+"__vertex"
            need(key in native, "입술의 GLB 대응 누락 "+part)
            unique, first = np.unique(native[key], return_index=True)
            need(np.array_equal(unique,np.arange(len(unique))), "입술 원점 대응 누락 "+part)
            result[part] = (first, np.asarray(native[key]))
    return result


def lips(glb, spec, state, mapping, sample):
    from scripts.gaze.probe import _surface

    if not mapping:
        return []
    # 기존 계약의 높이축과 원점 순서, 개구 뒤집힘 허용량을 그대로 사용한다.
    positions, spread = {}, {}
    for part, (ids, original) in mapping.items():
        vertices = _surface(glb,part,state)
        need(len(vertices) == len(original), part+" 입술의 GLB 정점 수 불일치")
        p = vertices[ids]
        spread[part] = np.linalg.norm(vertices-p[original],axis=1)
        positions[part] = p[:,[0,2,1]]*[.001,-.001,.001]
    return [measure_line(rule,positions,spread,sample) for rule in spec["closures"]]


def measure_line(rule, positions, spread, sample):
    """닫힘은 높이와 깊이까지, 개구는 중심 높이, 모든 표본은 역전과 내보내기 분할을 확인한다."""
    label = sample["id"]
    line = gaps(rule, positions, "mixed_"+label)
    if label in {"rest","pose_neutral","pose_talkEnd"}:
        line["passed"] &= gaps(rule,positions,"rest")["passed"]
    if sample["role"] == "open":
        line["passed"] &= gaps(rule,positions,"open_100")["passed"]
    rows = [rule[k] for k in ("upper","lower")]
    line["split_mm"] = max(float(spread[r["part"]][r["vertices"]].max()) for r in rows)
    # scripts.form.lips.check_glb에서 사용하는 0.00005 m 분할 정점 기준.
    line["passed"] = bool(line["passed"] and line["split_mm"] <= .05)
    return line


def framing(glb, rules, native):
    """원래 접촉선의 중점과 폭으로만 확대한다. 대응표가 없으면 입 위치를 추측하지 않는다."""
    if not rules:
        return None
    mapping = indices({"closures":rules},native)
    if not mapping:
        return None
    points = []
    for part,(ids,_) in mapping.items():
        xyz = np.vstack([glb.sample(p,normals=False)[0] for p in glb.parts[part]])[ids]
        for rule in rules:
            for end in (rule["upper"],rule["lower"]):
                if end["part"] == part:
                    points.append(xyz[end["vertices"]])
    points = np.vstack(points)
    width = float(np.ptp(points[:,0]))
    if width <= 1.e-7:
        return None
    return dict(center=np.median(points,axis=0).tolist(), span=width)


def brow_motion(points, neutral, reference, label):
    """미간·꼬리 키가 이름만 있거나 서로 같은 동작인 경우를 분리한다. 단위 mm."""
    delta = points-neutral
    peak = float(np.linalg.norm(delta,axis=1).max())
    distinct = None
    if label == "pose_inner":
        reference["inner"] = delta
    elif label == "pose_outer" and "inner" in reference:
        distinct = float(np.linalg.norm(delta-reference["inner"],axis=1).max())
    return peak, distinct


def forehead(glb, g, pack, state, bodies, patches, neutral, label):
    from scripts.gaze.probe import _surface,_tree

    if not pack:
        return {}
    skin = [patches[n] for n in g["skin"] if n in patches]
    other = [patches[n] for n in g["lids"] if n not in g["skin"] and n in patches]
    result = {}
    for side in SIDES:
        name = pack["brows"][side]["part"]
        brow = _surface(glb,name,state)
        tree = _tree(brow,bodies[name].tolist())
        # 눈썹 패치의 양면을 따로 그린 경우에도 접촉은 실제 삼각형에서 구한다.
        touches = sum(len(tree.overlap(p[3])) for p in skin)
        hits = sum(len(tree.overlap(p[3])) for p in other)
        nearest = [min((p[3].find_nearest(v) for p in skin),key=lambda h:h[3]) for v in brow.tolist()]
        distances = np.array([h[3] for h in nearest])
        # 전체 패치가 이마 안으로 넘어간 경우는 삼각형 교차가 사라질 수도 있다.
        offsets = brow - np.asarray([tuple(h[0]) for h in nearest])
        signed = (offsets * np.asarray([tuple(h[1]) for h in nearest])).sum(axis=1)
        ref = neutral.setdefault(side,dict(gap=distances,xyz=brow,sign=signed))
        reverse = int(np.count_nonzero((signed < -.002) & (ref["sign"] > .002)))
        trim = min((float(p[3].find_nearest(v)[3]) for p in other for v in brow.tolist()),default=None)
        change = np.abs(distances-ref["gap"])
        moved, contrast = brow_motion(brow,ref["xyz"],ref,label)
        result[side] = dict(part=name, minimum_mm=float(distances.min()), maximum_mm=float(distances.max()),
                            drift_mm=float(change.max()), closest_trim_mm=trim, moved_mm=moved,
                            inner_tail_difference_mm=contrast, reversed_points=reverse,
                            behind_points=int(np.count_nonzero(signed < -.002)),vertices=len(brow),
                            skin_hits=touches, trim_hits=hits)
        patches[name] = (brow,bodies[name],np.arange(len(bodies[name])),tree)
    return result
