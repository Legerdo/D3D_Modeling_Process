"""실제 인사 클립의 양안 홍채 표면과 눈꺼풀을 정면에서 분리한다."""
import numpy as np
from scripts.appearance import motion
from scripts.appearance.glb import GLB
from scripts.base import need,read
from scripts.gaze.states import inspect
from . import assets


def front_gap(triangles,targets):
    """삼각형과 정면 정사영 광선의 교점이 표본보다 얼마나 앞에 있는지 mm로 반환한다."""
    high=targets[:,:2].max(0)
    low=targets[:,:2].min(0)
    q=triangles
    valid=(q[:,:,2].max(1)>=targets[:,2].min()-.02)
    for j in (0,1):
        valid&=(q[:,:,j].min(1)<=high[j])&(q[:,:,j].max(1)>=low[j])
    a,b,c=q[valid].transpose(1,0,2)
    u,v=b-a,c-a
    det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    keep=np.abs(det)>1.e-10
    a,u,v,det=(t[keep] for t in (a,u,v,det))
    p=targets[:,None,:]-a
    t=(p[:,:,0]*v[:,1]-p[:,:,1]*v[:,0])/det
    s=(u[:,0]*p[:,:,1]-u[:,1]*p[:,:,0])/det
    inside=(s>=-1.e-7)&(t>=-1.e-7)&(t+s<=1.+1.e-7)
    z=t*u[:,2]+s*v[:,2]-p[:,:,2]
    return np.max(np.where(inside,z,0.),axis=1,initial=0.)


def iris_vertices(ball,center,eye,half):
    """본의 위치만 보지 않고 홍채 중심과 동공 주변, 양옆 가장자리의 실제 정점을 고른다."""
    angles=np.arange(8)*np.pi/4
    near=np.arange(2)*np.pi
    edge=np.concatenate((near,near+np.pi/6,near-np.pi/6))
    ring=lambda a:np.column_stack((np.cos(a),np.sin(a)))
    uv=np.vstack((np.zeros((1,2)),ring(angles)*.52,ring(edge)*.85))
    target=1000.*np.array(eye["iris_xz_m"])+np.asarray(half)*uv
    front=np.flatnonzero(ball[:,2]>center[2])
    index=front[np.argmin(np.sum((ball[front,:2]-target[:,None,:])**2,axis=-1),axis=1)]
    need(len(set(index))==len(uv) and np.linalg.norm(ball[index[0],:2]-target[0])<.02,
         "홍채 가림 표본을 정점에 연결할 수 없습니다.")
    need(np.max(np.linalg.norm((ball[index,:2]-target)/np.asarray(half),axis=1))<.08,
         "홍채 둘레를 판독할 수 있는 실제 정점이 부족합니다.")
    return index


def _posed(asset,name,mats,weights):
    part=[]
    for p in asset.parts[name]:
        w=dict(zip(p.targets,weights.get(str(p.node),[]),strict=True))
        part.append(asset.sample(p,w,matrices=asset.transform_for(p.node,mats),normals=False)[0])
    return np.vstack(part)*1000.


def _ranges(values):
    runs=[]
    for i in values:
        if runs and i==runs[-1][1]+1:
            runs[-1][1]=i
        else:
            runs.append([i,i])
    return runs


