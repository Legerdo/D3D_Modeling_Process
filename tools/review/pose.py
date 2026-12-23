"""독립 GLB의 모프와 관절, 애니메이션 시점을 같은 좌표계에서 표본화한다."""

import itertools
import math
import numpy as np
from scripts.base import finite, need, nonempty, token, vector
from scripts.appearance import motion


def series(table):
    """명시한 회전축과 모프만 직교 조합한다. 임의의 뼈·한계값을 추정하지 않는다."""
    if isinstance(table, list):
        need(table and all(isinstance(t, dict) for t in table), "자세 배열 오류")
        return table
    need(isinstance(table, dict) and table and set(table) <= {"turns", "morphs"}, "가동 조합표 오류")
    turns, morphs = table.get("turns", []), table.get("morphs", [])
    need(isinstance(turns, list) and isinstance(morphs, list) and (turns or morphs), "조합 축을 지정하세요.")
    axes = []
    for q in turns:
        need(isinstance(q, dict) and set(q) == {"node", "axis", "degrees"}, "회전 조합표 오류")
        axes.append(q["degrees"])
    seen = set()
    for q in morphs:
        need(isinstance(q, dict) and set(q) == {"part", "key", "weights"}, "모프 조합표 오류")
        key = (nonempty(q["part"], "부품"), nonempty(q["key"], "모프"))
        need(key not in seen, "한 부품에 같은 모프가 중복됐습니다.")
        seen.add(key)
        axes.append(q["weights"])
    need(
        all(isinstance(x, list) and x and all(finite(v) for v in x) and len(set(x)) == len(x) for x in axes),
        "각 축에 중복 없는 수치 배열이 필요합니다.",
    )
    need(math.prod(map(len, axes)) <= 4096, "한 번에 4096개 이하로 가동 조합표를 나누세요.")
    rows = []
    for n, values in enumerate(itertools.product(*axes), 1):
        moves = [dict(q, degrees=value) for q, value in zip(turns, values[: len(turns)], strict=True)]
        weights = {}
        for q, v in zip(morphs, values[len(turns) :], strict=True):
            weights.setdefault(q["part"], {})[q["key"]] = v
        rows.append(dict(id=f"sample_{n:04d}", turns=moves, morphs=weights))
    return rows


def _turn(asset, matrices, name, axis, angle):
    indices = [i for i in matrices if asset.nodes[i].get("name") == name]
    need(len(indices) == 1, "회전할 노드가 없거나 모호합니다. " + name)
    index = indices[0]
    axis = np.asarray(vector(axis, 3, "회전축"), float)
    norm = np.linalg.norm(axis)
    need(np.isfinite(norm) and norm > 1e-9 and finite(angle), "회전축 또는 각도 오류")
    x, y, z = axis / norm
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    a = math.radians(angle)
    rot = np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * (k @ k)
    pivot = matrices[index][:3, 3]
    change = np.eye(4)
    change[:3, :3] = rot
    change[:3, 3] = pivot - rot @ pivot
    pending = [index]
    while pending:
        node = pending.pop()
        matrices[node] = change @ matrices[node]
        pending.extend(asset.nodes[node].get("children", []))


def pose(asset, row):
    need(
        isinstance(row, dict) and set(row) <= {"id", "animation", "seconds", "turns", "morphs"},
        "자세 설정 항목 오류",
    )
    token(row["id"], "자세")
    if "animation" in row or "seconds" in row:
        need(
            set(row) == {"id", "animation", "seconds"}
            and type(row["animation"]) is int
            and 0 <= row["animation"] < len(asset.doc.get("animations", []))
            and finite(row["seconds"]),
            "클립은 번호와 초만 지정하세요.",
        )
        clip = asset.doc["animations"][row["animation"]]
        keys = [asset.array(s["input"]).ravel() for s in clip["samplers"]]
        need(
            keys and min(float(k.min()) for k in keys) <= row["seconds"] <= max(float(k.max()) for k in keys),
            "애니메이션 범위 밖의 시점입니다.",
        )
        return motion.state(asset, row)
    matrices, weights = motion.state(asset, {})
    matrices = matrices.copy()
    turns = row.get("turns", [])
    need(isinstance(turns, list), "회전 목록이 필요합니다.")
    for item in turns:
        need(isinstance(item, dict) and set(item) == {"node", "axis", "degrees"}, "회전 항목 오류")
        _turn(asset, matrices, nonempty(item["node"], "노드"), item["axis"], item["degrees"])
    morphs = row.get("morphs", {})
    need(isinstance(morphs, dict), "모프 설정 오류")
    for part, changes in morphs.items():
        need(part in asset.parts and isinstance(changes, dict) and changes, "모프 부품을 확인하세요. " + part)
        node = asset.parts[part][0]
        keys = list(node.targets)
        for key, value in changes.items():
            need(key in keys and finite(value) and 0 <= value <= 1, "모프 이름이나 계수 오류 " + key)
            weights[str(node.node)][keys.index(key)] = value
    return matrices, weights


def mesh(asset, part, state):
    matrices, weights = state
    need(part in asset.parts, "검사할 부품이 없습니다. " + part)
    positions, faces = [], []
    start = 0
    for piece in asset.parts[part]:
        mat = asset.transform_for(piece.node, matrices)
        morph = dict(zip(piece.targets, weights.get(str(piece.node), []), strict=True))
        points, _ = asset.sample(piece, morph, matrices=mat, normals=False)
        positions.append(points)
        faces.append(piece.triangles.astype("i8") + start)
        start += len(points)
    return np.concatenate(positions), np.concatenate(faces)
