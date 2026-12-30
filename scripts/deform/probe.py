"""별도 Blender에서 동결한 관절표의 각도·클립을 다시 구동한다."""
import sys
import hashlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy
import numpy as np
from mathutils.kdtree import KDTree

from scripts.base import ROOT, digest, need, read, safe, sha, write
from scripts.model_pipeline.joint_probe import Probe, signed_twist
from scripts.validation.functional import ClipSlots
from scripts.deform.contract import scenarios, validate
from scripts.deform.metrics import Area, assess_pair, neighborhood


def links(mesh, collection, count):
    elements = getattr(mesh, collection)
    arr = np.empty(len(elements) * count, np.int32)
    elements.foreach_get("vertices", arr)
    return arr.reshape(-1, count)


def match(source, actual, tolerance):
    """같은 위치에서 UV·재질로 나뉜 정점의 동작도 확인한다."""
    tree = KDTree(len(actual))
    for index, p in enumerate(actual):
        tree.insert(p, index)
    tree.balance()
    result, split, origin = [], [], {}
    for i, pt in enumerate(source):
        p, j, dist = tree.find(pt)
        need(j is not None and dist <= tolerance, "GLB에서 소체 대응 정점을 찾을 수 없습니다.")
        if j in origin:
            need(np.linalg.norm(pt - source[origin[j]]) < 1e-8, "GLB에서 다른 원본 정점이 병합됐습니다.")
        origin[j] = i
        result.append(j)
        for _, k, _ in tree.find_range(p, 2e-7):
            if k != j:
                split.append((j, k))
    return np.array(result), np.asarray(split, dtype=int).reshape(-1, 2)