def measure(folder,g):
    plan=read(folder,"plan.json")["gaze"]
    config=read(folder,"source/optics.json")
    name=config["clip"]
    _,nodes=inspect(g,plan)
    clip,=[i for i,act in enumerate(g.doc["animations"]) if act["name"]==name]
    times=[g.array(s["input"]).ravel()for s in g.doc["animations"][clip]["samplers"]]
    start=min(t[0]for t in times)
    count=round((max(t[-1]for t in times)-start)*24)+1
    need(2<=count<=1000,"인사 프레임 수를 확인하세요.")
    names=sorted(set(plan["lids"])|set(plan["skin"]))
    faces={n:g.surface(n)[1].astype(int)for n in names}
    eyes={}
    for side,eye in plan["eyes"].items():
        part=eye["part"]
        rest,tri=g.surface(part)
        center=g.matrices[nodes[side]][:3,3]*1000.
        idx=iris_vertices(rest*1000.,center,eye,config["iris"])
        from scripts.fullbody import eye_part
        lid=eye_part(config,side)
        channels=plan["lids"][lid][side]["blink"]
        panel=g.parts[lid][0]
        eyes[side]=dict(key=part,tri=tri,points=idx,home=g.matrices[nodes[side]],rest=rest[idx]*1000.,
            socket=str(panel.node),slots=[list(panel.targets).index(c)for c in channels],samples=[])
    for i in range(count):
        mats,weights=motion.state(g,dict(animation=clip,seconds=float(start)+i/24))
        wall=np.vstack([_posed(g,k,mats,weights)[faces[k]]for k in names])
        for side,obj in eyes.items():
            actual=_posed(g,obj["key"],mats,weights)
            target=actual[obj["points"]]
            transform=mats[nodes[side]]@np.linalg.inv(obj["home"])
            expect=obj["rest"]@transform[:3,:3].T+transform[:3,3]*1000.
            delta=np.linalg.norm(target-expect,axis=1)
            self_gap=front_gap(actual[obj["tri"]],target)
            skin=front_gap(wall,target)
            slots=obj["slots"]
            closed=sum(weights[obj["socket"]][n]*(j+1)/len(slots)for j,n in enumerate(slots))
            obj["samples"].append(dict(frame=i+1,blink=round(float(closed),5),rigid_mm=round(float(delta.max()),6),
                self_mm=round(float(self_gap.max()),5),blocked=[int(v)for v in np.flatnonzero(skin>.01)]))
    result={}
    for side,obj in eyes.items():
        rows=obj["samples"]
        opened=[r for r in rows if r["blink"]<=.1]
        need(opened,"눈을 뜬 인사 표본이 없습니다.")
        # 정면에서 시선이 옆으로 크게 돌아가면 자기 가림도 있을 수 있다. 진단으로만 기록한다.
        result[side]=dict(samples=rows,open_frames=len(opened),
          closed=_ranges([r["frame"]for r in rows if r["blink"]>=.98]),
          center_hidden=_ranges([r["frame"]for r in opened if 0 in r["blocked"]]),
          smallest_window=min(15-len(r["blocked"])for r in opened),
          max_surface_mm=max(r["self_mm"]for r in opened),max_rigid_mm=max(r["rigid_mm"]for r in rows))
    return dict(asset=g.sha,clip=name,frames=count,eyes=result,
          scope="인사 정면 정사영. 홍채 중심과 두 둘레 15점의 자체 가림 및 피부·눈꺼풀과 속눈썹의 가림을 분리한다. 옷·머리카락은 착장과 소체에서 따로 판독한다.")


def events(trace):
    """눈을 감아야 하는 순간과 재개방 후의 관찰 시점을 나눈다. 화면의 프레임은 1부터 센다."""
    eyes=trace["eyes"]
    left,right=([s["blink"] for s in eyes[k]["samples"]]for k in ("L","R"))
    result=[]
    for a,b in _ranges([i for i,(l,r) in enumerate(zip(left,right,strict=True))if max(l,r)>=.98]):
        frame=(a+b)//2
        l,r=left[frame],right[frame]
        if min(l,r)>=.9:
            label="깜빡임"
        elif min(l,r)<=.2:
            label=("왼눈" if l>r else "오른눈")+" 윙크"
        else:
            label=("왼눈" if l>r else "오른눈")+" 감기"
        result.append((label+" "+str(frame+1),frame))
        if min(l,r)<=.2:
            j=next((k for k in range(b+1,len(left)) if max(left[k],right[k])<=.01),None)
            if j is not None:
                result.append(("다시 뜸 "+str(j+1),j))
    return result


def current(key):
    folder,_,_,glb=assets.delivery(key)
    return measure(folder,GLB(glb))
