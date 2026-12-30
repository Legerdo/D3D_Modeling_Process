"""피부와 붙어 있는 입 안쪽 색면의 가림. 실제 구강이나 피부를 파고드는 지지부와 구분한다."""

from pathlib import Path
import numpy as np

from scripts.base import need, sha
from scripts.appearance import motion
from tools.geometry import mouth
from tools.geometry.expressions import MOUTH


def settings(plan, groups):
    oral = plan.get("form",{}).get("refinement",{}).get("oral")
    if not oral or not oral.get("inside"):
        return None
    roles = {k:groups[k] for k in MOUTH if groups.get(k)}
    return dict(oral=oral, targets=roles, source=sha(Path(__file__)), helper=sha(Path(mouth.__file__)))


def samples(spec):
    """기본 검사는 등록된 키의 끝과 턱 전진·개구 중 당김 전환을 본다."""
    keys = [k for k in MOUTH if spec["targets"].get(k)]
    if not keys:
        yield {}
        return
    yield from mouth.levels(keys)
    if set(("open","corner","thrust")) <= set(keys):
        for w in (.25,.5,.75):
            yield dict.fromkeys(keys,0.) | dict(open=1.,corner=w,thrust=1.)


def weights(glb, spec, entry):
    """검토 화면과 같은 중립 대비 변위를 사용한다. 역할별 이름을 정점 번호로 추측하지 않는다."""
    output = {}
    for name, value in entry.items():
        if value == 0:
            continue
        for node, vector in spec["targets"][name].items():
            piece = glb.parts[glb.by_node[int(node)]][0]
            row = output.setdefault(node,list(piece.weights))
            for i,(source,end) in enumerate(zip(piece.weights,vector,strict=True)):
                if end != source:
                    need(row[i]==source,"입 자세에 중복된 키가 있습니다.")
                    row[i] = source+(end-source)*value
    return output


def _faces(glb, name):
    start, result = 0,[]
    for p in glb.parts[name]:
        result.append(p.triangles.astype(np.int64)+start)
        start += len(p.xyz)
    return np.vstack(result)


def _depth(vertices, faces, patches):
    """입 부품과 XY 범위가 겹치는 피부 면만 남긴다. 정상 방향을 보는 사진과 같은 +Z 축이다."""
    from scripts.gaze.probe import _tree
    xyz = np.vstack(list(patches.values()))
    low,high = xyz.min(axis=0),xyz.max(axis=0)
    tri = vertices[faces,:2]
    mask = (tri.min(axis=1)<=high[:2]).all(axis=1) & (tri.max(axis=1)>=low[:2]).all(axis=1)
    if not mask.any():
        return None
    pts, inverse = np.unique(faces[mask].ravel(),return_inverse=True)
    skin = _tree(vertices[pts],inverse.reshape(-1,3).tolist())
    origin = float(max(high[2],vertices[pts,2].max()))+1.
    return skin, origin, float(origin-vertices[pts,2].min()+1.)


def summarize(tree, points, faces):
    from scripts.gaze.probe import _tree
    gaps = (mouth.clearance(tree[0],points,tree[1],tree[2]) if tree else
            np.full(len(points),np.nan))
    measured = np.isfinite(gaps)
    return dict(vertices=len(points), projected=int(measured.sum()),
                minimum_mm=float(gaps[measured].min()) if measured.any() else None,
                hidden=int((gaps<-.002).sum()),
                hits=len(_tree(points,faces.tolist()).overlap(tree[0])) if tree else 0)


def classify(rest, now):
    """중립에서 전부 피부 앞에 놓였던 표면만 자동 판정한다."""
    if (not rest["vertices"] or rest["projected"] != rest["vertices"]
            or rest["hits"] or rest["minimum_mm"] is None or rest["minimum_mm"] <= .002):
        return "inspect"
    if now["hits"] or now["hidden"]:
        return "cut"
    if now["projected"]!=rest["vertices"]:
        return "inspect"
    return "clear"


def measure(glb, spec):
    from scripts.gaze.probe import _surface
    if spec is None:
        return None
    parts = spec["oral"]
    names = [parts["skin"],*parts["inside"]]
    need(set(names) <= set(glb.parts),"입 주변 가림 대상이 GLB에서 빠졌습니다.")
    faces = {n:_faces(glb,n) for n in names}
    skin=parts["skin"]
    rows = []
    for entry in samples(spec):
        state = motion.state(glb,dict(weights=weights(glb,spec,entry)))
        patches = {n:_surface(glb,n,state) for n in parts["inside"]}
        surface = _depth(_surface(glb,skin,state),faces[skin],patches)
        observed = {n:summarize(surface,p,faces[n]) for n,p in patches.items()}
        rows.append(dict(input=entry,parts=observed))
    return dict(rows=rows,**verdict(rows))


def verdict(rows):
    cuts,manual = [],set()
    for i,row in enumerate(rows):
        for part,item in row["parts"].items():
            state = classify(rows[0]["parts"][part],item)
            if state=="cut":
                cuts.append([i,part])
            if state=="inspect":
                manual.add(part)
    return dict(cuts=cuts, manual=sorted(manual), passed=not cuts)


def validate(block, spec):
    if spec is None:
        need(block is None,"등록되지 않은 구강 가림 검사")
        return
    rows = block["rows"]
    need([r["input"] for r in rows]==list(samples(spec)),"입 모프 결합의 끝 또는 중간 표본 누락")
    for row in rows:
        need(set(row["parts"])==set(spec["oral"]["inside"]),"입 안쪽 부품 누락")
        for part,item in row["parts"].items():
            need(item["vertices"]==rows[0]["parts"][part]["vertices"] and item["vertices"]>0
                 and 0<=item["hidden"]<=item["projected"]<=item["vertices"] and item["hits"]>=0,
                 "입 면 가림의 표본 수 오류")
            need((item["minimum_mm"] is None and not item["projected"]) or
                 (item["projected"] and np.isfinite(item["minimum_mm"]) and
                  bool(item["hidden"])==(item["minimum_mm"]<-.002)), "입 면의 깊이·가림 기록 불일치")
    need(all(block[k]==v for k,v in verdict(rows).items()),"입 면의 교차 기록과 판정 불일치")
