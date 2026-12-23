"""공식 GLB 렌더러를 재사용해 증분 모프와 지정 클립 시점을 촬영한다."""

from scripts.appearance import contract, motion, runtime, views
from scripts.appearance.glb import GLB
from scripts.base import ROOT, finite, names, need, next_folder, read, safe, sha, vector, write
from .assets import delivery
from .pose import pose


def frames(job, request):
    folder, plan, _, path = delivery(job)
    g = GLB(path)
    cfg = read(folder, "appearance.json") if plan.get("appearance") else contract.defaults()
    if plan.get("appearance"):
        need(
            read(folder, "review_lock.json")["inputs"]["appearance.json"] == sha(folder / "appearance.json"),
            "촬영 설정과 원래 잠금이 다릅니다.",
        )
    model = g.report(cfg)
    full, face = views.camera(plan, cfg, model)
    allowed = {"views", "size", "parts", "center_m", "span_m", "focus"}
    need(isinstance(request, dict) and set(request) <= allowed, "촬영 계획 형식 오류")
    size = request.get("size", 512)
    need(type(size) is int and 256 <= size <= 2048, "해상도는 256~2048입니다.")
    focus = request.get("focus", "whole")
    need(focus in ("whole", "face") and (focus != "face" or face), "등록한 얼굴 구도가 없습니다.")
    center, span = face if focus == "face" else full
    if "center_m" in request:
        x, y, z = vector(request["center_m"], 3, "촬영 중심")
        center = [x, z, -y]
    span = request.get("span_m", span)
    need(finite(span) and span > 0, "촬영 폭 오류")
    parts = request.get("parts", list(g.parts))
    need(
        isinstance(parts, list)
        and all(isinstance(p, str) for p in parts)
        and parts
        and len(parts) == len(set(parts))
        and set(parts) <= set(g.parts),
        "GLB 표시 부품 목록 오류",
    )
    nodes = sorted(g.parts[k][0].node for k in parts)
    shots = []
    rows = request["views"]
    need(isinstance(rows, list) and all(isinstance(r, dict) for r in rows), "촬영 목록 오류")
    names([s["id"] for s in rows], "촬영 ID", 1)
    for row in rows:
        key = row["id"]
        yaw, elev = vector([row["yaw"], row.get("elevation", 0)], 2, "카메라 각도")
        channel = row.get("channel", "pbr")
        need(
            channel in ("pbr", "geometry", "normal", "baseColor", "roughness", "metallic", "alpha", "tangent")
            and abs(elev) <= 90,
            "표시 채널·각도 확인",
        )
        state = {k: v for k, v in row.items() if k not in ("yaw", "channel", "elevation")}
        need("turns" not in state, "직접 회전은 contact에서 검사합니다. 촬영에는 모프나 GLB 클립을 사용하세요.")
        _, weights = pose(g, state)
        shot = dict(
            id=key,
            yaw=yaw,
            elevation=elev,
            channel=channel,
            nodes=nodes,
            center=center,
            span_m=span,
            distance_m=None,
            vfov=35,
            ibl_rotation=90 - yaw,
        )
        if "animation" in row:
            shot.update(category="motion", animation=row["animation"], seconds=row["seconds"])
        else:
            shot.update(category="expression", weights=weights)
        shots.append(shot)
    out = next_folder(safe(ROOT, "projects/_checks/frames"), "run-")
    result = runtime.invoke(
        dict(
            action="capture",
            asset=str(path),
            hash=g.sha,
            dest=str(out),
            shots=shots,
            size=size,
            verify_accessors=list(model["decoded"]),
        ),
        timeout=660,
    )
    need(
        sha(path) == g.sha
        and result["decoded"] == model["decoded"]
        and not result["validation"]["issues"]["numErrors"],
        "GLB 변경 또는 렌더러 복원 불일치",
    )
    stats = []
    for shot, frame in zip(shots, result["frames"], strict=True):
        image = safe(out, shot["id"] + ".png", file=True)
        need(
            frame["id"] == shot["id"]
            and frame["visible"] == nodes
            and frame["sha256"] == sha(image)
            and frame["ibl_rotation"] == shot["ibl_rotation"],
            "실제 촬영 구도 또는 파일이 다릅니다.",
        )
        check = motion.sample(g, shot | frame, model["bounds_by_part"])
        need(check["matched"], "렌더러와 모프·본 배치 불일치")
        pixels = views.check_pixels(image, size)
        need(not pixels["empty"], "빈 촬영입니다. " + shot["id"])
        stats.append(dict(id=shot["id"], **check, **pixels))
    write(out / "record.json", dict(asset=g.sha, plan=request, shots=shots, observed=stats, renderer=result))
    return dict(
        images=len(shots), folder=out.relative_to(ROOT).as_posix(), measurements=stats, diagnostic_only=True
    )
