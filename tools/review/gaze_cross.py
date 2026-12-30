"""조립 GLB의 시선·감기와 표정, 눈가의 착장 부품을 같은 자세에서 대조한다."""

from pathlib import Path

import numpy as np

from scripts.appearance import motion
from scripts.base import digest, need, sha
from scripts.form.states import expressions
from scripts.gaze.contract import SIDES, required
from scripts.gaze.states import controls, inspect
from tools.geometry import expressions as facial
from tools.geometry import brows
from . import face_detail, oral


def settings(glb, plan, states):
    g = plan["gaze"]
    groups = expressions(glb, plan)
    selected = {k: groups[k] for k in ("smile", "open") if groups.get(k)}
    pieces = {p["id"] for stage in plan.get("stages", []) if stage["id"] in ("hair", "clothes")
              for p in stage["parts"]}
    if "base" in states:
        pieces.update(set(states["worn"]) - set(states["base"]))
    pieces = sorted((pieces & set(glb.parts))-required(g))
    # 단독 진단에서도 동일한 실제 키와 범위를 쓴다. 없는 동작은 0점이나 성공으로 표시하지 않는다.
    pack = facial.bind(glb, plan)
    paths = [Path(__file__), Path(__file__).with_name("gaze_shots.py"), Path(face_detail.__file__),
             Path(facial.__file__), Path(brows.__file__)]
    if pack:
        paths.append(Path(__file__).resolve().parents[2]/"references/face_poses.json")
        pieces = sorted(set(pieces)-{v["part"] for v in pack["brows"].values()})
    return dict(version=3, expressions=selected, wear=pieces, face=pack, oral=oral.settings(plan,groups),
                closures=plan.get("form",{}).get("closures",[]), tools={p.name:sha(p) for p in paths})


def phases(g, spec):
    """기본 98자세와 별도인 교차 표본. 이름은 수치와 원근 촬영의 연결 키다."""
    b = g["limits_deg"]
    l, r, u, d = -b["left"], b["right"], b["up"], -b["down"]
    result = []

    def add(label, role, x, y, blink):
        result.append(dict(id=label, role=role, input=[x,y,blink]))

    add("rest","rest",0,0,0)
    if spec["wear"]:
        for label,x,y in (("up",0,u),("down",0,d),("left",l,0),("right",r,0),
                          ("nw",l,u),("ne",r,u),("sw",l,d),("se",r,d)):
            add("wear_"+label,"rest",x,y,0.)
        for level in (.125, .25, .5, .75, 1.):
            add("wear_b"+str(round(level*1000)), "rest", 0,u,level)
    roles = sorted(spec["expressions"])
    if "open" in roles and "smile" in roles:
        roles.append("mixed")
    for role in roles:
        for label,x,y,blink in (
            ("front",0,0,0.), ("up",0,u,0.), ("down",0,d,0.),
            ("early",0,u,.125), ("half",0,0,.5), ("shut",0,0,1.),
            ("nw",l,u,1.), ("ne",r,u,1.), ("sw",l,d,1.), ("se",r,d,1.),
            ("up_shut",0,u,1.), ("down_shut",0,d,1.),
        ):
            add(role+"_"+label, role, x,y,blink)
    if spec.get("face"):
        for name in sorted(spec["face"]["presets"]):
            values = spec["face"]["presets"][name]["v"]
            result.append(dict(id="pose_"+name, role="pose", input=values[:3], values=values))
        for name, values in facial.transitions(spec["face"]):
            result.append(dict(id="between_"+name,role="pose",input=values[:3],values=values))
    return result


def combined(glb, g, spec, sample, rig):
    """시선 키를 먼저 정하고 이름이 다른 미소·개구만 중립 대비 변위로 합산한다."""
    shot = controls(glb, g, *sample["input"], rig)
    role = sample["role"]
    if role == "pose":
        _,_,parts = facial.command(g,spec["face"],sample["values"])
        # 입은 검토 화면과 같은 중립→목표의 선형 가중치다. 나머지는 중립 0의 절대 키다.
        for name,effects in parts.items():
            piece=glb.parts[name][0]
            shot["weights"][str(piece.node)] = [
                float(w+(1.-w)*effects[key]) if key in effects else w
                for key,w in zip(piece.targets,piece.weights,strict=True)]
        return shot
    for key, values in spec["expressions"].items():
        amount = .5 if role == "mixed" else float(role == key)
        if not amount:
            continue
        for node, desired in values.items():
            part = glb.by_node[int(node)]
            piece = glb.parts[part][0]
            base = piece.weights
            actual = shot["weights"].setdefault(node, list(base))
            for i, (v, v0) in enumerate(zip(desired, base, strict=True)):
                if v != v0:
                    need(actual[i] == v0, "시선·표정 중복 가중치 "+part)
                    actual[i] += amount * (v - v0)
    fold = facial.fold(g,spec.get("face"),{},{"smile":1.,"mixed":.5}.get(role,0.),[sample["input"][2]]*2)
    for part,effects in fold.items():
        p = glb.parts[part][0]
        for key,weight in effects.items():
            shot["weights"][str(p.node)][list(p.targets).index(key)] = weight
    return shot


