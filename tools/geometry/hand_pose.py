"""손바닥을 기준으로 마디별 회전을 계산하고 실제 GLB 스킨에서 표본을 점검한다. Blender 전용."""
import sys
from pathlib import Path
import json
from math import radians, sin, cos
import numpy as np
from mathutils import Vector, Quaternion, Matrix
from mathutils.bvhtree import BVHTree

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.appearance.glb import GLB
from scripts.base import need
from tools.geometry.finger_fit import tip_rotations

DIGITS=("index","middle","ring","pinky","thumb")
TITLES={"Open":"손 펴기","Fist":"주먹","Victory":"브이","Thumb":"엄지 올리기","Pinch":"집기"}


def direction(spread, angle):
    a,b=radians(spread),radians(angle)
    return Vector((sin(a),cos(a)*cos(b),cos(a)*sin(b)))


def target(key,i):
    if i==4:
        return {
            "Open":[(.78,.34,.50),(.85,.52,.28),(.79,.6,.25)],
            "Fist":[(.64,.18,.73),(.12,.64,.76),(-.88,.51,.03)],
            "Thumb":[(.82,.29,.5),(.92,.35,.18),(.93,.31,.12)],
            "Victory":[(.62,.19,.75),(-.31,.44,.84),(-.88,.45,.12)],
            "Pinch":[(.69,.29,.65),(.31,.72,.64),(-.06,.96,.24)]
        }[key]
    if key=="Open" or (key=="Victory" and i<2):
        spread=([24,-3] if key=="Victory" else [13,3,-6,-18])[i]
        return [direction(spread,angle) for angle in (1,3,5)]
    if key=="Pinch":
        return [direction([0,2,-5,-14][i],a) for a in
                [(33,98,132),(21,62,84),(27,77,107),(28,85,119)][i]]
    return [direction([-4,-1,0,4][i],a) for a in
            [(71,155,204),(73,156,207),(69,155,205),(69,148,194)][i]]


class Hand:
    def __init__(self,g,side):
        self.side=side
        self.sign=1 if side=="l" else -1
        self.names=[f"{d}_0{i}_{side}" for d in DIGITS for i in (1,2,3)]
        self.ids={n.get("name"):i for i,n in enumerate(g.nodes)}
        self.frames={k:Matrix(g.matrices[self.ids[k]].tolist()) for k in self.names+["hand_"+side]}
        for i,k in enumerate(self.names):
            parent=self.names[i-1] if i%3 else "hand_"+side
            need(self.ids[k] in g.nodes[self.ids[parent]].get("children",[]),
                 "공용 손가락의 세 마디가 연속되지 않습니다. "+k)
        pos=lambda name:self.frames[name].translation
        wrist=pos("hand_"+side)
        self.center=pos("middle_01_"+side)
        u=pos("index_01_"+side)-pos("pinky_01_"+side)
        self.width=u.length
        need(self.width>1.e-5,"손바닥 너비가 없습니다.")
        u.normalize()
        n=self.sign*(self.center-wrist).cross(u).normalized()
        need(n.length>.99,"손바닥 방향이 모호합니다.")
        v=self.sign*u.cross(n)
        self.local=Matrix((u,v,n))
        self.basis=Matrix((-self.sign*u,v,n))
        self.rest=[self.frames[k].to_quaternion() for k in self.names]

    def rotations(self,key, opposition=0.,thumb_shape=None):
        out=[]
        for i in range(5):
            parent=Quaternion()
            for j,want in enumerate(thumb_shape if i==4 and thumb_shape else target(key,i)):
                if key=="Pinch" and i==4:
                    want=Vector(want)+opposition*Vector([(-.1,.18,0),(-.19,.04,0),(-.12,0,0)][j])
                if key=="Fist" and i==4:
                    want=Vector(want)+opposition*Vector([(.14,-.12,0),(.22,-.24,.24),(.35,-.15,.47)][j])
                q=self.rest[3*i+j]
                start=q@Vector((0,1,0))
                aim=self.local.transposed()@Vector(want).normalized()
                delta=(parent@start).rotation_difference(aim)
                change=q.inverted()@parent.inverted()@delta@parent@q
                if change.w<0:change.negate()
                out.append(change.normalized())
                parent=delta@parent
        return out

    def deltas(self,rotations):
        active={}
        for i,(k,q) in enumerate(zip(self.names,rotations)):
            if i%3==0:world=Matrix.Identity(4)
            m=self.frames[k]
            world=world@m@q.to_matrix().to_4x4()@m.inverted()
            active[k]=np.array(world)
        return active


