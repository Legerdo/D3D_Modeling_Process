"""같은 위치에서 공유하는 목의 양쪽 경계를 원래 점과 모든 UV 분할점에서 측정한다."""
import numpy as np

from scripts.base import need


class LinkMotion:
    def __init__(self, plan, cfg, glb, mapping):
        role=plan["integration"]
        found=[s for s in cfg["seams"]if s["id"]==role["link"]]
        need(len(found)==1,"목의 연속 이음이 없습니다.")
        seam=found[0]
        self.parts=(seam["a"]["part"],seam["b"]["part"])
        need(self.parts==(role["body_skin"],role["face_skin"]),"주체와 경계 이름 불일치")
        self.rings=[np.asarray(seam[k]["vertices"],int)for k in ('a','b')]
        self.limit=seam["max_mm"]
        n=len(self.rings[0])
        need(seam["closed"] and n>=3 and all(len(a)==len(set(a))==n for a in self.rings),"목 경계 대응 오류")
        self.export=[]
        self.multi=[]
        for part,ids in zip(self.parts,self.rings,strict=True):
            src=np.asarray(mapping[part])
            need(len(src)==sum(len(m.xyz)for m in glb.parts[part]),"분할 정점 대장 오류 "+part)
            look={int(key):i for i,key in enumerate(ids)}
            mapped=np.flatnonzero(np.isin(src,ids))
            pair=np.array([look[k]for k in src[mapped]],int)
            need(len(np.unique(pair))==n,"내보낸 목 경계의 대응점 누락 "+part)
            self.multi.append((mapped,pair))
            order=np.full(n,-1,int);order[pair]=mapped
            self.export.append(order)

    def start(self):
        self.record=dict(frames=0,points=len(self.rings[0]),split_points=sum(len(q[0]) for q in self.multi),
                         tolerance_mm=self.limit,peak={},passed=True)

    def sample(self,frame,native,glb):
        r=self.record
        r["frames"]+=1
        a,b=self.parts
        x,y=[native[key][idx]for key,idx in zip(self.parts,self.rings,strict=True)]
        p,q=[glb[key][idx]for key,idx in zip(self.parts,self.export,strict=True)]
        def check(label,delta,index=None):
            values=np.linalg.norm(delta,axis=1)*1000.
            need(values.size and np.isfinite(values).all(),"이음 위치의 비정상 수치 "+label)
            i=int(np.argmax(values));value=float(values[i])
            if label not in r['peak'] or value>r['peak'][label]['mm']:
                r['peak'][label]=dict(mm=value,frame=frame,site=i if index is None else int(index[i]))
            r['passed'] &= value<=self.limit+1.e-6
        check('native',x-y)
        check('glb',p-q)
        check('transfer_a',x-p)
        check('transfer_b',y-q)
        for key,other,(indices,pair) in zip(self.parts,(q,p),self.multi,strict=True):
            check(key,glb[key][indices]-other[pair],pair)

    def summary(self,count):
        need(count==self.record["frames"] and count>0 and len(self.record["peak"])==6,"가동 목 표본 미완료")
        return self.record