def _local_faces(x, f, centers, extent):
    """검사 중인 눈에서 멀리 떨어진 전신·의상 면은 BVH에 올리지 않는다."""
    tri = x[f]
    lo, hi = tri.min(axis=1), tri.max(axis=1)
    use = np.zeros(len(f), dtype=bool)
    for pt, reach in zip(centers, extent, strict=True):
        use |= (lo <= pt+reach).all(axis=1) & (hi >= pt-reach).all(axis=1)
    return np.flatnonzero(use)


def _warn(g):
    notes, counts = [], {}
    for k, routes in g["lids"].items():
        counts[k] = {side:len(r["blink"]) for side,r in routes.items()}
    for side in SIDES:
        values = {steps[side] for steps in counts.values() if side in steps}
        if min(values) < 3:
            notes.append(side+" 감기 1~2단계 포함. 직선 보간과 상하 추종이 겹치는 중간 자세를 확인하세요.")
        if len(values) > 1:
            notes.append(side+" 눈꺼풀과 부속의 감기 단계 수가 다릅니다. 연결을 확인하세요.")
    return counts, notes


def coverage(spec):
    missing = [key for key in ("smile","open") if key not in spec["expressions"]]
    limited = {k:v["missing"] for k,v in (spec.get("face") or {}).get("presets",{}).items() if v["missing"]}
    return missing, limited


def _brow_error(label, item):
    if item["skin_hits"] or item["trim_hits"]:
        return "피부·부속 교차"
    if item["reversed_points"] == item["vertices"]:
        return "중립보다 피부 안쪽으로 완전히 넘어감"
    if label in {"pose_inner", "pose_outer"} and item["moved_mm"] <= .0001:
        return "제어 키의 실측 이동 없음"
    d = item["inner_tail_difference_mm"]
    if label == "pose_outer" and (d is None or d <= .0001):
        return "안쪽과 꼬리의 실제 이동이 같음"
    return ""


