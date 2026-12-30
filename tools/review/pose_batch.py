"""동일한 동작의 한 시점만 공유한다. 새 포즈, 파일, 출력 형식 간에는 캐시가 없다."""
import numpy as np
from scripts.appearance.glb import GLB
from scripts.base import need


def sole_groups(asset, names, rest):
    """한 메시로 내보낸 두 신발도 휴식 자세에서 나누고 가동 중에는 원래 번호로 추적한다."""
    a,b = (rest["foot_"+s][0] for s in ("l","r"))
    need(a>b, "휴식 자세의 좌우 발 중심을 확인하세요.")
    middle=(a+b)*.5
    sides=[[],[]]
    for name in names:
        x=asset.surface(name)[0][:,0]
        need(len(x) and np.isfinite(x).all(), "신발 바닥 정점 누락 "+name)
        for dest,mask in zip(sides,(x>=middle,x<middle),strict=True):
            if mask.any():
                dest.append((name,np.flatnonzero(mask)))
    need(all(sides),"양쪽 발의 실제 지지점이 필요합니다.")
    return sides


def sole_heights(groups, points):
    return [min(float(points[name][ids,1].min()) for name,ids in group) for group in groups]


def tree_indices(cache, faces, dynamic=None):
    """고정 면과 매 프레임 재분할한 면을 구분한다. 교차 트리와 정점 위치는 저장하지 않는다."""
    key = id(faces) if dynamic is None else ("posed",dynamic)
    prior = cache.get(key)
    if prior is not None:
        indices,order,source = prior
        if source is faces or (dynamic is not None and np.array_equal(faces,source)):
            return indices,order
    indices,order = np.unique(faces,return_inverse=True)
    local = order.reshape(-1,3).tolist()
    cache[key] = indices,local,faces if dynamic is None else faces.copy()
    return indices,local


class Frame:
    """현재 GLB에서 같은 skin의 관절 및 역바인드와 부품 좌표를 각각 한 번 계산한다."""

    def __init__(self, glb, view):
        self.glb = glb
        self.matrices, self.weights = view
        self.transforms = {}
        self.parts = {}

    def surface(self, name):
        if name in self.parts:
            return self.parts[name]
        glb = self.glb
        items = glb.parts[name]
        node = items[0].node
        skin = glb.nodes[node].get("skin")
        key = ("node",node) if skin is None else ("skin",skin)
        if key not in self.transforms:
            self.transforms[key] = glb.transform_for(node,self.matrices)
        local = self.transforms[key]
        labels = dict(zip(items[0].targets,self.weights.get(str(node),[]),strict=True))
        self.parts[name] = np.vstack([glb.sample(p,labels,matrices=local,normals=False)[0] for p in items])
        return self.parts[name]


def bounds(points):
    """넉넉한 여유를 둔 전체 부품 범위. 거른 영역 이외에는 실제 삼각형 쌍을 그대로 센다."""
    lo = np.array([q.min() for q in points.T])
    hi = np.array([q.max() for q in points.T])
    scale = max(1.,float(np.abs(lo).max()),float(np.abs(hi).max()))
    gap = max(1.e-5,16.*np.finfo("f4").eps*scale)
    return lo-gap,hi+gap


def disjoint(left,right):
    a,b = left
    c,d = right
    return bool((a>d).any() or (c>b).any())


class ReviewAsset(GLB):
    """읽기 전용으로 연 한 파일에 한해서만 중립면을 공유한다.

    채색, 단면, 지지점 검사는 이 기저면을 다시 읽는다. 표정과 가동은
    Frame이나 GLB.sample의 실제 가중치를 사용한다. 호출자가 변형할 수
    있는 배열은 복사하므로 한 검사가 다른 검사의 입력을 바꾸지 못한다.
    """
    def __init__(self, path):
        self._rest = {}
        super().__init__(path)

    def surface(self, name):
        if name not in self._rest:
            self._rest[name] = super().surface(name)
        points,triangles = self._rest[name]
        return points.copy(),triangles.copy()


class SameFrame:
    """하의·소매와 장비 검사에서 순서까지 같은 삼각형의 트리만 프레임 안에서 전달한다."""
    def __init__(self,geometry,guard):
        self.geometry=geometry
        self.guard=guard
        self.shared={}
        for group in (geometry.cloth,{n:q[1]for n,q in geometry.sleeves.items()}):
            for name,faces in group.items():
                target=guard.faces.get(name)
                if target is not None and np.array_equal(faces,target):
                    self.shared[name,id(faces)]=(name,id(target))

    def run(self,parts):
        trees={}
        def keep(name,faces,tree):
            key=self.shared.get((name,id(faces)))
            if key is not None:trees[key]=tree
        hits,details=self.geometry.run(parts,shared=keep)
        hits.update(self.guard.test(self.geometry,parts,reuse=trees))
        return hits,details
