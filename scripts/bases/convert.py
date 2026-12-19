"""출처가 고정된 두 CC0 자료의 형상과 리그를 읽는다. 외부 코드는 실행하지 않는다."""
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
import gzip
import json
import numpy as np

from scripts.base import need

# 원본 축 +Y 위, +Z 정면을 제작 축 +Z 위, -Y 정면으로 변환한다.
AXES = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
GROUPS = ("african", "asian", "caucasian")
EXPRESSIONS = {"Blink_L": "eye-left-closure", "Blink_R": "eye-right-closure",
               "JawOpen": "mouth-open", "Smile": "mouth-corner-puller"}


@dataclass
class Data:
    xyz: np.ndarray
    faces: np.ndarray
    uv: np.ndarray
    bones: dict
    weights: list
    deltas: dict


def mpfb(directory, profile):
    """본체 ID는 OBJ 순서 그대로 둔다. 도우미 좌표는 관절 중심 계산에만 쓴다."""
    points, tex, faces, uv = [], [], [], []
    groups = defaultdict(set)
    group = ""
    for line in (directory / "3dobjs/base.obj").read_text("utf8").splitlines():
        if line.startswith("v "):
            points.append(list(map(float, line.split()[1:])))
        elif line.startswith("vt "):
            tex.append(list(map(float, line.split()[1:3])))
        elif line.startswith("g "):
            group = line[2:]
        elif line.startswith("f "):
            row = [pair.split("/") for pair in line.split()[1:]]
            face = [int(pair[0]) - 1 for pair in row]
            groups[group].update(face)
            if group == "body":
                faces.append(face)
                uv.extend(tex[int(pair[1]) - 1] for pair in row)
    n = len(groups["body"])
    need(groups["body"] == set(range(n)), "MPFB 본체 순서 변경")
    vertices = np.array(points)

    def average(paths):
        result = np.zeros_like(vertices)
        for name in paths:
            with gzip.open(directory / "targets" / (name + ".target.gz")) as stream:
                data = np.loadtxt(stream)
            result[data[:, 0].astype(int)] += data[:, 1:]
        return result / len(paths)

    age, sexes = ("child", ("female", "male")) if profile == "child" else ("young", (profile,))
    vertices += average([f"macrodetails/{g}-{sex}-{age}" for g, sex in product(GROUPS, sexes)])
    xyz = vertices @ AXES.T / 10
    xyz[:, 2] -= xyz[:n, 2].min()

    def joint(info):
        ids = groups[info["cube_name"]] if info["strategy"] == "CUBE" else info["vertex_indices"]
        return xyz[sorted(ids)].mean(axis=0)

    def table(key):
        return json.loads((directory / f"rigs/standard/{key}.game_engine.json").read_text("utf8"))

    bones = {name: (bone["parent"], joint(bone["head"]), joint(bone["tail"]), bone["roll"])
             for name, bone in table("rig").items()}
    influences = [[] for _ in range(n)]
    for name, pairs in table("weights")["weights"].items():
        for i, value in pairs:
            if i < n and value > 0:
                influences[i].append((name, value))
    deltas = {name: average([f"expression/units/{g}/{key}" for g in GROUPS])[:n] @ AXES.T / 10
              for name, key in EXPRESSIONS.items()}
    return Data(xyz[:n].copy(), np.array(faces), np.array(uv), bones, influences, deltas)


def quaternius(directory, profile):
    """Standard의 두 FullBody 파일 전용이다. UV 경계는 모서리별 UV로 남긴다."""
    stem = directory / ("Superhero_" + profile.capitalize() + "_FullBody")
    gltf = json.loads(stem.with_suffix(".gltf").read_text("utf8"))
    blob = stem.with_suffix(".bin").read_bytes()

    def array(index):
        accessor = gltf["accessors"][index]
        view = gltf["bufferViews"][accessor["bufferView"]]
        need("byteStride" not in view and view["buffer"] == 0, "예상하지 못한 glTF 버퍼")
        dtype = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[accessor["componentType"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[accessor["type"]]
        offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        return np.frombuffer(blob, dtype=dtype, offset=offset,
                             count=accessor["count"] * n).reshape(-1, n)

    skin = gltf["skins"][0]
    names = {i: gltf["nodes"][i]["name"] for i in skin["joints"]}
    parents = {c: names[i] for i in names for c in gltf["nodes"][i].get("children", [])}
    # 두 파일 모두 세 번째 메시가 본체다. 안구·눈썹·이미지는 포함하지 않는다.
    mesh = gltf["meshes"][2]["primitives"][0]
    attrs = mesh["attributes"]
    positions = array(attrs["POSITION"])
    joints, weights = array(attrs["JOINTS_0"]), array(attrs["WEIGHTS_0"])
    indices = array(mesh["indices"]).ravel()
    uv = array(attrs["TEXCOORD_0"])[indices].copy()
    uv[:, 1] = 1 - uv[:, 1]
    _, first, inverse = np.unique(positions, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    need(np.array_equal(joints, joints[first[inverse]]) and np.allclose(weights, weights[first[inverse]]),
         "같은 위치에서 가중치가 달라 연결할 수 없습니다.")
    order = np.argsort(first)
    faces = np.argsort(order)[inverse[indices]].reshape(-1, 3)
    ids = first[order]
    xyz = positions[ids] @ AXES.T
    floor = xyz[:, 2].min()
    xyz[:, 2] -= floor
    influences = [[(names[skin["joints"][j]], float(value)) for j, value in zip(joints[i], weights[i])
                   if value > 0] for i in ids]
    rest = np.linalg.inv(array(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1))
    heads = rest[:, :3, 3] @ AXES.T
    heads[:, 2] -= floor
    lookup = dict(zip(names, heads))
    bones = {}
    for i, matrix, head in zip(names, rest, heads):
        direction, up = (AXES @ matrix[:3, k] for k in (1, 2))
        lengths = [np.linalg.norm(lookup[c] - head) for c in gltf["nodes"][i].get("children", [])
                   if c in lookup and np.dot(lookup[c] - head, direction) > .001]
        # 말단의 표시 길이는 스킨 변형과 무관하다. 휴식 축은 역바인드 행렬에서 복원한다.
        length = min(lengths) if lengths else {"Head": .19, "root": .1}.get(names[i], .012)
        bones[names[i]] = (parents.get(i, ""), head, head + direction * length, up)
    return Data(xyz, faces, uv, bones, influences, {})