def measure(glb, g, spec, original, native=None):
    # mathutils는 별도 Blender에만 있다.
    from scripts.gaze.probe import _tree, _surface, _window
    rig = inspect(glb, g)
    facts = original["geometry"]
    centers = [np.array(facts[k]["center_mm"]) for k in SIDES]
    radii = [facts[k]["radius_mm"][1] for k in SIDES]
    extent = np.array(radii)*1.65
    faces = {}
    brow_parts = {r["part"] for r in spec["face"]["brows"].values()} if spec.get("face") else set()
    mapping = face_detail.indices(spec, native)
    for name in sorted(required(g) | set(spec["wear"]) | brow_parts):
        start, tris = 0, []
        for p in glb.parts[name]:
            tris.append(p.triangles.astype(np.int64)+start)
            start += len(p.xyz)
        faces[name] = np.vstack(tris)

    # 모든 면을 항상 읽는 부품의 순서만 고정한다. 국소 영역과 충돌 트리는 자세마다 새로 구한다.
    complete = {}
    def local(name, state, *, full=False):
        x = _surface(glb, name, state)
        # 가림 광선은 코·이마 등 먼 앞면도 지나므로 피부는 자르지 않는다.
        idx = np.arange(len(faces[name])) if full else _local_faces(x, faces[name], centers, extent)
        if len(idx) == 0:
            return None
        # 실제 삼각형 번호를 유지해 원래 있던 접촉과 새 교차를 구분한다.
        if full and name in complete:
            used, tri, listing = complete[name]
        else:
            used, ids = np.unique(faces[name][idx].ravel(), return_inverse=True)
            tri = ids.reshape(-1,3)
            listing = tri.tolist()
            if full:
                complete[name] = (used, tri, listing)
        points = x[used]
        return points, tri, idx, _tree(points, listing)

    fixed, moving = {}, []
    rest = motion.state(glb, {})
    for name in spec["wear"]:
        q = glb.parts[name]
        if any(p.targets or p.skin and any(
            g["eyes"][side]["bone"] in p.skin[2] and
            np.any((p.skin[0] == p.skin[2].index(g["eyes"][side]["bone"])) & (p.skin[1] > 0))
            for side in SIDES) for p in q):
            moving.append(name)
        else:
            target = local(name, rest)
            if target:
                fixed[name] = target
    failures, rows, reference = [], [], {}
    counts, review = _warn(g)
    baseline = {}
    missing, limited = coverage(spec)
    if missing:
        review.append("키가 없어 미측정한 표정 교차 · "+", ".join(missing))
    if limited:
        missing_roles = sorted({k for v in limited.values() for k in v})
        review.append(f"일부만 적용된 표정 {len(limited)}개 · 미지원 역할 "+", ".join(missing_roles))
    if spec["closures"] and not mapping:
        review.append("편집 정점과 GLB 대응이 없어 입술 접촉선은 미측정입니다.")
    elif spec.get("face") and not mapping:
        review.append("입술 접촉선을 지정하지 않아 해당 간격은 미측정입니다.")
    near = set(fixed)
    contact_names = sorted(set(g["skin"])|set(g["lids"]))
    contact_faces = None
    for sample in phases(g,spec):
        row = dict(sample, eyes={}, contacts=[])
        state = motion.state(glb, combined(glb,g,spec,sample,rig))
        wear = dict(fixed)
        for nm in moving:
            target = local(nm, state)
            if target:
                wear[nm] = target
                near.add(nm)
        patches = {}
        skin_xyz, skin_faces, start = [], [], 0
        for name in contact_names:
            patch = local(name,state,full=True)
            if patch:
                patches[name] = patch
                skin_xyz.append(patch[0])
                if contact_faces is None:
                    skin_faces.append(patch[1]+start)
                start += len(patch[0])
        need(skin_xyz, "눈 주위에 등록한 피부나 눈꺼풀이 없습니다.")
        if contact_faces is None:
            contact_faces = np.vstack(skin_faces).tolist()
        skin = _tree(np.vstack(skin_xyz), contact_faces)
        row["lips"] = face_detail.lips(glb,spec,state,mapping,sample)
        row["brows"] = face_detail.forehead(glb,g,spec.get("face"),state,faces,patches,baseline,sample["id"])
        if any(not item["passed"] for item in row["lips"]):
            failures.append(sample["id"]+" · 입술 대응선의 닫힘·개구·역전 또는 분할 오류")
        for side,info in row["brows"].items():
            reason = _brow_error(sample["id"],info)
            if reason:
                failures.append(sample["id"]+" · "+side+" 눈썹 "+reason)
            elif info["reversed_points"] or (sample["id"]=="rest" and info["behind_points"]):
                review.append(sample["id"]+" · "+side+" 눈썹의 피부 안쪽 점과 이마 면 방향을 확인하세요.")
        for k,center,r in zip(SIDES,centers,radii,strict=True):
            name = g["eyes"][k]["part"]
            eye = local(name,state)
            need(eye is not None, "회전 범위를 벗어난 안구 "+name)
            patches[name] = eye
            margin = float(skin.find_nearest(center.tolist())[3]-r)
            clash = margin < -.002 if facts[k]["shape"]=="sphere" else bool(eye[3].overlap(skin))
            idx = rig[1][k]
            delta = state[0][idx] @ np.linalg.inv(glb.matrices[idx])
            marker = delta[:3,:3] @ (np.array(facts[k]["marker_mm"])-center)+center
            blink = sample["values"][3] if k=="R" and "values" in sample else sample["input"][2]
            angles = (0,45,60,90) if blink == 1 else (0,)
            seen = {str(a): _window(eye[3],skin,center,r,marker,a if k=="L" else -a) for a in angles}
            row["eyes"][k] = dict(crosses=clash,sphere_margin_mm=margin,views=seen)
            if clash:
                failures.append(sample["id"]+" · "+k+" 피부와 안구 교차")
            if blink == 1 and any(v["visible"] for v in seen.values()):
                failures.append(sample["id"]+" · "+k+" 완전 감기에서 안구 노출")
            if not blink and not seen["0"]["marker"]:
                review.append(sample["id"]+" · "+k+" 홍채 표식 가림의 의도를 확인하세요.")
        for name, a in patches.items():
            for other, b in wear.items():
                pairs = {(int(a[2][i]),int(b[2][j])) for i,j in a[3].overlap(b[3])}
                if not pairs:
                    continue
                pair = (name, other)
                if sample["id"] == "rest":
                    reference[pair] = pairs
                created = pairs-reference.get(pair,set())
                row["contacts"].append(dict(parts=[name,other], count=len(pairs), added=len(created),
                                            example=list(min(created or pairs))))
        rows.append(row)
    contacts = {}
    for row in rows:
        for item in row["contacts"]:
            k = tuple(item["parts"])
            if k not in contacts or item["added"] > contacts[k][0]:
                contacts[k] = (item["added"],row["id"],item["count"])
    for (a,b),(n,label,total) in sorted(contacts.items()):
        review.append(f"{a} / {b} · {label} 교차 {total}쌍, 중립 대비 새 삼각형 쌍 {n}개. 가림과 관통을 구분하세요.")
    layer_test = oral.measure(glb,spec.get("oral"))
    if layer_test:
        if layer_test["cuts"]:
            index,part=layer_test["cuts"][0]
            failures.append(f"{part} · 피부 앞 구강 색면의 교차 또는 가림 {len(layer_test['cuts'])}건. "
                            f"첫 결합 {layer_test['rows'][index]['input']}")
        if layer_test["manual"]:
            review.append("입 안쪽·실제 공동 또는 투영 밖의 표면을 사진으로 확인하세요. "+", ".join(layer_test["manual"]))
    return dict(asset=glb.sha, settings=digest(spec), rows=rows, blink_steps=counts, nearby=sorted(near),
                oral=layer_test,
                lip_pairs="mapped" if mapping else "not_measured",
                missing=missing, limited_presets=limited,
                failures=failures, review=review, passed=not failures)


