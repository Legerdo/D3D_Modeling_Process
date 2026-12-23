"""glTF 2.0 인계본의 실제 배열과 장면을 읽는다. 모프는 원 배열과 희소 덮어쓰기를 모두 해석한다."""

from dataclasses import dataclass
from pathlib import Path
import json
import hashlib
import struct
import numpy as np

from ..base import need, token, _unique, finite, Problem

TYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
DIMS = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4, MAT2=4, MAT3=9, MAT4=16)
SUPPORTED = frozenset(
    {
        "KHR_materials_unlit",
        "KHR_materials_specular",
        "KHR_materials_ior",
        "KHR_materials_emissive_strength",
        "KHR_texture_transform",
        "KHR_materials_clearcoat",
        "KHR_materials_sheen",
        "KHR_materials_transmission",
        "KHR_materials_volume",
        "KHR_materials_iridescence",
        "KHR_materials_anisotropy",
        "KHR_materials_dispersion",
    }
)


def integer(v, title):
    need(type(v) is int and v >= 0, title + " 정수 범위 오류")
    return v


def at(seq, index, title):
    need(integer(index, title) < len(seq), title + " 참조 범위 오류")
    return seq[index]


def bounded(x):
    need(np.isfinite(x).all(), "GLB에 유효하지 않은 좌표/계수가 있습니다.")
    return x


def unit(a):
    a = np.asarray(a, dtype=float)
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    need(np.all(n > 1e-10), "영벡터 법선")
    return a / n


def angle(a, b):
    return np.degrees(np.arccos(np.clip(np.sum(unit(a) * unit(b), axis=-1), -1.0, 1.0)))


def xform(node):
    if "matrix" in node:
        need(
            not any(k in node for k in ("rotation", "translation", "scale")),
            "노드에 행렬과 TRS가 중복됩니다.",
        )
        return bounded(np.array(node["matrix"], float).reshape(4, 4).T)
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    need(abs(x * x + y * y + z * z + w * w - 1) < 1.0e-4, "노드 회전은 단위 쿼터니언이어야 합니다.")
    m = np.eye(4)
    m[:3, :3] = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    ) * node.get("scale", [1] * 3)
    m[:3, 3] = node.get("translation", [0] * 3)
    return bounded(m)


def world(point, matrix):
    return point @ matrix[:3, :3].T + matrix[:3, 3]


def extrema(points):
    return [points.min(0).tolist(), points.max(0).tolist()]


@dataclass
class Piece:
    name: str
    node: int
    number: int
    primitive: dict
    xyz: np.ndarray
    normals: np.ndarray
    triangles: np.ndarray
    targets: dict
    weights: list
    skin: tuple | None
    transforms: np.ndarray

    def transform(self, pos, normals=None, matrices=None):
        transform = self.transforms if matrices is None else matrices
        if self.skin is None:
            transformed = world(pos, transform)
            if normals is not None:
                normals = unit(normals @ np.linalg.inv(transform[:3, :3]))
            return transformed, normals
        joints, weights, _ = self.skin
        result = np.zeros_like(pos, dtype=float)
        ns = np.zeros_like(result) if normals is not None else None
        if ns is not None:
            # 기준 렌더러처럼 각 본의 역전치로 방향을 변환한 뒤 선형 결합한다.
            normal_matrix = np.linalg.inv(transform[:, :3, :3]).transpose(0, 2, 1)
        for j, coeff in zip(joints.T, weights.T, strict=True):
            use = coeff > 0
            if not use.any():
                continue
            m = transform[j[use]]
            result[use] += coeff[use, None] * (np.einsum("ijk,ik->ij", m[:, :3, :3], pos[use]) + m[:, :3, 3])
            if ns is not None:
                ns[use] += coeff[use, None] * np.einsum("ijk,ik->ij", normal_matrix[j[use]], normals[use])
        return bounded(result), unit(ns) if ns is not None else None


