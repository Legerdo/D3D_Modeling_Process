"""같은 GLB에서 입 부품만 숨긴 쌍의 화소 차이. 가려진 이면과 실제 교차 판정은 포함하지 않는다."""

import numpy as np
from PIL import Image

from ..base import need, safe


def compare(a, b, background, yaw):
    need(a.shape == b.shape and a.ndim == 3 and a.shape[-1] == 3 and len(a), "입 구역의 촬영 크기 불일치")
    # 양 방향에서 얼굴 앞쪽을 향한 행의 첫 전경을 비교한다. 한쪽 전체가 사라진 행은 따로 센다.
    x, y = (np.asarray(v if yaw % 360 < 180 else v[:, ::-1], dtype=np.int16) for v in (a, b))
    p, q = (np.max(abs(v - background), axis=2) > 5 for v in (x, y))
    paired = p.any(axis=1) & q.any(axis=1)
    dx = (q.argmax(axis=1) - p.argmax(axis=1))[paired]
    return dict(changed_px=int((abs(x-y).max(axis=2) > 5).sum()), paired_rows=len(dx),
                lost_rows=int(np.logical_xor(p.any(1), q.any(1)).sum()),
                peak_px=int(np.max(abs(dx))) if len(dx) else None)


def measure(out, views, guide):
    shots = views["shots"]
    targets = [s for s in shots if s["category"] == "oral"]
    if not targets:
        return []
    lookup = {s["id"]: s for s in shots}
    backgrounds = {tuple(x["corner_rgb"]) for x in shots if x["category"] == "orbit" and not x["edge"]}
    if not guide or len(backgrounds) != 1:
        return [dict(unavailable="입 높이 또는 일정한 전신 배경을 확인할 수 없어 사진만 대조")]
    bg = np.array(next(iter(backgrounds)), dtype=np.int16)
    size = views["size"]
    rows = []
    for shot in targets:
        label, yaw = shot["state"], shot["yaw"]
        ref = lookup[f"face_{label}_{yaw:03d}"]
        need(all(shot[k] == ref[k] for k in ("view", "projection", "channel", "ibl_rotation", "actual_weights")),
             "분리 사진의 구도·표정·조명 변경")
        scale = size / shot["span_m"]
        mid = size * .5 + scale * (shot["center"][1] - guide["mouth_z_m"])
        radius = .15 * scale * (guide["eye_z_m"] - guide["mouth_z_m"])
        lo, hi = max(0, int(np.floor(mid-radius))), min(size, int(np.ceil(mid+radius)))
        if lo >= hi:
            rows.append(dict(id=shot["id"], unavailable="입 높이가 화면 밖"))
            continue
        band = []
        for item in (ref, shot):
            path = safe(out, "images/" + item["id"] + ".png", file=True)
            with Image.open(path) as image:
                band.append(np.asarray(image.crop((0, lo, size, hi)).convert("RGB")))
        rows.append(dict(id=shot["id"], baseline=ref["id"], rows=[lo,hi], **compare(*band, bg, yaw)))
    return rows
