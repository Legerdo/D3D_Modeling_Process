"""한 인계본, 한 중립 자세와 공통 배율로 소체·착장과 얼굴·목을 대조한다."""

from collections import defaultdict
import math
import re

import numpy as np

from ..base import need, digest, safe, sha, write
from . import runtime
from .contract import ANGLES, FACE, selection
from .sections import to_gl


def camera(plan, cfg, asset):
    low, high = np.array(asset["bounds_m"])
    center = ((low + high) / 2).tolist()
    span = float(np.linalg.norm(high - low) * 1.05)
    need(span > 1e-6, "인계본이 너무 작거나 비어 있습니다.")
    full = (center, span)
    if cfg["face"]:
        face = (to_gl(cfg["face"]["center_m"]), cfg["face"]["span_m"])
    else:
        view = next(
            (v for v in plan["views"] if v.get("level") == "head" and v["direction"] == "front"), None
        )
        if view:
            target = view["camera"]
            face = (to_gl(target["target_m"]), target["span_m"] * 1.14)
        elif plan["kind"] == "character":
            # 기준점이 없는 카메라를 원화 측정값으로 사용하지 않는다.
            h = high[1] - low[1]
            face = ([center[0], float(high[1] - 0.112 * h), center[2]], float(0.35 * h))
        else:
            face = None
    return full, face


def semantic(key):
    s = re.sub("[^a-z0-9]", "", key.lower())
    return {
        "smile": "smile",
        "mouthsmile": "smile",
        "jawopen": "open",
        "mouthopen": "open",
        "blinkl": "blink",
        "blinkr": "blink",
        "blink": "blink",
        "eyeblinkleft": "blink",
        "eyeblinkright": "blink",
    }.get(s)


def expressions(glb):
    groups = defaultdict(dict)
    for pieces in glb.parts.values():
        p = pieces[0]
        for idx, key in enumerate(p.targets):
            group = semantic(key)
            if group:
                groups[group].setdefault(str(p.node), list(p.weights))[idx] = 1.0
    return groups


def shots(plan, cfg, asset, glb, framing=None):
    states, _ = selection(plan, cfg)
    full, face = camera(plan, cfg, asset)
    if framing:
        full = framing["orbit"]
        if face and "face" in framing:
            face = framing["face"]
    result = []

    def add(code, category, state, yaw, view=full, channel="pbr", elevation=0, **extra):
        ids = sorted(asset["parts"][k]["node"] for k in states[state])
        result.append(
            dict(
                id=code,
                category=category,
                state=state,
                yaw=yaw,
                elevation=elevation,
                span_m=view[1],
                center=view[0],
                channel=channel,
                nodes=ids,
                distance_m=None,
                vfov=35,
                ibl_rotation=90 - yaw,
            )
            | extra
        )

    for angle in ANGLES:
        for state in states:
            add(f"{state}_{angle:03d}", "orbit", state, angle)
    faceview = face or full
    if face:
        for angle in FACE:
            for state in states:
                add(f"face_{state}_{angle:03d}", "face", state, angle, faceview)
    for view in cfg["extra"]:
        add("slant_" + view["id"], "extra", "worn", view["yaw"], elevation=view["elevation"])
    if cfg["perspective"]:
        lens = cfg["perspective"]
        for idx, a in enumerate([0, lens["side"]]):
            add(
                f"persp_{idx}",
                "extra",
                "worn",
                a,
                faceview,
                distance_m=lens["distance_m"],
                vfov=lens["vfov_deg"],
            )
    channels = ["baseColor", "normal", "geometry"]
    channels.extend(k for k in asset["features"] if k != "texture")
    for channel in channels:
        for a in (0, 45):
            add(f"{channel}_{a}", "materials", "worn", a, faceview, channel)
    if "texture" in asset["features"]:
        add("mipmap_far", "materials", "worn", 45, (full[0], full[1] * 3.0))
    groups = expressions(glb)

    def blend(group, weight):
        return {
            i: [
                a * (1 - weight) + b * weight
                for a, b in zip(glb.parts[glb.by_node[int(i)]][0].weights, v, strict=True)
            ]
            for i, v in group.items()
        }

    for key, group in groups.items():
        for value in (0.5, 1.0):
            for channel in ("pbr", "geometry"):
                add(
                    f"{key}_{int(value * 100)}_{channel}",
                    "expression",
                    "worn",
                    45,
                    faceview,
                    channel,
                    weights=blend(group, value),
                )
    if {"smile", "open"} <= groups.keys():
        mixture = blend(groups["smile"], 0.5)
        for idx, values in blend(groups["open"], 0.5).items():
            if idx not in mixture:
                mixture[idx] = values
            else:
                base = glb.parts[glb.by_node[int(idx)]][0].weights
                mixture[idx] = [a + b - c for a, b, c in zip(mixture[idx], values, base, strict=True)]
        add("mixed", "expression", "worn", 45, faceview, weights=mixture)
    if groups:
        add("return", "expression", "worn", 45, faceview)
    for i, clip in enumerate(glb.doc.get("animations", [])):
        times = [glb.array(s["input"]) for s in clip["samplers"]]
        t0 = min(float(v.min()) for v in times)
        t1 = max(float(v.max()) for v in times)
        for j, f in enumerate([0.0, 0.5, 1.0]):
            add(f"clip_{i}_{j}", "motion", "worn", 45, animation=i, seconds=t0 + (t1 - t0) * f)
    need(len(set(x["id"] for x in result)) == len(result), "촬영 이름 충돌")
    return states, result


