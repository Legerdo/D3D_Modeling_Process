"""후보가 실제 목표 부위에서 다른지 확인한다. 최초 인상과 판정은 작업자가 기록한다."""

from itertools import combinations
from math import cos, radians, sin

import numpy as np

from ..base import need, nonempty, read, safe, write


def key(a, b):
    return "/".join(sorted((a, b)))


def pairs(coords):
    """같은 원래 정점의 실제 거리로 판별한다. 부호가 있는 영과 파일 서명은 구별한다."""
    joined = np.stack(list(coords.values()))
    need(joined.ndim == 3 and joined.shape[1] >= 3 and joined.shape[2] == 3 and np.isfinite(joined).all(),
         "부위 대응점이 없거나 좌표가 올바르지 않습니다.")
    span = float(np.max(np.ptp(joined[0], axis=0)))
    need(span > 0, "판독 구역 크기가 소실됐습니다.")
    tol = max(span, float(np.max(abs(joined[0])))) * np.finfo("f4").eps
    result = {}
    for a, b in combinations(coords, 2):
        diff = coords[b].astype(np.float64) - coords[a]
        distance = np.linalg.norm(diff, axis=1)
        # Blender와 실행기의 NumPy 보간 정밀도가 다르다. 같은 순위의 관측 표본을 택한다.
        rank = (95 * len(distance) + 99) // 100 - 1
        result[key(a, b)] = dict(
            distinct=bool(np.abs(diff).max() > tol),
            changed=int((np.abs(diff).max(axis=1) > tol).sum()),
            max_mm=round(float(distance.max() * 1000), 8),
            p95_mm=round(float(np.partition(distance, rank)[rank] * 1000), 8),
        )
    return result


def locations(d, req):
    with np.load(safe(d, "surfaces.npz", file=True), allow_pickle=False) as raw:
        matrix, focus, frame = raw["matrix"].astype(np.float64), raw["focus"], raw["frame"]
        need(focus.dtype == bool and focus.shape == raw["mask"].shape and not np.any(focus & ~raw["mask"]),
             "판독 영역과 기준 메시 불일치")
        world = {cid: raw[cid][focus] @ matrix[:3, :3].T + matrix[:3, 3] for cid in req["recipes"]}
    return world, frame


def image_samples(d, req, points, framing, frame):
    from PIL import Image

    local = (np.vstack(list(points.values())) - framing["center_m"]) @ frame
    scale = 384 / framing["span_m"]
    for angle, channel in ((45, "flat"), (-45, "flat"), (60, "clay"), (-60, "clay")):
        a = radians(angle)
        u = 192 + scale * (local[:, 0] * cos(a) + local[:, 1] * sin(a))
        v = 192 - scale * local[:, 2]
        x, y = max(0, int(u.min()) - 1), max(0, int(v.min()) - 1)
        w, h = min(384, int(u.max()) + 2), min(384, int(v.max()) + 2)
        need(x < w and y < h, "판독 영역이 화면 밖입니다.")
        tag = f"{channel}_{angle}"
        images = {}
        for label, cid in req["labels"].items():
            with Image.open(safe(d, f"{label}/{tag}.png", file=True)) as im:
                need(im.size == (384, 384), "단색·무조명 촬영 크기 불일치")
                rgba = np.array(im.convert("RGBA").crop((x, y, w, h)))
                rgba[rgba[:, :, 3] == 0] = 0
                images[cid] = rgba
        yield tag, [x, y, w, h], {key(i, j): int(np.any(images[i] != images[j], axis=2).sum())
                                 for i, j in combinations(points, 2)}


def measure(d, req, samples):
    points, frame = locations(d, req)
    result = dict(vertices=len(points["cand_01"]), pairs=pairs(points), bounds={}, pixels={})
    for tag, bounds, differences in image_samples(d, req, points, samples["framing"], frame):
        result["bounds"][tag] = bounds
        result["pixels"][tag] = differences
    if req.get("form_version") == 2 and req["profile"] == "face":
        from .contours import proposals
        with np.load(safe(d, "surfaces.npz", file=True), allow_pickle=False) as raw:
            result["contours"] = proposals(raw, req, samples)
    write(d / "pairs.json", result)


def check_pairs(d, req, samples):
    points, _ = locations(d, req)
    summary = read(d, "pairs.json")
    if req.get("form_version") == 2 and req["profile"] == "face":
        from .contours import proposals
        with np.load(safe(d, "surfaces.npz", file=True), allow_pickle=False) as raw:
            need(summary.get("contours") == proposals(raw, req, samples), "후보 단면과 입 옆 투영 대조 불일치")
    need(summary["vertices"] == len(points["cand_01"]) and summary["pairs"] == pairs(points),
         "저장 좌표와 후보 쌍 판정이 다릅니다.")
    need(set(summary["pixels"]) == set(summary["bounds"]) == {"flat_45", "flat_-45", "clay_60", "clay_-60"}
         and all(set(row) == set(summary["pairs"]) for row in summary["pixels"].values()),
         "부위별 사선 화면 대조 누락")
    for card in samples["cards"].values():
        need(card["focus_vertices"] == summary["vertices"], "후보마다 다른 판독 구역입니다.")


def draft(req, row, observed):
    choices = sorted(req["labels"][v] for v, ok in observed["eligible"].items() if ok)
    # 사용자가 고른 네 안일 때만 채운다. 5안 이상이면 순서로 우선순위를 만들지 않는다.
    ids = choices if len(choices) == 4 else ["", "", "", ""]
    return dict(seal=row["seal"], observation=row["observed"]["observation.json"], finalists=ids,
                pairs={key(str(i), str(j)): "" for i, j in combinations(range(1, 5), 2)})


def qualify(d, req, row, evidence, choice):
    obs = read(d, "observation.json")
    expected = draft(req, row, obs)
    need(isinstance(evidence, dict) and set(evidence) == set(expected)
         and evidence["seal"] == row["seal"] and evidence["observation"] == expected["observation"],
         "서로 다른 차수의 후보 또는 최초 관찰입니다.")
    finalists = evidence["finalists"]
    allowed = {req["labels"][label] for label, ok in obs["eligible"].items() if ok}
    cards = read(d, "samples.json")["cards"]
    need(isinstance(finalists, list) and len(finalists) == 4 and all(isinstance(s, str) for s in finalists)
         and len(set(finalists)) == 4 and set(finalists) <= allowed and choice in finalists,
         "최초 판독에서 성립한 네 안과 그중 선택한 번호가 필요합니다. 부족하면 expand 또는 hold하세요.")
    need(all(cards[cid]["valid"] for cid in finalists), "기술 검사를 통과한 네 안이 필요합니다.")
    comparisons = read(d, "pairs.json")["pairs"]
    notes = evidence["pairs"]
    need(isinstance(notes, dict) and set(notes) == set(expected["pairs"]), "여섯 쌍의 판독 근거가 필요합니다.")
    for pos, reason in notes.items():
        i, j = (int(x) - 1 for x in pos.split("/"))
        label = key(finalists[i], finalists[j])
        need(comparisons[label]["distinct"], label + " 목표 부위가 같은 선택지입니다. 다른 해석을 추가하세요.")
        need(len(nonempty(reason, label).strip()) >= 8, label + "의 입체·투영 차이를 구체적으로 적으세요.")
    need(len({s.strip() for s in notes.values()}) == 6, "서로 다른 여섯 쌍의 차이를 각각 기록하세요.")