class LocalProbe(ClipSlots,Probe):
    # 기존 Probe에서 자세 초기화, 월드 기준 회전, 모프 클립과 별칭 처리를 공유한다.
    def setup_camera(self):
        pass

    def shoot(self, description, code):
        pass

    def capture_rest(self):
        self.regions = {}
        self.bands = {}
        self.split = {}
        self.offset = 0.
        self.split_drift = 0.
        self.samples = []
        self.pictures = {}
        self.weights = {}
        self.mapping = {}
        self.wire = {}
        packet = self.out / "neutral.npz"
        saved = {}
        if self.mode == "glb":
            with np.load(packet, allow_pickle=False) as data:
                saved = dict(data)
        for label, band in self.parts.items():
            blocks = []
            for sec in band["sections"]:
                if "indices" in sec:
                    ids = np.asarray(sec["indices"])
                else:
                    count = sec["count"]
                    ids = (sec.get("start", 0) + np.asarray(sec["rows"])[:, None] * sec.get("stride", count)
                           + np.arange(count))
                need(ids.dtype.kind in "iu" and ids.ndim == 2 and ids.size > 0 and ids.min() >= 0,
                     "정수 단면 목록 오류 " + label)
                blocks.append((sec["mesh"], ids))
            self.bands[label] = blocks
        self.rules = validate(read(self.out, "settings.json"), self.profile)
        self.schedule = list(scenarios(self.rules, self.profile))
        self.raw = {}
        for region in sorted({n for item in self.schedule for n in item["regions"]}):
            kind, key = region.split("/", 1)
            members = self.bands[key] if kind == "band" else [(key, None)]
            self.regions[region] = {}
            for name in sorted({n for n, _ in members}):
                if name not in self.raw:
                    prefix = "m" + str(len(self.raw)) + "_"
                    pos = self.coords(name)
                    need(np.isfinite(pos).all(), "비정상 중립 위치 " + name)
                    if self.mode == "native":
                        obj = self.mesh(name)
                        m = obj.evaluated_get(self.dep).data
                        need(len(m.vertices) == len(obj.data.vertices), name + " 표면 정점 수 변경")
                        edges = links(m, "edges", 2)
                        faces = links(m, "loop_triangles", 3)
                        need(np.array_equal(links(obj.data, "edges", 2), edges),
                             name + " 중립 정점과 실제 연결이 다릅니다.")
                        saved[prefix+"xyz"] = pos
                        saved[prefix+"edges"] = edges
                        saved[prefix+"faces"] = faces
                        self.mapping[name] = np.arange(len(pos))
                    else:
                        rest = saved[prefix+"xyz"]
                        edges, faces = saved[prefix+"edges"], saved[prefix+"faces"]
                        mapping, split = match(rest, pos, self.profile.get("match_m", .0001))
                        self.offset = max(self.offset, float(np.max(np.linalg.norm(rest - pos[mapping], axis=1))))
                        self.mapping[name], self.split[name] = mapping, split
                    self.raw[name] = (pos[self.mapping[name]], edges, faces)
                    # 대각선은 자세에 따라 갈릴 수 있다. 원래 모서리와 번호만 비교한다.
                    canonical = np.unique(np.sort(edges, axis=1), axis=0).astype("<i4")
                    self.wire[name] = hashlib.sha256(canonical.tobytes()).hexdigest()
                rest, edges, faces = self.raw[name]
                ring = None
                if kind == "band":
                    ring = np.unique(np.concatenate([ids.ravel() for mesh, ids in members if mesh == name]))
                    need(ring.max() < len(rest), name + " 단면 범위 오류")
                ids, e, t = neighborhood(edges, faces, ring)
                self.regions[region][name] = Area(name, ids, e, t, rest[ids])
        if self.mode == "native":
            with packet.open("xb") as stream:
                np.savez_compressed(stream, **saved)

    def current(self, name):
        pos = self.coords(name)
        if name in self.split and len(self.split[name]):
            first, other = self.split[name].T
            drift = float(np.linalg.norm(pos[first] - pos[other], axis=1).max())
            self.split_drift = max(self.split_drift, drift)
        return pos[self.mapping[name]]

    def isolation(self, fixed, moving):
        out = {}
        for band in self.tests[fixed]["bands"]:
            for name, ix in self.bands[band]:
                if name not in self.raw:
                    raise ValueError("분리 단면이 등록되지 않았습니다. " + name)
                key = (band, name, moving, ix.tobytes())
                ids = np.unique(ix)
                if key not in self.weights:
                    obj = self.mesh(name)
                    group = obj.vertex_groups.get(self.alias(moving))
                    self.weights[key] = max((v.weight for i in self.mapping[name][ids]
                        for v in obj.data.vertices[int(i)].groups if group and v.group == group.index), default=0.)
                item = assess_pair(self.current(name)[ids], self.raw[name][0][ids],
                                   ids, self.weights[key], self.rules)
                out.setdefault(band, []).append({"mesh": name, **item})
        return out

    def measure(self, labels):
        # clip() 내부에서도 실제 프레임의 평가 좌표를 읽는다.
        task = self.schedule[len(self.samples)]
        rows = {}
        for region in task["regions"]:
            values = {}
            for name, section in self.regions[region].items():
                points = self.current(name)[section.ids]
                result = section.measure(points, self.rules)
                values[name] = result
                rank = result["severity"]
                previous = self.pictures.get(region)
                if not previous or previous["severity"] < rank:
                    self.pictures[region] = dict(index=len(self.samples), mesh=name, severity=rank,
                                                **section.drawing(points, result))
            rows[region] = values
        side = {b: self.isolation(b, task["bone"]) for b in task["fixed"]}
        self.samples.append({"trial": task, "values": rows, "opposite": side})
        return {}

    def collect(self):
        visited = set()
        for i, row in enumerate(self.schedule):
            if row["kind"] == "axis":
                need(len(self.samples) == i, "관절 표본 순서 오류")
                self.reset()
                self.set_angle(row["bone"], row["vector"], row["sample"])
                self.update()
                actual = signed_twist(self.delta(self.get(row["bone"])), row["vector"])
                spec = next(a for a in self.tests[row["bone"]]["axes"] if a["id"] == row["name"])
                need(actual is not None and abs(actual - row["sample"]) <= spec.get("error", .5),
                     row["name"] + " 실제 회전량 불일치")
                self.measure(None)
            elif row["name"] not in visited:
                self.reset()
                self.update()
                entry = next(c for c in self.profile["clips"] if c["id"] == row["name"])
                self.clip(entry)
                for keys, action, slot in self.animated_keys:
                    keys.animation_data.action = None
                    for block in keys.key_blocks[1:]:
                        block.value = 0.
                visited.add(row["name"])
        need(len(self.samples) == len(self.schedule), "변형 검사 표본 누락")
        write(self.out / (self.mode + ".json"), dict(source=sha(self.asset), profile=sha(self.file),
              rules=digest(self.rules), mode=self.mode, mapping_mm=self.offset * 1000,
              split_mm=self.split_drift * 1000, wire=self.wire, samples=self.samples, pictures=self.pictures))


if __name__ == "__main__":
    mode, joint, folder, asset = sys.argv[sys.argv.index("--")+1:]
    directory = safe(ROOT, folder)
    LocalProbe(mode, safe(ROOT, joint, file=True), directory, safe(ROOT, asset, file=True)).collect()