class GLB:
    def __init__(self, path):
        self.path = Path(path)
        data = self.path.read_bytes()
        self.sha = hashlib.sha256(data).hexdigest()
        need(len(data) >= 28, "GLB 헤더 길이 부족")
        tag, ver, total, n, typ = struct.unpack_from("<4sIII4s", data)
        need(
            tag == b"glTF"
            and ver == 2
            and total == len(data)
            and typ == b"JSON"
            and n % 4 == 0
            and n + 28 <= total,
            "GLB 헤더 오류",
        )
        self.doc = g = json.loads(
            data[20 : n + 20].decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=lambda v: need(False, "GLB 비정상 숫자 " + v),
        )
        need(isinstance(g, dict), "GLB JSON 구조 오류")
        size, kind = struct.unpack_from("<I4s", data, n + 20)
        need(
            kind == b"BIN\0"
            and size % 4 == 0
            and n + 28 + size == total
            and len(g["buffers"]) == 1
            and 0 <= size - integer(g["buffers"][0]["byteLength"], "버퍼") <= 3,
            "GLB 내장 버퍼 오류",
        )
        need(
            not any("uri" in x for k in ("images", "buffers") for x in g.get(k, [])), "외부 의존 이미지/버퍼"
        )
        need(g["asset"]["version"] == "2.0", "glTF 2.0만 검사합니다.")
        required = set(g.get("extensionsRequired", []))
        used = set(g.get("extensionsUsed", []))
        need(required <= used, "GLB 필수 확장 선언 불일치")
        need(required <= SUPPORTED, "검사 미지원 필수 확장 " + ", ".join(sorted(required - SUPPORTED)))
        need(
            not used.intersection(
                {"EXT_mesh_gpu_instancing", "KHR_node_visibility", "KHR_animation_pointer"}
            ),
            "기본 장면과 같은 방식으로 판정할 수 없는 확장입니다. 인스턴스·표시·애니메이션 포인터 확인",
        )
        self.buf = memoryview(data)[n + 28 : n + 28 + g["buffers"][0]["byteLength"]]
        self.cache = {}
        self.decoded = {}
        self.nodes = g["nodes"]
        self.root = at(g["scenes"], g.get("scene", 0), "기본 장면")
        self.matrices = {}

        def walk(k, parent):
            row = at(self.nodes, k, "장면 노드")
            need(k not in self.matrices, "장면 순환 또는 중복 노드")
            self.matrices[k] = parent @ xform(row)
            for i in row.get("children", []):
                walk(i, self.matrices[k])

        for i in self.root["nodes"]:
            walk(i, np.eye(4))
        self.parts = {}
        self.by_node = {}
        for idx in sorted(self.matrices):
            node = self.nodes[idx]
            if "mesh" not in node:
                continue
            name = token(node.get("extras", {}).get("d3d_part", node.get("name")), "GLB 부품")
            need(name not in self.parts, "부품 ID 중복 " + name)
            self.by_node[idx] = name
            try:
                self.parts[name] = list(self.pieces(idx, name))
            except (KeyError, IndexError, ValueError, TypeError) as exc:
                raise Problem(f"GLB 부품 {name} · {exc}") from exc
            need(self.parts[name], "빈 메시 " + name)
            keys = list(self.parts[name][0].targets)
            need(
                all(list(q.targets) == keys for q in self.parts[name]),
                name + " 그리기 단위별 모프 연결 불일치",
            )
        need(self.parts, "빈 GLB 장면")

    def _array(self, obj, rows, cols, code, *, packed=False):
        view = at(self.doc["bufferViews"], obj["bufferView"], "버퍼 뷰")
        need(view["buffer"] == 0 and code in TYPES, "버퍼 형식 오류")
        dt = np.dtype(TYPES[code])
        start = integer(view.get("byteOffset", 0), "시작점")
        length = integer(view["byteLength"], "길이")
        offset = integer(obj.get("byteOffset", 0), "상대 위치")
        stride = integer(view.get("byteStride", cols * dt.itemsize), "간격")
        need(
            start + length <= len(self.buf)
            and stride >= cols * dt.itemsize
            and (not packed or "byteStride" not in view)
            and (start + offset) % dt.itemsize == 0
            and stride % dt.itemsize == 0
            and offset + stride * (rows - 1) + cols * dt.itemsize <= length,
            "배열 경계·정렬 오류",
        )
        return np.ndarray(
            (rows, cols), dtype=dt, buffer=self.buf, offset=start + offset, strides=(stride, dt.itemsize)
        )

    def array(self, index):
        a = at(self.doc["accessors"], index, "데이터 배열")
        if index in self.cache:
            return self.cache[index]
        rows = integer(a["count"], "개수")
        cols = DIMS[a["type"]]
        ct = a["componentType"]
        need(
            0 < rows <= 15000000 and ct in TYPES and type(a.get("normalized", False)) is bool,
            "외관 검사 배열 범위나 정규화 표식 오류",
        )
        need(
            not (a["type"] in ("MAT2", "MAT3") and np.dtype(TYPES[ct]).itemsize < 4),
            "소형 행렬 패딩은 검사 미지원",
        )
        if "bufferView" in a:
            data = self._array(a, rows, cols, ct)
        else:
            need("byteOffset" not in a, "원본 배열이 없는 상대 위치")
            data = np.zeros((rows, cols), dtype=TYPES[ct])
        if "sparse" in a:
            s = a["sparse"]
            n = integer(s["count"], "희소 개수")
            kind = s["indices"]["componentType"]
            need(0 < n <= rows and kind in (5121, 5123, 5125), "희소 인덱스 형식 오류")
            idx = self._array(s["indices"], n, 1, kind, packed=True).ravel()
            need(idx[-1] < rows and np.all(idx[1:] > idx[:-1]), "희소 인덱스 중복·범위 오류")
            data = data.copy()
            data[idx] = self._array(s["values"], n, cols, ct, packed=True)
        if "sparse" in a or ("bufferView" in a and "byteStride" in self.doc["bufferViews"][a["bufferView"]]):
            # 원래 정수 자료형을 유지한 채 행 사이의 간격을 없앤 값이다. 정규화는 그 뒤에 한다.
            self.decoded[str(index)] = hashlib.sha256(data.tobytes(order="C")).hexdigest()
        if a.get("normalized", False):
            need(ct in (5120, 5121, 5122, 5123), "잘못된 정규화 형식")
            data = np.maximum(data.astype(float) / np.iinfo(data.dtype).max, -1.0)
        self.cache[index] = bounded(data)
        return data

    def transform_for(self, idx, matrices):
        node = self.nodes[idx]
        if "skin" not in node:
            return matrices[idx]
        sk = at(self.doc["skins"], node["skin"], "스킨")
        jj = sk["joints"]
        need(jj and all(integer(i, "스킨 관절") in matrices for i in jj), "스킨 관절이 장면에 없습니다.")
        jm = np.stack([matrices[i] for i in jj])
        if "inverseBindMatrices" in sk:
            bind = self.array(sk["inverseBindMatrices"])
            need(bind.shape == (len(jj), 16) and bind.dtype.kind == "f", "역바인드 개수·형식 불일치")
            jm = jm @ bind.reshape(-1, 4, 4).transpose(0, 2, 1)
        return jm

    def pieces(self, idx, name):
        g = self.doc
        node = self.nodes[idx]
        m = at(g["meshes"], node["mesh"], "메시")
        mat = self.transform_for(idx, self.matrices)
        need((np.abs(np.linalg.det(mat[..., :3, :3])) > 1.0e-16).all(), name + " 행렬 축 소실")
        if "skin" in node:
            sk = at(g["skins"], node["skin"], "스킨")
            jj = sk["joints"]
            labels = [self.nodes[i]["name"] for i in jj]
            need(len(set(labels)) == len(jj), "중복 스킨 본 " + name)
        for number, pr in enumerate(m["primitives"]):
            attr = pr["attributes"]
            need(pr.get("mode", 4) == 4 and "POSITION" in attr, name + " 삼각형 자료 필요")
            point = self.array(attr["POSITION"])
            count = len(point)
            need(
                point.shape == (count, 3)
                and point.dtype.kind == "f"
                and all(len(self.array(k)) == count for k in attr.values()),
                f"그리기 단위 {number} 속성 수·형식 불일치",
            )
            info = g["accessors"][attr["POSITION"]]
            for field, actual in zip(("min", "max"), extrema(point), strict=True):
                need(
                    field in info and np.array_equal(np.array(info[field], dtype=point.dtype), actual),
                    f"그리기 단위 {number} POSITION {field} 선언과 실제 범위 불일치",
                )
            ids = self.array(pr["indices"]) if "indices" in pr else np.arange(count)
            need(
                (ids.ndim == 1 or ids.shape[1] == 1)
                and ids.dtype.kind in "iu"
                and ids.size % 3 == 0
                and ids.min() >= 0
                and ids.max() < count,
                f"그리기 단위 {number} 삼각형 인덱스 오류",
            )
            norms = self.array(attr["NORMAL"]) if "NORMAL" in attr else None
            if norms is not None:
                need(
                    norms.shape == point.shape
                    and float(abs(np.linalg.norm(norms, axis=1) - 1).max()) < 0.002,
                    name + " 유효하지 않은 법선",
                )
            if "TANGENT" in attr:
                tangent = self.array(attr["TANGENT"])
                need(
                    tangent.shape == (count, 4) and np.all(abs(tangent[:, 3]) == 1),
                    name + " 탄젠트 부호 오류",
                )
            if "material" in pr:
                at(g.get("materials", []), pr["material"], "재질")
            if "COLOR_0" in attr:
                color = self.array(attr["COLOR_0"])
                need(
                    color.shape[1] in (3, 4) and color.min() >= 0.0 and color.max() <= 1.0,
                    name + " 정점색 범위 오류",
                )
            skin = None
            if "skin" in node:
                need(
                    {k for k in attr if k.startswith(("JOINTS_", "WEIGHTS_"))} == {"JOINTS_0", "WEIGHTS_0"},
                    name + " 4개 영향 스킨 계약 위반",
                )
                bones = self.array(attr["JOINTS_0"])
                w = self.array(attr["WEIGHTS_0"])
                need(
                    bones.shape == w.shape == (count, 4)
                    and bones.dtype.kind == "u"
                    and bones.max() < len(jj),
                    name + " 스킨 인덱스 오류",
                )
                need((w >= 0).all() and abs(w.sum(axis=1) - 1.0).max() < 1e-5, name + " 가중치 합 오류")
                for k in range(1, 4):
                    need(
                        not (
                            (bones[:, k, None] == bones[:, :k]) & (w[:, k, None] > 0) & (w[:, :k] > 0)
                        ).any(),
                        name + " 중복 본 가중치",
                    )
                skin = (bones, w, labels)
            targets = pr.get("targets", [])
            keys = m.get("extras", {}).get("targetNames", [str(i) for i in range(len(targets))])
            weights = node.get("weights", m.get("weights", [0.0] * len(targets)))
            need(
                len(keys) == len(targets) == len(weights)
                and len(set(keys)) == len(keys)
                and all(isinstance(k, str) and k for k in keys)
                and all(finite(x) for x in weights),
                name + " 모프 이름·개수·계수 불일치",
            )
            for key, target in zip(keys, targets, strict=True):
                for k, v in target.items():
                    need(
                        k in {"POSITION", "NORMAL", "TANGENT"}
                        and k in attr
                        and self.array(v).shape == (count, 3)
                        and self.array(v).dtype.kind == "f",
                        f"그리기 단위 {number} 모프 {key}/{k} 대응 오류",
                    )
            yield Piece(
                name,
                idx,
                number,
                pr,
                point,
                norms,
                ids.reshape(-1, 3),
                dict(zip(keys, targets, strict=True)),
                weights,
                skin,
                mat,
            )

    def sample(self, piece, overrides=None, *, matrices=None, normals=True):
        """모프의 희소값을 복원한 후 변환한다. 법선 변화량 부재는 영변위로 처리한다."""
        p = piece.xyz.astype(float)
        n = None if piece.normals is None or not normals else piece.normals.astype(float)
        for (key, attrs), initial in zip(piece.targets.items(), piece.weights, strict=True):
            v = (overrides or {}).get(key, initial)
            if not v:
                continue
            if "POSITION" in attrs:
                p += v * self.array(attrs["POSITION"])
            if "NORMAL" in attrs and n is not None:
                n += v * self.array(attrs["NORMAL"])
        return piece.transform(p, n, matrices)

    def surface(self, name):
        points = []
        faces = []
        start = 0
        for piece in self.parts[name]:
            p, _ = self.sample(piece)
            points.append(p)
            faces.append(piece.triangles.astype(np.int64) + start)
            start += len(p)
        return np.vstack(points), np.vstack(faces)

    def report(self, cfg):
        parts = {}
        bounds = {}
        warnings = []
        checks = []
        features = set()
        for ext in sorted(set(self.doc.get("extensionsUsed", [])) - SUPPORTED):
            warnings.append(ext + " 선택 확장은 대체 표현을 확인하세요.")
        for name, pieces in self.parts.items():
            rows = []
            bound = []
            for q in pieces:
                pr = q.primitive
                attr = pr["attributes"]
                m = {} if "material" not in pr else self.doc["materials"][pr["material"]]
                pbr = m.get("pbrMetallicRoughness", {})
                flags = {
                    "alpha": m.get("alphaMode", "OPAQUE"),
                    "double_sided": m.get("doubleSided", False),
                    "normalMap": "normalTexture" in m,
                    "tangent": "TANGENT" in attr,
                    "baseMap": "baseColorTexture" in pbr,
                    "mrMap": "metallicRoughnessTexture" in pbr,
                    "vertexColor": "COLOR_0" in attr,
                    "unlit": "KHR_materials_unlit" in m.get("extensions", {}),
                }
                if flags["normalMap"] and not flags["tangent"]:
                    warnings.append(name + " 노멀맵 탄젠트 생성 확인")
                if "COLOR_0" in attr:
                    color = self.array(attr["COLOR_0"])
                    flags["color_bounds"] = extrema(color)
                    flags["color_sha256"] = hashlib.sha256(color.astype("<f4").tobytes()).hexdigest()
                if flags["alpha"] != "OPAQUE":
                    features.add("alpha")
                if flags["normalMap"]:
                    features.add("tangent")
                if flags["mrMap"]:
                    features.update(("roughness", "metallic"))
                if flags["mrMap"] or flags["normalMap"] or flags["baseMap"]:
                    features.add("texture")
                for texture in [
                    m.get("normalTexture"),
                    m.get("emissiveTexture"),
                    m.get("occlusionTexture"),
                    pbr.get("baseColorTexture"),
                    pbr.get("metallicRoughnessTexture"),
                ]:
                    if texture is not None:
                        slot = (
                            texture.get("extensions", {})
                            .get("KHR_texture_transform", {})
                            .get("texCoord", texture.get("texCoord", 0))
                        )
                        need("TEXCOORD_" + str(slot) in attr, name + " 재질에 대응하는 UV 누락")
                        at(self.doc.get("textures", []), texture["index"], "텍스처")
                        features.add("texture")
                for rule in cfg["materials"]:
                    if rule["part"] == name:
                        checks.append(
                            dict(
                                id=rule["id"],
                                part=name,
                                primitive=q.number,
                                passed=all(flags[k] == rule[k] for k in ("alpha", "double_sided")),
                            )
                        )
                pts, _ = self.sample(q)
                b = extrema(pts)
                bound.extend(b)
                rows.append(
                    dict(
                        primitive=q.number,
                        material=pr.get("material"),
                        **flags,
                        vertices=len(q.xyz),
                        triangles=len(q.triangles),
                        attributes=sorted(attr),
                        bounds_m=b,
                        skin=q.skin is not None,
                        keys={k: sorted(v) for k, v in q.targets.items()},
                        accessors=dict(attr),
                        targets=q.targets,
                        default_weights=q.weights,
                    )
                )
            bounds[name] = extrema(np.array(bound))
            idx = pieces[0].node
            parts[name] = dict(node=idx, mesh=self.nodes[idx]["mesh"], primitives=rows)
        support = cfg["grounding"]
        if support:
            for name in support["parts"]:
                off = (bounds[name][0][1] - support["plane_m"]) * 1000
                checks.append(
                    dict(id="ground", part=name, offset_mm=off, passed=abs(off) <= support["tolerance_mm"])
                )
        return dict(
            version=1,
            sha256=self.sha,
            format="glTF 2.0",
            metres=True,
            up="+Y",
            front="+Z",
            parts=parts,
            bounds_m=extrema(np.vstack(list(bounds.values()))),
            bounds_by_part=bounds,
            sparse_accessors=sum("sparse" in a for a in self.doc["accessors"]),
            decoded=dict(self.decoded),
            extensions=self.doc.get("extensionsUsed", []),
            required=self.doc.get("extensionsRequired", []),
            materials=self.doc.get("materials", []),
            features=sorted(features),
            warnings=warnings,
            checks=checks,
            passed=all(x["passed"] for x in checks),
        )