def check_pixels(file, size):
    from PIL import Image

    with Image.open(file) as im:
        need(im.size == (size, size), "외부 촬영 크기 불일치")
        rgb = np.asarray(im.convert("RGB"))
    different = np.any(rgb != rgb[0, 0], axis=2)
    return dict(
        corner_rgb=rgb[0, 0].tolist(),
        nonuniform_pixels=int(different.sum()),
        empty=not different.any(),
        edge=bool(
            different[0].any() or different[-1].any() or different[:, 0].any() or different[:, -1].any()
        ),
    )


def capture(out, plan, cfg, asset, glb, framing=None):
    states, items = shots(plan, cfg, asset, glb, framing)
    dest = safe(out, "images")
    dest.mkdir()
    info = runtime.invoke(
        dict(
            action="capture",
            verify_accessors=list(asset["decoded"]),
            asset=str(glb.path.resolve()),
            hash=glb.sha,
            dest=str(dest),
            size=cfg["size"],
            shots=items,
        ),
        timeout=660,
    )
    need(glb.sha == sha(glb.path), "촬영 도중 GLB 변경")
    write(out / "environment.json", info["environment"])
    write(out / "validator.json", info["validation"])
    frames = info["frames"]
    need(not info["validation"]["issues"]["numErrors"], "glTF Validator 오류. validator.json 확인")
    mismatches = [i for i, v in asset["decoded"].items() if info.get("decoded", {}).get(i) != v]
    need(
        info.get("decoded") == asset["decoded"],
        f"외부 로더의 희소·교차 배열 복원 결과가 다릅니다. {mismatches}",
    )
    need(len(items) == len(frames), "촬영 수 불일치")
    for item, frame in zip(items, frames, strict=True):
        need(
            item["id"] == frame["id"]
            and item["nodes"] == frame["visible"]
            and item["ibl_rotation"] == frame["ibl_rotation"],
            "방향 또는 표시 부품·조명 불일치",
        )
        file = safe(dest, item["id"] + ".png", file=True)
        need(sha(file) == frame["sha256"], "외부 렌더 파일 손상")
        item.update(frame)
        item.update(check_pixels(file, cfg["size"]))
    backgrounds = {tuple(q["corner_rgb"]) for q in items if q["category"] == "orbit" and not q["edge"]}
    need(len(backgrounds) <= 1, "같은 회전의 첫 화면과 다음 화면의 배경이 다릅니다.")
    evidence = dict(
        asset=glb.sha,
        decoded=info["decoded"],
        environment=info["environment_id"],
        size=cfg["size"],
        framing=framing,
        states=states,
        shots=items,
        warnings=info["warnings"],
    )
    write(out / "views.json", evidence)
    return evidence


def validate(out, plan, cfg, asset, glb, env, views, framing=None):
    need(
        digest(env) == views["environment"] and views["asset"] == glb.sha and views["size"] == cfg["size"],
        "촬영 환경·GLB·크기 변경",
    )
    need(views.get("framing") == framing, "외부 기준 카메라 변경")
    need(views.get("decoded") == asset["decoded"], "희소·교차 배열의 재생 기록 불일치")
    states, expected = shots(plan, cfg, asset, glb, framing)
    need(views["states"] == states and len(views["shots"]) == len(expected), "외관 방향·상태 누락")
    files = []
    orbit = {}
    for target, row in zip(expected, views["shots"], strict=True):
        need(
            all(row.get(k) == v for k, v in target.items()) and row["visible"] == target["nodes"],
            "카메라·표시 부품·표정·시점 불일치 " + target["id"],
        )
        f = safe(out, "images/" + target["id"] + ".png", file=True)
        need(sha(f) == row["sha256"], "외관 촬영 교체 " + f.name)
        if row["category"] == "orbit":
            need(
                all(row[k] == v for k, v in check_pixels(f, cfg["size"]).items()),
                "회전 촬영 픽셀 기록 변경 " + f.name,
            )
        files.append(f)
        pose = (row["view"], row["projection"])
        for x in pose:
            need(len(x) == 16 and np.isfinite(x).all(), "카메라 행렬 누락")
        mv = np.array(row["view"]).reshape(4, 4).T
        a, b = map(math.radians, [row["yaw"], row["elevation"]])
        look = [math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)]
        need(np.allclose(mv[2, :3], look, atol=2e-5), "실제 촬영 방위 불일치")
        depth = row["distance_m"] or 4 * row["span_m"]
        need(np.allclose(mv @ [*row["center"], 1], [0, 0, -depth, 1], atol=2e-5), "실제 촬영 중심 변경")
        focal = 1 / math.tan(math.radians(row["vfov"]) / 2) if row["distance_m"] else 2 / row["span_m"]
        need(
            np.allclose([row["projection"][0], row["projection"][5]], focal, rtol=1.0e-5),
            "실제 촬영 배율 변경",
        )
        if row["category"] in ("orbit", "face"):
            key = (row["category"], row["yaw"])
            need(orbit.setdefault(key, pose) == pose, "소체·착장 촬영 조건 불일치")
    need(set(files) == set((out / "images").iterdir()), "촬영 파일 목록 불일치")
    return files
