"""두 겹 윤곽선의 뒤집힘을 같은 동작 표본의 삼각면에서 확인한다."""
import numpy as np

from scripts.base import need


def normal_depth(points, a, b, c, u, v, w):
    """앞면 법선에 투영한 바깥선 두께. 제자리 회전·이동의 영향을 받지 않는다."""
    x, y, z = points[a], points[b], points[c]
    n = np.cross(y-x, z-x)
    step = (points[u]-x)+(points[v]-y)+(points[w]-z)
    size = np.linalg.norm(n, axis=1)
    return np.einsum("ij,ij->i", step, n)/(3.*np.maximum(size, 1.e-16))


class Shell:
    """한 원단의 직접 대응하는 표면과 뒤집은 복사면을 원래 정점 번호로 등록한다."""

    def __init__(self, points, triangles, strips, origin=None):
        need(isinstance(strips,list) and strips, "윤곽면 대응 구간이 없습니다.")
        ids = np.arange(len(points)) if origin is None else np.asarray(origin)
        need(ids.shape==(len(points),) and ids.dtype.kind in "iu" and
             ids.min()>=0 and ids.max()<len(points), "윤곽면의 원래 정점 대응 오류")
        ordered = np.full(len(points),-1,dtype=np.int64)
        ordered[ids] = np.arange(len(points))
        counts = np.bincount(ids.astype(np.int64),minlength=len(points))
        used = np.zeros(len(points),bool)
        self.total = 0
        separation = []
        values = []
        faces = ids[triangles]
        for item in strips:
            need(isinstance(item,list) and len(item)==3 and all(type(k)==int for k in item),
                 "앞쪽 시작점, 윤곽 시작점, 같은 길이를 지정하세요.")
            front, rear, count = item
            need(count>=3 and 0<=front and 0<=rear and abs(front-rear)>=count and
                 max(front,rear)+count<=len(used), "윤곽면 구간이 겹치거나 범위를 벗어납니다.")
            rows = np.arange(count)
            pair = np.r_[front+rows,rear+rows]
            need(not used[pair].any() and np.all(counts[pair]==1),
                 "윤곽 짝의 중복, 누락 또는 UV 분할을 먼저 대조하세요.")
            used[pair] = True

            def inside(start):
                return faces[((faces>=start)&(faces<start+count)).all(1)]-start

            outer, inner = inside(front), inside(rear)
            need(len(outer)>0 and len(outer)==len(inner) and
                 len(np.unique(outer))==count and len(np.unique(inner))==count,
                 "대응하는 양쪽 전체의 삼각면과 번호를 확인하세요.")
            columns = np.concatenate([ordered[front+outer],ordered[rear+outer]],axis=1).T
            raw = normal_depth(points,*columns)
            # 테두리를 접어 겹치는 끝은 원래 두께가 0에 가까워 방향을 판정할 수 없다.
            good = np.abs(raw) >= .00008
            need(good.any() and np.isfinite(raw).all(), "측정 가능한 두께의 윤곽면이 없습니다.")
            self.total += len(raw)
            separation.append(columns[:,good])
            values.append(raw[good])
        self.ids = np.ascontiguousarray(np.hstack(separation))
        self.neutral = np.concatenate(values)
        self.origins = ids[self.ids[0]]
        self.reset()

    def reset(self):
        self.report = dict(tested=len(self.neutral),unresolved_edge=self.total-len(self.neutral),
                           frames=0,lowest_ratio=None,flipped_peak=0,flipped_frames=0)

    def sample(self, points, frame):
        ratio = normal_depth(points,*self.ids)/self.neutral
        need(np.isfinite(ratio).all(), "유효하지 않은 윤곽면 간격")
        index = int(ratio.argmin())
        n = int(np.count_nonzero(ratio<=0.))
        report = self.report
        report["frames"] += 1
        report["flipped_peak"] = max(report["flipped_peak"],n)
        report["flipped_frames"] += int(n>0)
        if report["lowest_ratio"] is None or report["lowest_ratio"]>float(ratio[index]):
            report.update(lowest_ratio=float(ratio[index]),frame=float(frame),
                          vertex=int(self.origins[index]))


class Monitor:
    """같은 자세의 편집본과 GLB 정점을 재사용한다. 별도의 동작 재생은 하지 않는다."""

    def __init__(self, groups, native, exchange, maps):
        need(isinstance(groups,dict) and groups, "대응하는 윤곽면 부품이 없습니다.")
        self.sources = {"native":{}, "glb":{}}
        for name, strips in groups.items():
            self.sources["native"][name] = Shell(*native.surface(name)[:2],strips)
            self.sources["glb"][name] = Shell(*exchange.surface(name)[:2],strips,maps[name])

    def start(self):
        for branch in self.sources.values():
            for part in branch.values():
                part.reset()

    def sample(self, frame, native, exchange):
        for name in self.sources["native"]:
            self.pair(name,frame,native(name),exchange[name])

    def pair(self, name, frame, native, exchange):
        self.sources["native"][name].sample(native,frame)
        self.sources["glb"][name].sample(exchange,frame)

    def result(self, expected):
        count = expected if isinstance(expected,dict) else dict.fromkeys(self.sources["native"],expected)
        need(count and set(count)<=set(self.sources["native"]), "외곽면 측정 대상 오류")
        details = {mode:{k:branch[k].report.copy() for k in count} for mode,branch in self.sources.items()}
        valid = all(t["frames"]>0 and t["frames"]==count[name] and not t["flipped_frames"]
                    for branch in details.values() for name,t in branch.items())
        return dict(passed=bool(valid),**details)