def validate(data, asset, g, spec, *, paired=True):
    need(data["asset"] == asset and data["settings"] == digest(spec), "다른 파일 또는 표정 교차 조건")
    oral.validate(data["oral"],spec.get("oral"))
    need(not data["passed"] or data["oral"] is None or data["oral"]["passed"], "입 안쪽 색면 관통 누락")
    need(data["blink_steps"] == _warn(g)[0], "감기 단계 기록이 다릅니다.")
    need(set(data["nearby"]) <= set(spec["wear"]), "미등록 착장 부품의 교차")
    need((data["missing"],data["limited_presets"]) == coverage(spec), "확인하지 않은 표정의 기록 오류")
    mapped = bool(paired and spec["closures"])
    need(data["lip_pairs"] == ("mapped" if mapped else "not_measured"), "입술 대응표의 검사 상태 누락")
    expected_rows = phases(g,spec)
    need(len(data["rows"]) == len(expected_rows), "표정 교차 표본 수가 다릅니다.")
    for row, expected in zip(data["rows"], expected_rows, strict=True):
        need(all(row[key]==v for key,v in expected.items()),"표정과 시선 교차 표본 누락")
        for k in SIDES:
            t=row["eyes"][k]
            closed=(row["values"][3] if k=="R" and "values" in row else row["input"][2])==1.
            need(set(t["views"])==({"0","45","60","90"} if closed else {"0"}), "표정 가림 구도 누락")
            if data["passed"]:
                need(not t["crosses"] and (not closed or not any(v["visible"] for v in t["views"].values())),
                     "표정 교차의 측정치와 판정이 다릅니다.")
        if data["passed"]:
            need(all(r["passed"] for r in row["lips"]), "입술 대응 기록 불일치")
            need(not any(_brow_error(row["id"],b) for b in row["brows"].values()),
                 "눈썹과 피부의 교차 기록 불일치")
        need(set(row["brows"]) == (set(SIDES) if spec.get("face") else set()), "눈썹 표본 누락")
        need([v["id"] for v in row["lips"]] == ([c["id"] for c in spec["closures"]] if mapped else []),
             "입술 표본 누락")
        for item in row["lips"]:
            need(item["pose"] == "mixed_"+row["id"] and (not item["passed"] or item["split_mm"]<=.05),
                 "표정별 입술 대응 또는 분할 판정 오류")
    need(data["passed"] == (not data["failures"]), "표정 교차 상태 불일치")
