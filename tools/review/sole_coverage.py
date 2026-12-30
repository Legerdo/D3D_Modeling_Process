"""신발의 아래쪽에서 피부에 먼저 닿는 광선을 찾는다. 접지 높이와 삼각형 교차를 대신하지 않는다."""
import numpy as np

from scripts.appearance import motion
from scripts.appearance.contract import selection
from scripts.base import need, read
from scripts.fullbody import roles
from tools.geometry.projection import raster
from . import assets, pose_batch


def _depth(meshes, lo, width, height, pitch):
    # GLB의 +Y는 위쪽이다. XZ의 양의 부호는 밑창의 아래쪽으로 향하는 면에 해당한다.
    nearest=np.full((height,width),np.inf)
    for points,faces,double in meshes:
        if not len(faces):
            continue
        q=np.column_stack(((points[:,[0,2]]-lo)/pitch,points[:,1]))
        d,ids,_=raster(q,faces,width,height,cull=0 if double else -1)
        np.minimum(nearest,np.where(ids>=0,d,np.inf),out=nearest)
    return nearest


def project(target, cover, *, pitch=1.):
    """같은 발의 국소 좌표(mm)만 대조한다. 원근·재질 투명도·질감은 실제 화면에서 확인한다."""
    need(.2<=pitch<=5 and target and cover,"발과 신발의 실제 삼각형·검사 해상도를 확인하세요.")
    xy=np.vstack([points[np.unique(faces),:][:,[0,2]] for points,faces,_ in target if len(faces)])
    lo=xy.min(axis=0)-pitch
    width,height=map(int,np.ceil((xy.max(axis=0)-lo)/pitch)+1)
    inside=_depth(target,lo,width,height,pitch)
    foot=np.isfinite(inside)
    inner=foot.copy()
    for axis in (0,1):
        for step in (-1,1):
            inner &= np.roll(foot,step,axis=axis)
    need(inner.any(),"피부가 보이는 발 아래쪽의 검사 표본이 없습니다.")
    sole=_depth(cover,lo,width,height,pitch)
    exposed=foot & ((~np.isfinite(sole)) | (sole>inside))
    central=inner & exposed
    blocked=foot & ~exposed
    margin=(inside[blocked]-sole[blocked])
    return dict(samples=int(foot.sum()),exposed=int(exposed.sum()),inner_exposed=int(central.sum()),
                visible_pct=round(100.*exposed.sum()/foot.sum(),4),
                minimum_cover_mm=round(float(margin.min()),5) if len(margin) else None,
                pitch_mm=pitch,review=bool(exposed.any()))


def _pose(g, name, number):
    if name is None:
        return motion.state(g,{})
    index=[i for i,m in enumerate(g.doc.get("animations",[])) if m.get("name")==name]
    need(len(index)==1, "밑면을 볼 저장 동작이 없거나 중복됩니다.")
    clip=g.doc["animations"][index[0]]
    tables=[g.array(t["input"]).ravel()for t in clip["samplers"]]
    low=min(float(x[0])for x in tables)
    high=max(float(x[-1])for x in tables)
    need(type(number) is int and 1<=number<=1+round(24*(high-low)), "검사할 프레임은 1부터 시작합니다.")
    return motion.state(g,dict(animation=index[0],seconds=min(low+(number-1)/24.,high)))


def measure(g, plan, cfg, *, shoes=None, poses=(), pitch=1.):
    role=roles(plan,cfg)
    body=role["body_skin"]
    cover=shoes or role.get("footwear",{}).get("hide") or (cfg.get("grounding") or {}).get("parts")
    worn=set(selection(plan,cfg)[0]["worn"])
    need(cover and len(cover)==len(set(cover)) and body not in cover and
         {body,*cover}<=worn and {body,*cover}<=g.parts.keys(),
         "피부와 구분한 착장 신발 부품을 등록하세요. 신발이 없는 맨발은 적용 대상이 아닙니다.")
    bones={}
    for side in ("l","r"):
        hits=[i for i,v in enumerate(g.nodes)if v.get("name")=="foot_"+side]
        need(len(hits)==1,"좌우 발목 본 확인이 필요합니다.")
        bones[side]=hits[0]
    middle=np.mean([g.matrices[i][0,3]for i in bones.values()])
    need(g.matrices[bones['l']][0,3]>middle,"중립의 좌우 발 방향을 확인하세요.")
    geometry={s:{k:[]for k in (body,*cover)}for s in bones}
    transparent=set()
    for key in (body,*cover):
        points=g.surface(key)[0]
        start=0
        for part in g.parts[key]:
            tris=part.triangles.astype(np.int64)+start
            start+=len(part.xyz)
            attrs=part.primitive
            mat=g.doc["materials"][attrs["material"]] if "material" in attrs else {}
            if mat.get("alphaMode","OPAQUE")!="OPAQUE":
                transparent.add(key)
            left=points[tris,0].mean(1)>middle
            for s,which in (("l",left),("r",~left)):
                if key==body:
                    which=which & (points[tris,1].max(1) <= g.matrices[bones[s]][1,3])
                if which.any():
                    geometry[s][key].append((tris[which],bool(mat.get("doubleSided",False))))
    result=[]
    for name,number in [(None,0),*poses]:
        state=_pose(g,name,number)
        frame=pose_batch.Frame(g,state)
        record=dict(action=name,frame=number,feet={})
        for side,bone in bones.items():
            # 되돌리는 것은 발목의 강체 운동뿐이다. 발가락·원단·밑창이 서로 어긋난 변위는 남긴다.
            m=g.matrices[bone] @ np.linalg.inv(state[0][bone])
            skin=[]
            parts=[]
            for key,groups in geometry[side].items():
                if not groups:
                    continue
                verts=frame.surface(key)
                pos=(verts@m[:3,:3].T+m[:3,3])*1000.
                dest=skin if key==body else parts
                dest.extend((pos,f,double) for f,double in groups)
            record["feet"][side]=project(skin,parts,pitch=pitch)
        result.append(record)
    review=bool(transparent or any(v["review"] for row in result for v in row["feet"].values()))
    return dict(asset=g.sha,body=body,shoes=cover,poses=result,review=review,
                material_review=sorted(transparent),scope="양쪽 발목 아래 피부와 착장 신발의 밑면 깊이 비교. 노출 의도와 가림은 실제 화면에서 판독.")


def check(arg, *, shoes=None, poses=(), pitch=1.):
    folder,p,_,asset=assets.delivery(arg)
    g=pose_batch.ReviewAsset(asset)
    return measure(g,p,read(folder,"appearance.json"),shoes=shoes,poses=poses,pitch=pitch)
