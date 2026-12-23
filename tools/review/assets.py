"""원본과 검증 대상의 연결을 확인한다. 진단은 인계 승인이나 외부 실행을 수행하지 않는다."""

from pathlib import Path
import numpy as np

from scripts.appearance.glb import GLB
from scripts.base import job, need, read, safe, sha


def delivery(arg):
    folder = job(arg)
    meta = read(folder, "delivery.json")
    plan = read(folder, "plan.json")
    capture = safe(folder, meta["exchange"]).parent
    filename = plan["name"] + ".glb"
    file = safe(folder, filename, file=True)
    expected = meta["files"][filename]
    need(
        sha(file) == expected == sha(safe(capture, "exchange/asset.glb", file=True)), "인계 GLB와 검토본 불일치"
    )
    need(
        sha(safe(folder, "plan.json", file=True)) == read(folder, "review_lock.json")["inputs"]["plan.json"],
        "잠근 계획 변경",
    )
    return folder, plan, capture, file


def asset_file(arg):
    path = Path(arg)
    if path.suffix.lower() == ".glb" and path.is_file():
        return path.resolve(strict=True)
    return delivery(arg)[3]


def summary(path):
    g = GLB(path)
    return dict(
        sha256=g.sha,
        bytes=g.path.stat().st_size,
        parts=len(g.parts),
        meshes={
            k: dict(
                vertices=sum(len(s.xyz) for s in parts),
                triangles=sum(len(s.triangles) for s in parts),
                morphs=list(parts[0].targets),
            )
            for k, parts in g.parts.items()
        },
        triangles=sum(len(t.triangles) for v in g.parts.values() for t in v),
        animations=[a.get("name", "") for a in g.doc.get("animations", [])],
        skins=len(g.doc.get("skins", [])),
        has_normals=all(s.normals is not None for v in g.parts.values() for s in v),
    )


def model_points(asset, part):
    need(part in asset.parts, "없는 GLB 부품 " + part)
    p, triangles = asset.surface(part)
    return p[:, [0, 2, 1]] * np.array([1.0, -1.0, 1.0]), triangles