class Skin:
    def __init__(self,g,hand):
        self.hand=hand
        def region(piece):
            a,w,n=piece.skin
            return np.isin(a,[i for i,x in enumerate(n) if x in hand.names+["hand_"+hand.side]])&(w>.001)
        p=max((p for pieces in g.parts.values() for p in pieces if p.skin),key=lambda p:region(p).sum())
        tri=p.triangles[region(p).any(1)[p.triangles].any(1)]
        ids,f=np.unique(tri,return_inverse=True)
        self.faces=f.reshape(-1,3)
        self.ids=ids
        self.part=p.name
        self.number=p.number
        self.base=g.sample(p,normals=False)[0][ids]
        a,w,n=p.skin
        self.labels=n
        self.a,self.w=a[ids],w[ids]
        self.tags=np.array([n[k].split('_')[0] for k in self.a[np.arange(len(ids)),np.argmax(self.w,1)]])
        self.distal={d:np.where((self.w*(self.a==n.index(d+"_03_"+hand.side))).sum(1)>.45)[0] for d in DIGITS}
        need(all(len(ids) for ids in self.distal.values()),"끝마디를 따르는 손가락 피부가 없습니다.")
        self.bind=p.transforms
        rest=p.xyz[ids].astype(float)
        for key,weight in zip(p.targets,p.weights,strict=True):
            if weight and "POSITION" in p.targets[key]:
                rest+=weight*g.array(p.targets[key]["POSITION"])[ids]
        self.raw=np.einsum("njik,nk->nji",p.transforms[self.a],np.c_[rest,np.ones(len(ids))])
        self.points=np.ascontiguousarray(self.raw*self.w[:,:,None])
        self.rest_area=np.linalg.norm(self.cross(self.base*1000),axis=1)
        need(self.rest_area.min()>1.e-9,"손의 기준 삼각형이 퇴화했습니다.")
        self.adj=[set(tuple(np.round(self.base[i]*1e5).astype(int)) for i in row) for row in self.faces]


        # UV 이음으로 복제된 점은 한 정점으로 묶어 주름 보정 때 벌어지지 않게 한다.
        _,self.pool,rev=np.unique((self.base*1e6).round().astype(int),axis=0,return_index=True,return_inverse=True)
        self.rev=rev.ravel()
        tri=self.rev[self.faces]
        edges=np.unique(np.sort(np.vstack([tri[:,(0,1)],tri[:,(1,2)],tri[:,(2,0)]]),1),axis=0)
        self.src,self.dst=np.vstack((edges,edges[:,::-1])).T
        self.degree=np.maximum(np.bincount(self.src),1)
        self.distal_faces={d:self.faces[np.isin(self.faces,self.distal[d]).any(1)] for d in ("thumb","index")}

    def sample(self,rotations):
        moves=self.hand.deltas(rotations)
        m=np.array([moves.get(n,np.eye(4)) for n in self.labels])
        points=np.einsum("njik,njk->ni",m[self.a,:3],self.points)*1000
        transform=np.einsum("nj,njik->nik",self.w,(m@self.bind)[self.a,:3,:3])
        return points,transform

    def intersections(self,points):
        tree=BVHTree.FromPolygons(points.tolist(),self.faces.tolist(),all_triangles=True)
        return [(a,b) for a,b in tree.overlap(tree) if a<b and self.adj[a].isdisjoint(self.adj[b])]

    def cross(self,points):
        a,b,c=points[self.faces].transpose(1,0,2)
        return np.cross(b-a,c-a)

    def ease_folds(self,q):
        """마디 안쪽의 극단적인 압축·늘어남을 국소 면적 기울기 방향으로 완화한다."""
        for _ in range(5):
            normals=self.cross(q)
            area=np.linalg.norm(normals,axis=1)
            diff=np.clip(area,self.rest_area*.23,self.rest_area*2.3)-area
            mask=abs(diff)>self.rest_area*.001
            if not mask.any():break
            tri=self.faces[mask]
            x=q[tri]
            edge=x[:,[1,2,0]]-x[:,[2,0,1]]
            grad=np.cross(edge,(normals[mask]/np.maximum(area[mask,None],1.e-9))[:,None,:])
            factor=diff[mask]/np.maximum((grad*grad).sum((1,2)),1.e-9)
            step=np.zeros_like(q[self.pool])
            ids=self.rev[tri]
            np.add.at(step,ids,.82*grad*factor[:,None,None])
            count=np.bincount(ids.ravel(),minlength=len(step))
            q=q+(step/np.maximum(1,count[:,None]))[self.rev]
        return q

    def gap(self,p):
        gaps=[]
        for a,b in [("thumb","index"),("index","thumb")]:
            target=BVHTree.FromPolygons(p.tolist(),self.distal_faces[a].tolist(),all_triangles=True)
            gaps.append(min(target.find_nearest(t)[3] for t in p[self.distal[b]].tolist()))
        return min(gaps)

    def relax(self,p,contact,passes):
        # 교차면 주위 세 고리에서만 감쇠한다. UV 이음 양쪽에 같은 변위를 적용한다.
        if not contact:return p
        mask=np.zeros(len(self.pool))
        mask[self.rev[self.faces[sorted(contact)]].ravel()]=1.
        for gain in [.75,.45,.18]:
            np.maximum.at(mask,self.src,np.where(mask[self.dst]>0,gain,0.))
        q=p[self.pool]
        for _ in range(passes):
            avg=np.stack([np.bincount(self.src,col[self.dst])/self.degree for col in q.T],1)
            q=q+.55*mask[:,None]*(avg-q)
        return q[self.rev]

    def opposition(self):
        lo,hi=-1.2,1.
        for _ in range(12):
            mid=(lo+hi)/2
            rotations=self.hand.rotations("Pinch",mid)
            p,_=self.sample(rotations)
            hits=self.intersections(p)
            touch=any(set(self.tags[self.faces[[a,b]]].ravel())>={"index","thumb"} for a,b in hits)
            if touch or self.gap(p)<.32:hi=mid
            else:lo=mid
        return lo

    def clip(self,key,extra=0.,release=0.,index_curl=1.):
        reach=self.opposition() if key=="Pinch" else extra
        rotations=self.hand.rotations(key,reach)
        if key=="Pinch" and self.gap(self.sample(rotations)[0])>1.:
            rotations=tip_rotations(self,rotations,.40)
        if index_curl<1.:
            # 검지 끝이 자기 손바닥에 닿을 때 엄지만 계속 벌리지 않는다.
            for j in range(3):
                rotations[j]=Quaternion().slerp(rotations[j],index_curl)
        if release:
            up=self.hand.rotations("Thumb")
            for j in range(12,15):
                rotations[j]=rotations[j].slerp(up[j],release if j<14 else .1)
        rows=[]
        for i in range(25):
            t=i/24
            t=t*t*(3-2*t)
            row=[Quaternion().slerp(r,t**3 if key=="Fist" and j>=12 else t) for j,r in enumerate(rotations)]
            rows.append((row,t))
        return self.correct(rows,reach,release)

    def correct(self,rows,reach=0.,release=0.):
        raw=[]
        contact=set()
        for row,t in rows:
            p,m=self.sample(row)
            pairs=self.intersections(p)
            contact.update(j for pair in pairs for j in pair)
            raw.append((row,t,p,m,len(pairs)))
        count=sum(r[-1] for r in raw)
        for iterations in (1,2,3,4,5,6):
            frames=[]
            worst=0
            low,high=1.,1.
            flags=[]
            for i,(row,t,p,m,_) in enumerate(raw):
                change=self.relax(p,contact,iterations)-p
                length=np.linalg.norm(change,axis=1,keepdims=True)
                q=p+t*change*np.minimum(1.,(self.hand.width*32.)/np.maximum(length,1.e-9))
                if i:q=self.ease_folds(q)
                delta=np.linalg.solve(m,((q-p)*.001)[:,:,None])[:,:,0].round(8)
                delta[np.abs(delta).max(1)<=1.e-8]=0
                q=p+1000*np.einsum("nik,nk->ni",m,delta)
                ratio=np.linalg.norm(self.cross(q),axis=1)/self.rest_area
                low=min(low,float(ratio.min()))
                high=max(high,float(ratio.max()))
                hits=self.intersections(q)
                if hits:
                    contact.update(j for pair in hits for j in pair)
                    flags.append([i,len(hits)])
                worst=max(worst,float(np.linalg.norm(q-p,axis=1).max()))
                frames.append(([v for r in row for v in (r.x,r.y,r.z,r.w)],delta))
            if not flags:break
        active=np.where(np.abs(np.stack([r[1] for r in frames])).max(axis=(0,2))>1.e-8)[0]
        tipgap=round(float(self.gap(q)),3)
        return dict(raw=count,unresolved=flags,mm=round(worst,3),gap=tipgap,iterations=iterations,
                    area=[round(low,5),round(high,5)],
                    opposition=reach,release=release,
                    ids=self.ids[active].tolist(),frames=[r[0] for r in frames],
                    offsets=[r[1][active].round(8).ravel().tolist() for r in frames])


