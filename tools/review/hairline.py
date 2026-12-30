"""가동 시 뒷머리 끝을 새로 덮는 피부를 찾는다. Blender 백그라운드에서 실제 GLB를 읽는다."""
import numpy as np
from scripts.base import need
from scripts.appearance import motion
from .nape import pose_at


def difference(neutral, sample):
    """고정된 안단의 기존 묻힘과 앞으로 기울일 때 새로 생긴 깊이를 구분한다."""
    a = np.asarray(neutral,float)
    v = np.asarray(sample,float)
    need(a.size>0 and a.shape==v.shape and np.isfinite(a).all() and np.isfinite(v).all(),
         "뒷머리 측정 광선의 개수와 거리를 확인하세요.")
    change=np.minimum(a,0.)-np.minimum(v,0.)
    return dict(deepest_mm=round(float(v.min()),4),extra_mm=round(float(change.max()),4),
                buried=int((v<0.).sum()),new_below_one=int(((a>=-.2)&(v< -1.)).sum()),
                review=bool(change.max()>1.1))


def checkpoints():
    poses=(17,49,81,113,145,177,225,241,256,425,465)
    return tuple(sorted({1}|{v+i for v in poses for i in [-6,0,6]}))


class Tracker:
    """기존 요가 루프의 얼굴과 가닥 포즈를 이용한다. 기준 형상만 따로 읽는다."""
    def __init__(self,g,spec,labels,frames=None):
        from .pose_batch import Frame
        z=spec['height_mm']
        radius=spec['traces_mm'][-1]/.72
        need(labels and all(k in g.parts for k in labels),"검수할 뒷머리 부품이 없습니다.")
        rest=Frame(g,motion.state(g,{}))
        self.face="Porcelain"
        xyz=rest.surface(self.face)[:,[0,2,1]]*[1000.,-1000.,1000.]
        tris=g.surface(self.face)[1]
        use=(xyz[:,1]>-18.)&(xyz[:,2]<spec['eye_mm']+55.)
        self.back=tris[use[tris].any(axis=1)]
        self.selection={}
        for k in labels:
            p=rest.surface(k)[:,[0,2,1]]*[1000.,-1000.,1000.]
            which=(np.abs(p[:,0])<1.81*radius)&(p[:,1]>.31*radius)&(p[:,2]<z[36])&(p[:,2]>z[0]-.66*radius)
            self.selection[k]=np.flatnonzero(which)
        self.frames=tuple(frames) if frames is not None else checkpoints()
        counts={k:len(v) for k,v in self.selection.items()}
        self.report={'asset':g.sha,'candidates':counts,'cases':{},'alerts':[],'fixed':{}}
        self.neutral={}
        self.observe(0,rest)

    def observe(self,fr,batch):
        from mathutils import Vector
        from mathutils.bvhtree import BVHTree
        skin=batch.surface(self.face)[:,[0,2,1]]*[1000.,-1000.,1000.]
        surface=BVHTree.FromPolygons(skin.tolist(),self.back.tolist(),all_triangles=True)
        table={}
        for k,idx in self.selection.items():
            if not len(idx):
                continue
            pts=batch.surface(k)[idx][:,[0,2,1]]*[1000.,-1000.,1000.]
            d=[]
            for pt in pts:
                p,n,_,_=surface.find_nearest(pt)
                d.append((Vector(pt)-p).dot(n))
            if not fr:
                near=np.flatnonzero((np.array(d)<15.) & (np.array(d)>-12.))
                self.selection[k]=idx[near]
                self.report['fixed'][k]=int(len(near))
                self.neutral[k]=np.array(d)[near]
            else:
                table[k]=difference(self.neutral[k],d)
                if table[k]['review']:
                    self.report['alerts'].append([fr,k,table[k]['extra_mm']])
        if fr:
            self.report['cases'][str(fr)]=table

    def result(self):
        need(list(self.report['cases'])==[str(x) for x in self.frames], "뒷머리 비교 자세 누락 또는 순서 변경")
        return self.report


def run(g,spec,labels,frames=None):
    """단독 진단도 조립과 동일한 표본 계산기를 쓴다."""
    from .pose_batch import Frame
    tracker=Tracker(g,spec,labels,frames)
    for fr in tracker.frames:
        tracker.observe(fr,Frame(g,motion.state(g,pose_at(g,fr))))
    return tracker.result()
