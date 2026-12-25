"""인계 파일에서 실측한 표정별 영향, 골격 기준, 상체·손발 단면. 부품의 원래 점을 유지한다."""

import numpy as np

from ..base import need, safe, finite
from .contours import measure


def pivots(glb, rules):
    if not rules:
        return []
    joints = {i for node in glb.matrices if "skin" in glb.nodes[node]
              for i in glb.doc["skins"][glb.nodes[node]["skin"]]["joints"]}
    result = []
    for spec in rules:
        ids = [i for i in joints if glb.nodes[i].get("name") == spec["bone"]]
        need(len(ids) == 1, "인계본의 스킨 관절이 없거나 둘 이상입니다. " + spec["bone"])
        point = glb.matrices[ids[0]][:3, 3][[0, 2, 1]] * [1., -1., 1.]
        dist = float(np.linalg.norm(point - spec["origin_m"]) * 1000)
        result.append(dict(id=spec["id"], bone=spec["bone"], origin_m=point.tolist(), error_mm=dist,
                           limit_mm=spec["max_mm"], passed=dist <= spec["max_mm"] + 1.e-6))
    return result


def ring_shape(points, bands):
    """복합 가동 전후의 반경과 중심선 길이. 강체 회전은 단면 수축으로 세지 않는다."""
    out = {}
    for band in bands:
        xyz = points[band["part"]]
        centers, sizes = [], []
        for ring in band["rings"]:
            need(max(ring) < len(xyz), "단면에 없는 원래 점 " + band["id"])
            p = xyz[ring].astype(float) * 1000
            center = p.mean(axis=0)
            centers.append(center)
            sizes.append(float(np.sqrt(np.mean(np.sum((p-center)**2, axis=1)))))
        out[band["id"]] = dict(radius_mm=sizes, axis_mm=np.linalg.norm(np.diff(centers, axis=0), axis=1).tolist())
    return out


def verify_rings(values, bands):
    need(isinstance(values, dict) and set(values) == {r["id"] for r in bands}, "가동 중 단면 기록 누락")
    for band in bands:
        row = values[band["id"]]
        n = len(band["rings"])
        need(set(row) == {"radius_mm", "axis_mm"} and len(row["radius_mm"]) == n
             and len(row["axis_mm"]) == n-1 and all(finite(v) and v >= 0
             for v in row["radius_mm"] + row["axis_mm"]), "가동 중 고리 수·반경·중심 거리 불일치")


def head_sites(folder, plan):
    if not plan["candidates"]["face"]:
        return None
    from ..candidates.registry import registry, record
    d, req, _ = record(folder, registry(folder, plan, "head"))
    if not req.get("guide"):
        return None
    with np.load(safe(d, "surfaces.npz", file=True), allow_pickle=False) as archive:
        return dict(part=req["object"], mask=np.flatnonzero(archive["mask"]).tolist(),
                    line=req["settings"].get("contact_line", []))


def head_profile(glb, params, mapping, lines):
    guide = params.get("config", {}).get("cheek")
    if not guide:
        return {"unavailable": "얼굴의 공통 기준 미지정"}
    part = guide["part"]
    points, tri = glb.surface(part)
    xyz = points[:, [0, 2, 1]] * [1., -1., 1.]
    area = params.get("head_sites")
    if area:
        need(area["part"] == part, "얼굴 후보와 인계 측정 부품 불일치")
        source = mapping[part + "__vertex"]
        mask = np.isin(source, area["mask"])
        tri = tri[mask[tri].all(axis=1)]
        if not lines and area["line"]:
            ids, first = np.unique(source, return_index=True)
            need(np.array_equal(ids, np.arange(len(ids))) and max(area["line"]) < len(ids), "입선 원본 대응 누락")
            lines = {"contact_line": xyz[first[area["line"]]]}
    return measure(xyz, tri, guide, lines)


def _movement(glb, name, row, origin, spec, base):
    from .states import samples
    first = glb.parts[name][0]
    active = row["actual_weights"].get(str(first.node), [])
    need(len(active) == len(first.targets) and len(origin) == len(base), "영역 검사의 모프·점 수 오류")
    posed = samples(glb, name, {name: dict(zip(first.targets, active, strict=True))})
    ids = spec["vertices"]
    picked = np.flatnonzero(np.isin(origin, ids))
    need(len(np.unique(origin[picked])) == len(ids), "가동 영역의 원래 점 누락 " + spec["id"])
    # 분할된 사본 가운데 한 점의 누출도 최대 이동에서 빠지지 않게 한다.
    delta = (posed[picked] - base[picked]) * 1000
    distance = np.linalg.norm(delta, axis=1)
    k = int(distance.argmax())
    return dict(shot=row["id"], max_mm=float(distance[k]), worst=int(origin[picked[k]]),
                median_mm=float(np.median(distance)), up_mm=float(np.median(delta[:, 1])),
                forward_mm=float(np.median(delta[:, 2])))


def evaluate(glb, params, views, mapping, lines, get):
    config = params["form"]["refinement"]
    output = dict(regions=[], pivots=pivots(glb, config["pivots"]), contours=head_profile(glb, params, mapping, lines))
    if not config["regions"]:
        output["passed"] = all(row["passed"] for row in output["pivots"])
        return output
    shots = {s["id"]: s for s in views["shots"]}
    for spec in config["regions"]:
        action, name = spec["action"], spec["part"]
        if action == "body":
            keys = ["body_000"]
        else:
            keys = [f"{action}_{q}_pbr" for q in ((12, 50, 100) if action == "open" else (50, 100))]
            keys.append("return")
        need(all(k in shots for k in keys), "지정 영역의 실제 가동 표본 없음 " + spec["id"])
        rule = dict(id=spec["id"], part=name, action=action, samples=[], passed=True)
        for tag in keys:
            rec = shots[tag]
            need(glb.parts[name][0].node in rec["visible"], name + " 관찰 영역이 화면에서 제외됐습니다.")
            val = _movement(glb, name, rec, mapping[name + "__vertex"], spec, get(name, "worn"))
            end = tag in ("body_000", action + "_100_pbr")
            lo = spec["min_mm"] if end else 0.
            hi = .001 if tag == "return" else spec["max_mm"]
            val["passed"] = val["max_mm"] + 1.e-6 >= lo and (hi is None or val["max_mm"] <= hi + 1.e-6)
            rule["passed"] &= val["passed"]
            rule["samples"].append(val)
        output["regions"].append(rule)
    output["passed"] = all(row["passed"] for row in output["regions"] + output["pivots"])
    return output