def generate(path, *, include_grips=False):
    g=GLB(path)
    result={}
    skins={}
    for side in ("l","r"):
        hand=Hand(g,side)
        skin=Skin(g,hand)
        skins[side]=skin
        clips={}
        for key in TITLES:
            clip=skin.clip(key)
            if key=="Fist" and clip['unresolved']:
                for extra,release,curl in [(.6,0.,1.),(.55,.55,.94),(.55,.55,1.),(.55,.7,1.)]:
                    clip=skin.clip(key,extra,release,curl)
                    if not clip['unresolved']:break
            if key=="Thumb" and clip['unresolved']:
                clip=skin.clip(key,index_curl=.91)
            print(side,key,clip['raw'],clip['unresolved'],clip['mm'],clip['gap'],len(clip['ids']),flush=True)
            clips[key]=clip
        result[side]=dict(clips=clips,bones=hand.names,part=skin.part,primitive=skin.number,
                          basis=np.array(hand.basis).T.ravel().tolist(),center=list(hand.center),width=hand.width)
    titles={k:label for k,label in TITLES.items()
            if all(not side["clips"][k]["unresolved"] and
                   (k!="Pinch" or .1<=side["clips"][k]["gap"]<=1.)
                   for side in result.values())}
    for side in result.values():
        side["clips"]={k:clip for k,clip in side["clips"].items() if k in titles}
    report=dict(asset=g.sha,sides=result,titles=titles,
                held=[label for key,label in TITLES.items() if key not in titles])
    if include_grips:
        from tools.geometry import grasp
        return grasp.pack(report,grasp.generate(g,skins=skins))
    return report


if __name__=="__main__":
    path,out=sys.argv[sys.argv.index("--")+1:]
    data=generate(Path(path),include_grips=True)
    Path(out).write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf8')
