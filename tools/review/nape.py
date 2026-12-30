"""이미 내보낸 두 전신의 목 뒤를 같은 투영에서 비교한다. GLB는 Y가 위, -Z가 뒤다."""
import numpy as np
from scripts.base import need, read
from tools.geometry.nape import summarize


VIEWS = (
    ("뒷목", 180, "base", "neutral"), ("뒤 사선", 135, "base", "neutral"),
    ("반대 사선", -135, "base", "neutral"), ("아래에서", 157, "base", "neutral"),
    ("모발 끝", 180, "worn", "neutral"), ("옷깃", -128, "worn", "neutral"),
    ("숙임", 115, "base", 17), ("젖힘", -112, "base", 49),
    ("왼 기울임", 174, "base", 81), ("오른 기울임", -174, "base", 113),
    ("좌회전", 160, "base", 145), ("우회전", -160, "base", 177),
    ("숙임 착장", 136, "worn", 17), ("젖힘 착장", -136, "worn", 49),
)


def sample(triangles, levels, x):
    """XZ 피부 광선과 삼각형의 교점 중 가장 뒤의 깊이를 택한다. 단위는 mm다."""
    a,b,c = triangles.transpose(1,0,2)
    u,v = b-a,c-a
    det = u[:,0]*v[:,1]-v[:,0]*u[:,1]
    candidates = ((triangles[:,:,0].min(1) <= x+.0002) &
                  (triangles[:,:,0].max(1) >= x-.0002) & (abs(det)>1.e-9))
    a,u,v,det = (t[candidates] for t in (a,u,v,det))
    if not len(a):
        return np.full(len(levels), -np.inf)
    p,q=x-a[:,0], np.asarray(levels)[:,None]-a[:,1]
    s=(p*v[:,1]-q*v[:,0])/det
    t=(q*u[:,0]-p*u[:,1])/det
    depth=-(a[:,2]+u[:,2]*s+v[:,2]*t)
    valid=(s>=-1.e-5)&(t>=-1.e-5)&(s+t<=1.00001)&(depth>1.)
    return np.where(valid,depth,-np.inf).max(1)


def traces(g, parts, spec):
    levels=spec['height_mm']
    out=[]
    for name in parts:
        p,f=g.surface(name)[:2]
        surface=p.astype(float)*1000.
        keep=(surface[:,2]<5.) & (surface[:,1]>=min(levels)-48.) & (surface[:,1]<=max(levels)+48.)
        tri=surface[f[keep[f].any(axis=1)]]
        out.append(np.array([sample(tri,levels,x) for x in spec["traces_mm"]]).T)
    return np.maximum.reduce(out)


def compare(folder,old,new):
    spec=read(folder,"source/nape.json")
    role=read(folder,"plan.json")["integration"]
    body=role["body_skin"]
    src=traces(old,[body],spec)
    dst=traces(new,[body,role['face_skin']],spec)
    previous=summarize(spec,src)
    current=summarize(spec,dst)
    height=np.array(spec['height_mm'])
    return dict(earlier=previous,release=current,rows=len(height),lines=len(spec['traces_mm']),
                camera=[0.,float(.001*height[19]),-.018],
                earlier_sha=old.sha,release_sha=new.sha,
                center_mm=np.column_stack((height,src[:,0],dst[:,0])).round(3).tolist())


def pose_at(g,frame):
    if isinstance(frame,str):
        return {}
    i,=[i for i,c in enumerate(g.doc["animations"]) if c["name"]=="Yoga"]
    lo=min(float(g.array(s["input"])[0,0]) for s in g.doc["animations"][i]["samplers"])
    return dict(animation=i,seconds=lo+(int(frame)-1)/24.)


def section_roles(original,body,face,cut,top):
    """기존 해부학 단면의 역할과 높이를 유지한다. 기울어진 목 절단띠만 몸 쪽으로 옮긴다."""
    from copy import deepcopy
    rows=deepcopy(original)
    need(0.<cut<=top and face!=body,"분리된 목과 두상 역할이 필요합니다.")
    neck_rank=0
    for q in rows:
        if q["part"]!=body:
            continue
        if q["id"] in ("Top","Jaw","Crown","Forehead","Skull","Cheek"):
            need(q["center_m"][2]-q.get("step_mm",5)*.001>top,
                 "두상의 단면이 목 경계를 가로지릅니다. "+q['id'])
            q["part"]=face
        elif q["id"] in ("Nape","Throat","UpperNeck","Neck"):
            margin=max(.011,.001*q.get("step_mm",5)+.004)+.015*neck_rank
            q["center_m"][2]=min(q["center_m"][2],cut-margin)
            neck_rank+=1
        else:
            need(q["center_m"][2]+q.get("step_mm",5)*.001 < cut,
                 "목보다 높은 단면의 부품 확인 "+q["id"])
    return rows


def contours(g, rows):
    """같은 높이 및 위·아래 이웃을 선발 이전의 시범과 실제 GLB에서 살핀다."""
    from scripts.appearance.sections import contour,to_gl
    checks={}
    for row in rows:
        center=to_gl(row["center_m"])
        step=row.get('step_mm',5)*.001
        key=row["part"]
        p,f=g.surface(key)
        triples=[]
        for offset in (-step,0.,step):
            target=center.copy()
            target[1]+=offset
            triples.append(contour(p,f,target)["samples"])
        checks[row["id"]]=dict(part=key,z_m=center[1],samples=triples)
    return checks
