"""붙어 있어야 하는 옷감 경계의 합치와 가동 중 어긋남을 확인한다."""
import numpy as np


def join_rows(points,weights,edge,binding,span):
    """같이 꿰맨 첫 행은 같은 위치와 가중치를 갖고 안쪽으로는 본래 분담으로 부드럽게 돌아간다."""
    if (points.ndim!=3 or weights.ndim!=3 or points.shape[:2]!=weights.shape[:2]
            or points.shape[2]!=3 or edge.shape!=points[0].shape or binding.shape!=weights[0].shape
            or not isinstance(span,int) or not 1<=span<len(points)):
        raise ValueError("연결할 원단 두 줄의 좌표와 본, 전환할 고리의 수를 확인하세요.")
    if (not all(np.isfinite(a).all()for a in (points,weights,edge,binding))
            or not np.allclose(binding.sum(1),1.,atol=.0001)
            or not np.allclose(weights.sum(2),1.,atol=.0001) or
            np.any(binding<0.) or np.any(weights<0.)):
        raise ValueError("봉제선의 관절 분담이나 좌표가 잘못됐습니다.")
    t=np.arange(span,dtype=float)/span
    u=(1.-t*t*(3.-2.*t))[:,None,None]
    points[:span]+=(edge-points[0])*u
    weights[:span]+=(binding-weights[:span])*u
    points[0]=edge
    weights[0]=binding


class Seams:
    """등록한 같은 재단선의 대응점. 가장 가까운 다른 점으로 바꿔 맞추지 않는다."""
    def __init__(self, rows, sizes, mapping=None):
        if not isinstance(rows,list):
            raise ValueError("봉제선 목록이 필요합니다.")
        self.indices={}
        lookups={}
        for group in rows:
            if not isinstance(group,dict) or set(group)!={"anchor","piece","pairs"}:
                raise ValueError("기준 천, 붙을 천과 두 열의 정점 번호를 지정하세요.")
            base,name=group["anchor"],group["piece"]
            if not (base in sizes and name in sizes and base!=name):
                raise ValueError("봉제선의 두 부품이 누락되었거나 같습니다.")
            label=base+"/"+name
            if label in self.indices:
                raise ValueError("하나의 봉제선에 점을 모아 지정하세요.")
            pairs=np.asarray(group["pairs"])
            if (pairs.ndim!=2 or pairs.shape[1]!=2 or len(pairs)<2
                    or not np.issubdtype(pairs.dtype,np.integer) or np.min(pairs)<0
                    or np.unique(pairs,axis=0).shape!=pairs.shape):
                raise ValueError("최소 두 쌍의 정점 번호가 필요합니다. "+label)
            indices=[]
            for key,j in zip((base,name),pairs.T,strict=True):
                if np.max(j)>=sizes[key]:
                    raise ValueError("존재하지 않는 봉제점입니다. "+key)
                if mapping is not None:
                    if key not in lookups:
                        origin=np.asarray(mapping[key],int)
                        if origin.ndim!=1 or np.min(origin)<0 or np.max(origin)>=sizes[key]:
                            raise ValueError("봉제선의 원본 정점 대응 오류 "+key)
                        table=np.full(sizes[key],-1,dtype=int)
                        table[origin]=np.arange(len(origin))
                        lookups[key]=table
                    j=lookups[key][j]
                    if np.any(j<0):
                        raise ValueError("교환본에서 사라진 봉제점입니다. "+key)
                indices.append((key,j))
            self.indices[label]=indices
        self.names=sorted({k for table in self.indices.values() for k,j in table})
        self.clear()

    def clear(self):
        self.frames=0
        self.worst={}

    def inspect(self,positions,frame):
        self.frames+=1
        for name,edges in self.indices.items():
            a,b=[positions[k][j]for k,j in edges]
            distance=np.linalg.norm(a-b,axis=1)*1000.
            if not np.isfinite(distance).all():
                raise ValueError("봉제점에 잘못된 좌표가 있습니다. "+name)
            i=int(distance.argmax())
            if name not in self.worst or self.worst[name]["mm"]<distance[i]:
                self.worst[name]=dict(mm=float(distance[i]),pair=i,frame=int(frame),count=len(a))

    def outcome(self,tolerance=.2):
        if not self.frames or not np.isfinite(tolerance) or tolerance<=0.:
            raise ValueError("가동 봉제점 판독 횟수와 허용 간격을 확인하세요.")
        return dict(frames=self.frames,tolerance_mm=tolerance,
                    passed=all(x["mm"]<=tolerance for x in self.worst.values()),
                    seams=dict(self.worst))
