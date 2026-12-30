"""공용 진단 전용 백그라운드 Blender. 사용자 장면, 원본, 인계본을 저장하지 않는다."""

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np
from scripts.base import need, sha, names
from scripts.appearance.glb import GLB
from scripts.appearance import probe, shape, contract
from scripts.bases.tune import contacts
from tools.review.pose import pose, mesh


def cage(config):
    native = Path(config["blend"])
    glb = GLB(config["glb"])
    part = config["part"]
    need(part in glb.parts, "원본과 대조할 GLB 부품이 없습니다.")
    objects, _ = probe.reset("native", native)
    obj = probe.find(objects, part)
    item = probe.combine(glb, part)
    mapping, _, stats = probe.mapping(
        obj, item, "native", config["aliases"], glb.doc["asset"].get("generator", "")
    )
    m = obj.data
    edges = probe.data(m.edges, "vertices", 2, np.int32)
    counts = [len(f.vertices) for f in m.polygons]
    actual = probe.convert(probe.coords(obj, bpy.context.evaluated_depsgraph_get()))
    exported, _ = glb.surface(part)
    need(len(actual) == len(mapping.first), "수정자가 원본의 정점 수를 바꿨습니다.")
    world_delta = np.linalg.norm(actual - mapping.remap(exported), axis=1)
    report = dict(
        sha256=glb.sha,
        blend_sha256=sha(native),
        part=part,
        edges=len(edges),
        faces=len(counts),
        quads=counts.count(4),
        source_map=stats,
        world_delta_max_mm=float(world_delta.max() * 1000),
        split_spread_mm=mapping.spread(exported),
    )
    if config["include_map"]:
        # 면 분할로 추가된 삼각 대각선을 제외하고 편집본의 모서리만 기록한다.
        report["map"] = dict(
            source_to_glb=mapping.first.tolist(),
            glb_to_source=mapping.origin.tolist(),
            edges=edges.tolist(),
            face_sizes=counts,
            corners=probe.data(m.loops, "vertex_index", 1, np.int32).ravel().tolist(),
            primitive_counts=[len(p.xyz) for p in glb.parts[part]],
        )
    return report


def _signed(points, tree):
    s = []
    for pt in np.unique(points.reshape(-1, 3), axis=0):
        at, normal, idx, dist = tree.find_nearest(Vector(pt))
        need(idx is not None, "가장 가까운 면을 찾을 수 없습니다.")
        s.append(float((Vector(pt) - at).dot(normal)) * 1000)
    return dict(min_mm=min(s), max_mm=max(s), points=len(s))


def contact(config):
    asset = GLB(config["glb"])
    left, right = config["parts"]
    need(left != right, "서로 다른 부품 두 개가 필요합니다.")
    rows = config["poses"]
    need(
        isinstance(rows, list) and rows and all(isinstance(t, dict) for t in rows),
        "검사할 자세 목록이 없습니다.",
    )
    names([t["id"] for t in rows], "검사 자세", 1)
    report = []
    for row in rows:
        state = pose(asset, row)
        a, af = mesh(asset, left, state)
        b, bf = mesh(asset, right, state)
        ta = BVHTree.FromPolygons(a, af, all_triangles=True)
        tb = BVHTree.FromPolygons(b, bf, all_triangles=True)
        pairs = sorted(ta.overlap(tb))
        item = dict(id=row["id"], pose=row, triangle_pairs=len(pairs))
        if pairs:
            i, j = np.asarray(pairs, dtype=int).T
            # 부호는 상대 면의 법선 기준이다. 열린 면에 대해 내부·외부를 단정하지 않는다.
            item.update(
                example=pairs[0], left_to_right=_signed(a[af[i]], tb), right_to_left=_signed(b[bf[j]], ta)
            )
        report.append(item)
    return dict(sha256=asset.sha, parts=[left, right], sampled=len(rows), hits=report, diagnostic_only=True)


def transition(config):
    from scripts.base import ROOT
    from scripts.bases.library import catalog

    models = {m["id"]: m for m in catalog()}
    key = config["base"]
    need(
        key in models and models[key]["topology"] == shape.catalog()["topology"], "hm08 기준 소체가 필요합니다."
    )
    obj, rig = probe.reset("native", ROOT / "bases" / key / "base.blend")
    ob = obj["Base"]
    cfg = contract.defaults()
    cfg["style"] = config["style"]
    cfg["fit"]["strength"] = config["strength"]
    shape.validate(cfg)
    p = probe.data(ob.data.vertices, "co", 3)
    f = np.array([poly.vertices[:] for poly in ob.data.polygons])
    raw, _ = shape.offsets(cfg, group="head")
    active = np.any(raw != 0, axis=1)
    a, b = f.ravel(), np.roll(f, 1, axis=1).ravel()
    interior = active.copy()
    for _ in range(4):
        outside = ~interior
        interior[a[outside[b]]] = False
        interior[b[outside[a]]] = False
    fit = shape.apply(ob, rig, cfg)
    q = probe.data(ob.data.vertices, "co", 3)
    variants = [f, np.vstack((f[:, [0, 1, 2]], f[:, [0, 2, 3]])), np.vstack((f[:, [0, 1, 3]], f[:, [1, 2, 3]]))]
    probes = {"rest": max(len(contacts(q, tri)) for tri in variants)}
    for block in ob.data.shape_keys.key_blocks[1:]:
        offset = probe.data(block.data, "co", 3) - q
        probes[block.name] = [
            max(len(contacts(q + v * offset, tri)) for tri in variants) for v in (0.25, 0.5, 0.75, 1)
        ]
    return dict(
        base=key,
        style=cfg["style"],
        fit=fit,
        protected=int((~interior).sum()),
        protected_change_mm=float(np.linalg.norm(q[~interior] - p[~interior], axis=1).max() * 1000),
        nonadjacent_intersections=probes,
        diagnostic_only=True,
    )


def gaze(config):
    from scripts.gaze.probe import measure
    glb = GLB(Path(config["glb"]))
    result = measure(glb, config["gaze"])
    if "cross" in config:
        from tools.review.gaze_cross import measure as combined
        binding = config.get("pair_map")
        if binding:
            path = Path(binding["path"])
            need(sha(path) == binding["sha256"], "진단 전 입술 정점 대응표 변경")
            with np.load(path,allow_pickle=False) as native:
                result["combined"] = combined(glb,config["gaze"],config["cross"],result,native)
            need(sha(path) == binding["sha256"], "진단 중 입술 정점 대응표 변경")
        else:
            result["combined"] = combined(glb, config["gaze"], config["cross"], result)
    return result


if __name__ == "__main__":
    need(bpy.app.background and not bpy.data.filepath, "빈 백그라운드 프로세스 전용")
    config = json.loads(sys.stdin.buffer.read().decode("utf8"))
    result = {"cage": cage, "contact": contact, "transition": transition, "gaze": gaze}[config["command"]](config)
    print(
        "D3D_RESULT=" + json.dumps(result, ensure_ascii=True, allow_nan=False, separators=(",", ":")),
        flush=True,
    )
