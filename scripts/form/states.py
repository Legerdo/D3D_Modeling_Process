"""표시 부품과 원래 정점이 대응하는 실제 GLB에서 소체·보호점·단면을 대조한다."""

from collections import defaultdict
import numpy as np

from ..base import need, safe
from .attachments import actions


def body_weights(glb, body, visible):
    need(set(body["weights"]) <= set(visible) and set(body["supports"]) <= set(visible),
         "소체를 표시할 때 보이지 않는 부품이 전환에 들어갔습니다.")
    result = {}
    for part, mapping in body["weights"].items():
        piece = glb.parts[part][0]
        keys = list(piece.targets)
        row = list(piece.weights)
        for k, w in mapping.items():
            need(k in keys, f"실제 GLB에 소체 키가 없습니다. {part}/{k}")
            i = keys.index(k)
            need(w != row[i], f"소체 키가 착장 기본값과 같습니다. {part}/{k}")
            row[i] = w
        result[str(piece.node)] = row
    return result


def expressions(glb, plan):
    result = defaultdict(dict)
    for name, pieces in glb.parts.items():
        p = pieces[0]
        roles = actions(plan, name, p.targets)
        need(not set(roles) & set(plan["form"]["body"]["weights"].get(name, {})),
             name + "의 표정과 소체 키가 겹칩니다.")
        for i, key in enumerate(p.targets):
            if key in roles:
                group = result[roles[key]]
                group.setdefault(str(p.node), list(p.weights))[i] = 1.
    return result


def samples(glb, name, overrides):
    raw = []
    for p in glb.parts[name]:
        points, _ = glb.sample(p, overrides.get(name), normals=False)
        raw.append(points)
    return np.vstack(raw)


def bands(points, origin, rule):
    from ..candidates.geometry import frame

    idx = np.full(int(origin.max()) + 1, -1, dtype=int)
    idx[origin] = np.arange(len(origin))
    # GLB Y 위를 Blender Z 위로 되돌린 뒤 발·손·몸통에 선언한 주축으로 읽는다.
    mapped = (points[:, [0, 2, 1]] * [1., -1., 1.]) @ frame(rule["axis"], rule["front"])
    need((idx >= 0).all() and np.max(np.linalg.norm(mapped - mapped[idx[origin]], axis=1)) < .00005,
         rule["id"] + " 단면의 원래 점이 빠지거나 분할점이 벌어졌습니다.")
    out = []
    for ring in rule["rings"]:
        need(max(ring) < len(idx), rule["id"] + " 단면 번호가 본체 범위를 벗어났습니다.")
        p = 1000 * mapped[idx[ring]]
        widths = np.ptp(p[:, :2], axis=0)
        diagonal = np.ptp(p[:, :2] @ np.array([[1., 1.], [1., -1.]]) / np.sqrt(2.), axis=0)
        out.append(dict(center_mm=p.mean(0).tolist(), widths_mm=widths.tolist(), diagonal_mm=diagonal.tolist(),
                        axial_span_mm=float(np.ptp(p[:, 2]))))
    return out


def protect(points, moved, origin, rule):
    ids = rule["vertices"]
    need(min(ids) >= 0 and set(ids) <= set(origin.tolist()), "보호점이 원본에 없습니다. " + rule["id"])
    mask = np.flatnonzero(np.isin(origin, ids))
    delta = np.linalg.norm(moved[mask] - points[mask], axis=1) * 1000
    worst = int(delta.argmax())
    return dict(id=rule["id"], part=rule["part"], count=len(ids), split_count=len(mask),
                worst=int(origin[mask[worst]]), max_mm=float(delta[worst]), limit_mm=rule["max_mm"],
                passed=bool(delta[worst] <= rule["max_mm"] + 1e-6))


def evaluate(out, glb, params, views):
    form = params["form"]
    body = form["body"]
    summary = dict(mode=body["mode"] if "base" in views["states"] else "single",
                   reason=body["reason"], protected=[], bands={}, support={}, keys=[], passed=True)
    rules = list(form["protected"])
    if "auto_face" in params:
        rules.append(params["auto_face"])
    cache = {}

    def get(name, mode):
        if (name, mode) not in cache:
            cache[name, mode] = samples(glb, name, body["weights"] if mode == "body" else {})
        return cache[name, mode]

    with np.load(safe(out, "mapping.npz", file=True), allow_pickle=False) as mapping:
        from .lips import check_glb
        lines = {}
        summary["closures"] = check_glb(glb, form, views, mapping, lines)
        summary["passed"] = all(q["passed"] for q in summary["closures"])
        if "refinement" in form:
            from . import movement
            result = movement.evaluate(glb, params, views, mapping, lines, get)
            if form["refinement"]["oral"]:
                from .isolation import measure
                result["isolation"] = measure(out, views, params["config"]["cheek"])
            summary["refinement"] = result
            summary["passed"] &= result["passed"]
        for rule in form["bands"]:
            name = rule["part"]
            states = ["worn"]
            if "body" in views["states"] and name in views["states"]["body"]:
                states.append("body")
            summary["bands"][rule["id"]] = {
                mode: bands(get(name, mode), mapping[name + "__vertex"], rule) for mode in states
            }
        if body["mode"] != "morph":
            return summary
        for name, settings in body["weights"].items():
            original = get(name, "worn")
            for key, value in settings.items():
                positions = samples(glb, name, {name: {key: value}})
                shift = float(1000 * np.linalg.norm(positions - original, axis=1).max())
                # 모든 부속에 같은 이름이 있어도 일부 부품에는 변위가 없는 키가 있다.
                summary["keys"].append(dict(part=name, key=key, weight=value, max_mm=shift,
                                            effective=shift > 1e-6))
                for rule in rules:
                    if rule["part"] == name:
                        check = protect(original, positions, mapping[name + "__vertex"], rule)
                        summary["protected"].append(dict(state="key/" + key, **check))
        need(any(np.max(abs(get(k, "worn") - get(k, "body"))) > 1e-9 for k in body["weights"]),
             "소체 키가 비어 있거나 서로 상쇄되어 실제 몸체 변화가 없습니다.")
        for rule in rules:
            part = rule["part"]
            need(part in views["states"]["body"], "보호 부위가 실제 소체에 없습니다. " + part)
            check = protect(get(part, "worn"), get(part, "body"), mapping[part + "__vertex"], rule)
            summary["protected"].append(dict(state="body", **check))
        summary["passed"] &= all(v["passed"] for v in summary["protected"])
    if body["supports"]:
        low = {name: float(get(name, "body")[:, 1].min()) for name in body["supports"]}
        worn = params["config"]["grounding"]
        plane = worn["plane_m"] if worn else min(float(get(k, "worn")[:, 1].min()) for k in views["states"]["worn"])
        shift = plane - min(low.values())
        summary["support"] = dict(plane_m=plane, lift_mm=shift * 1000,
                                  gaps_mm={k: (v + shift - plane) * 1000 for k, v in low.items()})
        if worn:
            summary["passed"] &= all(abs(y) <= worn["tolerance_mm"] + 1e-6
                                     for y in summary["support"]["gaps_mm"].values())
    return summary


def face_guard(folder, plan):
    if not plan["candidates"]["face"] or plan["form"]["body"]["mode"] != "morph":
        return None
    from ..candidates.registry import registry, record
    d, req, _ = record(folder, registry(folder, plan, "head"))
    with np.load(safe(d, "surfaces.npz", file=True), allow_pickle=False) as source:
        ids = np.flatnonzero(source["focus"]).tolist()
    return dict(id="selected_face", part=req["object"], vertices=ids, max_mm=0.)
