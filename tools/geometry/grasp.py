"""손바닥 좌표에서 검사하는 파지용 표본. 길이는 mm다."""
import sys
from pathlib import Path
import json
import numpy as np
from mathutils import Quaternion
from mathutils.bvhtree import BVHTree

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.geometry.hand_pose import Hand,Skin,GLB,DIGITS
from tools.geometry.finger_fit import unit,separation,tip_rotations,palm_support,ring_frame

OBJECTS={"Ball":("작은 공",23,0),"Basket":("농구공",120,0),"Cup":("컵",36,72),"Rod":("봉",15,105)}


class Grip:
    def __init__(self,g,side,skin=None):
        self.hand=Hand(g,side) if skin is None else skin.hand
        if self.hand.side!=side:
            raise ValueError("공용 손의 좌우가 바뀌었습니다.")
        self.skin=Skin(g,self.hand) if skin is None else skin
        self.axes=np.array(self.hand.local)
        self.origin=np.array(self.hand.center)*1000
        self.scale=self.hand.width*1000/68
        self.open=self.hand.rotations("Open")
        self.close=self.hand.rotations("Fist")
        f=self.skin.faces
        self.edges=np.unique(np.sort(np.vstack([f[:,(0,1)],f[:,(1,2)],f[:,(2,0)]]),1),axis=0)

    def local(self,p):
        return (p-self.origin)@self.axes.T

    def sample(self,row):
        return self.local(self.skin.sample(row)[0])

    def interpolate(self,a,b,weights):
        return [x.slerp(y,float(weights[i//3])) for i,(x,y) in enumerate(zip(a,b))]

    def radial(self,p,center,height):
        # 원통 축에 수직인 면으로 투영한 피부 모서리의 최단 거리.
        if not height:
            tree=BVHTree.FromPolygons(p.tolist(),self.skin.faces.tolist(),all_triangles=True)
            hit,_,face,d=tree.find_nearest(center)
            return d,face
        a,b=p[self.edges,1:].transpose(1,0,2)
        ab=b-a
        t=np.clip(((center[1:]-a)*ab).sum(1)/np.maximum((ab*ab).sum(1),1.e-12),0.,1.)
        dist=np.linalg.norm(a+t[:,None]*ab-center[1:],axis=1)
        return np.min(dist),self.edges[dist.argmin()]

    def start(self,name):
        _,r,h=OBJECTS[name]
        x,y={"Ball":(20,5),"Basket":(-3,-9),"Cup":(6,9),"Rod":(-3,-3)}[name]
        c=np.array([x*self.scale,y*self.scale,0.])
        p=self.sample(self.open)
        if name=="Basket":
            support=palm_support(p,self.skin.tags,self.hand.width*1000.,r)
            if support is not None:
                return support
        # 물체를 펼친 손의 표면까지 접근시킨다.
        lo=0.
        hi=r+125.
        for _ in range(16):
            c[2]=(hi+lo)/2
            if self.radial(p,c,h)[0]<r+.45:lo=c[2]
            else:hi=c[2]
        c[2]=hi
        return c

    def wrap(self,name):
        _,r,h=OBJECTS[name]
        c=self.start(name)
        active=np.zeros(15)
        stop=np.ones(15)
        if name=='Ball':
            c+=np.array([0,-5,9.])
            stop[6:12]=.48
        if name=='Cup':c[2]+=2.
        if name=='Rod':c[2]+=1.5
        ids=[np.flatnonzero(np.isin(self.skin.a[np.arange(len(self.skin.a)),self.skin.w.argmax(1)],[self.skin.labels.index(k) for k in self.hand.names[j:3*(j//3+1)]])) for j in range(15)]
        first,last=self.open.copy(),self.close.copy()
        if name in ("Cup","Rod"):
            first[12:]=self.hand.rotations("Open",thumb_shape=[
                (.75,.10,.66),(.48,.04,.88),(.31,.24,.92)])[12:]
            last[12:]=self.hand.rotations("Open",thumb_shape=[
                (.64,.26,.73),(.06,.67,.74),(-.74,.66,-.10)])[12:]
        def posed(x):return [a.slerp(b,float(t)) for a,b,t in zip(first,last,x)]
        def distances(amount):
            p=self.sample(posed(amount))
            d=p-c
            if h:d[:,0]=np.maximum(np.abs(d[:,0])-h,0.)
            dist=np.linalg.norm(d,axis=1)-r
            return np.array([dist[i].min() for i in ids])
        for base in [0,1,2]:
            current=np.arange(15)%3>=base
            a=active.copy()
            b=np.where(current,stop,active)
            for _ in range(12):
                mid=(a+b)/2
                gap=distances(mid)
                good=np.repeat(gap[base::3]>=.7,3)
                a=np.where(good,mid,a)
                b=np.where(good,b,mid)
            active=a
        row=posed(active)
        p=self.sample(row)
        return c,row,first


    def precision(self,name):
        thick=1. if name=="Card" else 10.
        lo,hi=-1.45,.95
        for _ in range(14):
            reach=(lo+hi)/2
            row=self.hand.rotations("Pinch",reach)
            p=self.sample(row)
            a=p[self.skin.distal["thumb"]]
            b=p[self.skin.distal["index"]]
            gap,normal,center=separation(a,b)
            if gap>thick+.82:lo=reach
            else:hi=reach
        row=tip_rotations(self.skin,row,thick+1.25)
        p=self.sample(row)
        _,normal,center=separation(p[self.skin.distal["thumb"]],p[self.skin.distal["index"]])
        direction=np.array([1.,.30,.45])
        if np.linalg.norm(np.cross(normal,direction))<.1:
            direction=np.eye(3)[np.argmin(abs(normal))]
        outward=unit(direction-normal*(normal@direction))
        side=np.cross(normal,outward)
        if name=="Card":
            # 판 모서리를 집어 긴 변이 다른 손가락을 지나가지 않게 한다.
            return center+outward*41-side*17,np.array([normal,outward,side]).T,row
        return center+outward*57,np.array([outward,side,normal]).T,row

    def frames(self,name):
        identity=np.eye(3)
        if name in WRAPS:
            center,end,first=self.wrap(name)
            axes=identity
        elif name in ("Card","Pen"):
            center,axes,end=self.precision(name)
        else:
            end=self.interpolate(self.open,self.close,[.32,.74,.79,.87,.11])
            p=self.sample(end)
            tip=p[self.skin.distal["index"]].mean(0)
            anchor,axes=ring_frame(p[self.skin.tags=="index"],p[self.skin.tags=="middle"],
                                   tip,OBJECTS[name][1])
        frames=[]
        for i in range(25):
            t=i/24
            t=t*t*(3-2*t)
            if name=="Guard":
                # 이웃 손가락을 먼저 접고 고리와 검지를 같은 축에서 접근시킨다.
                curl=min(1.,t/.48)
                row=self.interpolate(self.open,end,[min(1.,t/.34),curl,curl,curl,t])
                center=anchor+max(0.,1.-max(0.,t-.32)/.64)*axes[:,0]*45.
            else:
                if name in ("Cup","Rod"):
                    row=self.interpolate(self.open,end,[t]*5)
                    u=min(1.,t/.4)
                    middle=self.interpolate(self.open,first,[u]*5)
                    row[12:]=self.interpolate(middle,end,[max(0.,(t-.4)/.6)]*5)[12:]
                else:
                    row=self.interpolate(self.open,end,[t]*5)
            point=center.copy()
            if name in ("Cup","Rod","Basket"):
                point[2]+=max(1.-t/.68,0.)**2*26.
            elif name in ("Card","Pen"):
                point+=axes[:,1 if name=="Card" else 0]*(1.-t)*65.
            frames.append((row,t,point,axes.copy()))
        return frames

    def verify(self,name):
        frames=self.frames(name)
        clip=self.skin.correct([(row,t) for row,t,_,_ in frames])
        pts,tri=mesh(name)
        centers=[];basis=[];conflict=[];nearest={}
        for i,(row,_,center,axes) in enumerate(frames):
            p,m=self.skin.sample(row)
            ids=self.skin.ids.searchsorted(clip['ids'])
            if len(ids):p[ids]+=np.einsum("nij,nj->ni",m[ids],np.array(clip["offsets"][i]).reshape(-1,3))*1000
            p=self.local(p)
            centers.append(center.round(5).tolist())
            basis.append(axes.T.ravel().tolist())
            obj=pts@axes.T+center
            target=BVHTree.FromPolygons(obj.tolist(),tri,all_triangles=True)
            skin=BVHTree.FromPolygons(p.tolist(),self.skin.faces.tolist(),all_triangles=True)
            pairs=skin.overlap(target)
            if pairs:
                conflict.append([i,len(pairs)])
            if i==24:
                for tag in (*DIGITS,"hand"):
                    group=p[self.skin.tags==tag]
                    if len(group):nearest[tag]=round(min(target.find_nearest(x)[3] for x in group.tolist()),3)
        clip.update(prop=name,centers=centers,axes=basis,conflict=conflict,nearest=nearest)
        return clip


WRAPS=tuple(OBJECTS)
OBJECTS.update(Card=("카드",.5,43),Pen=("필기구",5,72),Guard=("검지 걸기 · 방아쇠울 모형",14.5,3))


def mesh(name):
    _,r,h=OBJECTS[name]
    if name=="Card":
        v=np.array([[x,y,z] for x in [-r,r] for y in [-h,h] for z in [-27,27]])
        sides=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(1,5,7,3),(0,2,6,4)]
        return v,[[a,b,c] for a,b,c,d in sides for a,b,c in ((a,b,c),(a,c,d))]
    if name=="Cup":
        profile=[(-h,.01),(-h,r-3),(-h+3,r),(h,r),(h,r-2.8),(-h+5,r-2.8),(-h+5,.01)]
    elif name=="Guard":
        profile=[(-3,r+1),(-3,r+4),(-2,r+5),(2,r+5),(3,r+4),(3,r+1),(2,r),(-2,r),(-3,r+1)]
    elif h:
        profile=[(-h,.01),(-h,r*.88),(-h+2,r),(h-2,r),(h,r*.88),(h,.01)]
    else:
        profile=[(r*np.sin(a),r*np.cos(a)) for a in np.linspace(-np.pi/2+.00001,np.pi/2-.00001,33)]
    n=64
    verts=np.array([[x,y*np.cos(a),y*np.sin(a)] for x,y in profile for a in np.arange(n)*2*np.pi/n])
    tri=[]
    for k in range(len(profile)-1):
        for i in range(n):
            a=k*n+i;b=k*n+(i+1)%n
            tri.extend([[a,b,b+n],[a,b+n,a+n]])
    return verts,tri



def generate(g,*,skins=None):
    results={}
    for side in ("l","r"):
        grip=Grip(g,side,None if skins is None else skins[side])
        clips={}
        for key in OBJECTS:
            c=grip.verify(key)
            clips[key]=c
            print(side,key,c["unresolved"][:2],c["conflict"][:2],c["nearest"],flush=True)
        results[side]=clips
    return results



def pack(data,results):
    # 검지 고리는 접촉 이외에 진입과 이탈의 전 구간을 같은 표본으로 확인한다.
    required={"Ball":("thumb","index","middle"),"Basket":(*DIGITS,"hand"),
              "Cup":DIGITS,"Rod":DIGITS,"Card":("thumb","index"),
              "Pen":("thumb","index"),"Guard":("index",)}
    data["objects"]={}
    for name,(label,r,h) in OBJECTS.items():
        samples=[v[name] for v in results.values()]
        if any(c["unresolved"] or c["conflict"] or
               any(c["nearest"].get(d,1.e6)>2 for d in required[name]) for c in samples):
            data["held"].append(label)
            continue
        points,faces=mesh(name)
        data["objects"][name]=dict(vertices=points.round(5).ravel().tolist(),faces=np.array(faces).ravel().tolist(),
                                   radius=r,height=h)
        data["titles"][name]=label
        for s in data["sides"]:
            data["sides"][s]["clips"][name]=results[s][name]
    return data


if __name__=="__main__":
    src,dest=sys.argv[-2:]
    g=GLB(Path(src))
    result=generate(g)
    Path(dest).write_text(json.dumps(result,allow_nan=False,separators=(',',':')),encoding='utf8')
