"""전신·두상·의상 작업에서 원형 등록, 내보낸 메시의 키와 이음 및 비용을 확인한다."""
from pathlib import Path
import numpy as np

from scripts import fullbody
from scripts.base import need,read,sha,job
from scripts.appearance.glb import GLB
from . import assets,orbital


def _rim(g,name,selection,origin):
    xyz=g.surface(name)[0]
    bones=[]
    for part in g.parts[name]:
        need(part.skin is not None and part.normals is not None,name+"의 스킨과 법선 필요")
        indices,weights,labels=part.skin
        bones.extend({labels[int(k)]:float(v) for k,v in zip(row,w,strict=True) if v>0}
                     for row,w in zip(indices,weights,strict=True))
    n=np.vstack([g.sample(piece)[1] for piece in g.parts[name]])
    need(len(xyz)==len(origin)==len(bones),"목의 원래 정점이나 본 대응 누락 "+name)
    groups=[np.flatnonzero(origin==v)for v in selection]
    need(groups and all(len(t) for t in groups),"목 연결의 실제 정점 누락 "+name)
    color=np.vstack([g.array(p.primitive["attributes"]["COLOR_0"])[:,:3] for p in g.parts[name]])
    need(len(color)==len(xyz) and np.isfinite(color).all(),"접합부 정점색 누락")
    worst=0.
    for key in ("Bare","RestoreFeet","ShoeOff","SoleLower_L","SoleLower_R","SoleRaise_L","SoleRaise_R"):
        if key in g.parts[name][0].targets:
            rest=g.surface(name)[0]
            moved=np.vstack([g.sample(p,{key:1.},normals=False)[0] for p in g.parts[name]])
            ids=np.concatenate(groups)
            worst=max(worst,float(np.linalg.norm((moved-rest)[ids],axis=1).max()*1000.))
    return groups,xyz,n,bones,color,worst


def join(g,config,role,path):
    links=[s for s in config['seams']if s['id']==role['link']]
    need(len(links)==1,"연결 고리 ID 일치 확인")
    seam=links[0]
    def take(which,data):
        part=seam[which]["part"]
        return _rim(g,part,seam[which]["vertices"],data[part+"__vertex"])
    with np.load(path,allow_pickle=False)as data:
        u,x,n,b,c,dx=take("a",data)
        v,y,m,q,d,dy=take("b",data)
    error=dict(position_mm=0.,light_deg=0.,weight=0.,color=0.,body_key_mm=max(dx,dy))
    count=0
    for i,j in zip(u,v,strict=True):
        for a in i:
            for s in j:
                count+=1
                gap=max((abs(b[a].get(z,0.)-q[s].get(z,0.)) for z in b[a].keys()|q[s].keys()),default=0.)
                cosine=n[a].astype(float)@m[s].astype(float)/(np.linalg.norm(n[a].astype(float))*np.linalg.norm(m[s].astype(float)))
                need(np.isfinite(cosine),"목 연결의 영벡터 조명 법선")
                error['position_mm']=max(error['position_mm'],float(np.linalg.norm(x[a]-y[s])*1000))
                error['weight']=max(error['weight'],gap)
                error['light_deg']=max(error['light_deg'],float(np.degrees(np.arccos(np.clip(cosine,-1.,1.)))))
                error['color']=max(error['color'],float(np.max(abs(c[a]-d[s]))))
    need(count>=len(u)>2 and error["position_mm"]<=seam['max_mm'] and
         error["body_key_mm"]<.001 and error['weight']<1.e-5,"목 경계가 변형되거나 분담이 다릅니다. "+str(error))
    return dict(ring=len(u),tested=count,peak=error,interpretation="법선 각도와 선형 RGB는 같은 조명의 실제 이음 사진과 함께 판단한다.")


def inventory(folder,g,capture):
    role=fullbody.validate(folder)
    cfg=read(folder,"appearance.json")
    source=read(capture,"measurements.json")["inventory"]["parts"]
    need(set(source)==set(g.parts),"내보내기 전후 메시 누락")
    sizes={name:v['vertices']for name,v in source.items()}
    stats=fullbody.estimate(g,sizes,role['shape_budget'])
    need(all(d["uv"]for d in stats["meshes"].values()),"전신 이식 부위 UV 누락")
    return dict(estimate=stats,join=join(g,cfg,role,capture/"appearance/mapping.npz"),
                orbit=orbital.assess(g,read(folder,"plan.json")))


def fitting_roles(plan, appearance, role):
    """분리 전 몸을 참조한 머리 장착물을 찾아 축 회전과 복합 자세의 범위를 구분한다."""
    body,face=role["body_skin"],role["face_skin"]
    contacts={frozenset(row["parts"])for row in appearance["contacts"]}
    report=[]
    for row in plan["quality"]["fits"]:
        if not {"head","neck_01"}.intersection(row["bones"]) or body not in row["inside"]:
            continue
        missing=[p for p in row["shell"] if frozenset([p,face]) not in contacts]
        report.append(dict(id=row["id"],part=face,single_axis=face in row["inside"],
                           missing_combined=missing))
    return report


def sock_passages(plan):
    """등록 경로가 신발을 벗을 때의 기준면 밑으로 이어지는지 F0에서 표시한다."""
    config=plan["integration"]["footwear"]
    socks=set(config["socks"])
    result=[]
    if not socks:
        return result
    floor=np.asarray(config["floor_profile"],float)
    need(floor.ndim==2 and floor.shape[1]==2 and len(floor)>=2 and
         np.isfinite(floor).all() and np.all(np.diff(floor[:,0])>0),
         "신발 접지선의 좌표와 순서를 확인하세요.")
    for row in plan["quality"]["fits"]:
        labels=sorted(socks.intersection(row["shell"]))
        if not labels or "path_m" not in row:
            continue
        path=np.asarray(row["path_m"],float)
        need(path.ndim==2 and path.shape[1]==3 and len(path)>=2 and np.isfinite(path).all(),
             "발목 통로 좌표 오류 "+row["id"])
        # 경로와 지지선은 구간마다 직선이다. 끝점 외에는 기울기가 바뀌는 위치만 읽는다.
        points=[path]
        for left,right in zip(path,path[1:]):
            if left[1]==right[1]:
                continue
            u=(floor[:,0]-left[1])/(right[1]-left[1])
            middle=u[(u>0.) & (u<1.)]
            if len(middle):
                points.append(left+middle[:,None]*(right-left))
        p=np.vstack(points)
        margin=p[:,2]-np.interp(p[:,1],floor[:,0],floor[:,1])
        idx=int(np.argmin(margin))
        result.append(dict(id=row["id"],socks=labels,lowest_m=p[idx].tolist(),
                           margin_mm=round(float(margin[idx]*1000.),4),
                           review=bool(margin[idx]<=0.)))
    return result


def _reach_rows(appearance, body):
    for pair in appearance["contacts"]:
        for target in pair.get("reach",[]):
            for key, name in zip(("points","surface"),pair["parts"],strict=True):
                if name==body:
                    label=pair["id"]+"/"+target["id"]+"/"+key
                    yield label,target,key


def _mapped(ids, mapping, name):
    need(isinstance(ids,list) and ids and all(type(i)==int and 0<=i<len(mapping) for i in ids),
         "접촉의 원래 피부 번호가 범위 밖입니다. "+name)
    moved=np.asarray(mapping)[ids]
    need(moved.ndim==1 and moved.dtype.kind in "iu" and moved.min()>=0 and
         len(np.unique(moved))==len(ids),"목 절단에 포함되거나 중복된 접촉점입니다. "+name)
    return moved.tolist()


def transfer_reaches(plan, appearance, mapping):
    """이식 전 한 번만 원래 점을 기록하고 외관의 피부 쪽 거리 표본을 이동한다."""
    role=plan["integration"]
    need("source_reaches" not in role,"같은 접촉 번호를 두 번 변환할 수 없습니다.")
    pending=[]
    sites={}
    for label,record,key in _reach_rows(appearance,role["body_skin"]):
        need(label not in sites,"접촉점 이름이 중복됩니다. "+label)
        sites[label]=list(record[key])
        pending.append((record,key,_mapped(record[key],mapping,label)))
    for record,key,indices in pending:
        record[key]=indices
    role["source_reaches"]=sites


def check_reaches(role, appearance, mapping, size):
    source=role.get("source_reaches")
    seen=set()
    count=0
    for label,record,key in _reach_rows(appearance,role["body_skin"]):
        ids=record[key]
        need(label not in seen and ids and all(type(i)==int and 0<=i<size for i in ids),
             "목 절단 후 피부 접촉 번호를 대조하세요. "+label)
        seen.add(label)
        count+=len(ids)
        if source is not None:
            need(label in source and _mapped(source[label],mapping,label)==ids,
                 "전신 이식 전후 접촉 위치가 다릅니다. "+label)
    need(source is None or set(source)==seen,"등록한 피부 접촉 표본이 누락됐습니다.")
    return dict(rows=len(seen),vertices=count,matched=source is not None)


def registration(folder):
    plan=read(folder,"plan.json")
    role=fullbody.validate(folder)
    appearance=read(folder,"appearance.json")
    with np.load(folder/"source/junction.npz",allow_pickle=False) as data:
        sites=check_reaches(role,appearance,data["trunk_mapping"],len(data["trunk_used"]))
        row=data['extension'][:len(data['body_seam']),2]
    if (folder/"source/nape.json").is_file():
        from .nape import section_roles
        slices=appearance['slices']
        adjusted=section_roles(slices,role["body_skin"],role["face_skin"],float(row.min()),float(row.max()))
        for actual,recommended in zip(slices,adjusted,strict=True):
            need(actual["part"]==recommended["part"] and abs(actual["center_m"][2]-recommended["center_m"][2])<.000001,
                 "두상과 목 분리 후 단면의 대상·높이를 확인하세요. "+actual["id"])
    inputs=fullbody.dependencies(folder,plan)
    config=read(folder,"joints.json")
    info=dict(job=folder.name,stage="입력",parts=len({p["id"]for s in plan["stages"]for p in s['parts']}),
              inputs={p.relative_to(folder).as_posix():sha(p)for p in inputs},
              face=role["face_skin"],body=role["body_skin"],eyelids=role["eyelids"],
              groups=role["groups"],expected={row["name"]:row["samples"]for row in config['clips']},
              budget=role["shape_budget"],scope="파생망과 가동 구역의 등록 확인. 별도 인계와 직접 판독이 필요하다.")
    info["sock_paths"]=sock_passages(plan)
    info["body_reaches"]=sites
    if any(row["review"] for row in info["sock_paths"]):
        info["sock_notice"]="기준면에 닿는 통로가 있습니다. 닫은 양말 바닥과 검사 경로를 잠그기 전에 대조하세요."
    if (folder/"source/nape.json").is_file():
        info["head_fits"]=fitting_roles(plan,appearance,role)
        if not (folder/"review_lock.json").exists():
            pending=[row["id"]for row in info["head_fits"] if not row["single_axis"]]
            need(not pending,"목 절단 후 안쪽 부품에 새 두상을 함께 지정하세요. "+", ".join(pending))
    return info


def final_inventory(folder,g,capture):
    """단독 검사와 동작 인계가 같은 GLB의 접합·실루엣·비용 결과를 공유한다."""
    info=registration(folder)
    mapping=capture/"appearance/mapping.npz"
    need(sha(mapping)==read(folder,"delivery.json")["files"][mapping.relative_to(folder).as_posix()],"잠근 정점 대응표 변경")
    summary=inventory(folder,g,capture)
    eye=summary['orbit']
    cost=summary["estimate"]
    info.update(stage="인계",asset=g.sha,join=summary['join'],
                file_mib=round(cost["file_bytes"]/1048576,3),dense_mib=round(cost["dense_bytes"]/1048576,3),
                warnings=cost['warnings'],eyes={k:v for k,v in eye.items()if k!='by_pose'})
    return info,summary


def preflight(arg,*,final=False):
    folder=job(arg)
    if not final:return registration(folder)
    source,_,capture,path=assets.delivery(arg)
    need(source==folder,"인계 작업과 등록판이 다릅니다.")
    return final_inventory(folder,GLB(path),capture)[0]


def prepare_delivery(arg, *, video=False):
    """검토판을 따로 만드는 가동 전신의 정식 인계. 모델 폴더 교체는 collect가 한 번만 한다."""
    from argparse import Namespace
    from scripts.candidates import gates,policy
    from scripts.outputs import grouped
    folder=job(arg)
    need(folder.name==arg and grouped(folder),"모델 폴더 대신 검토한 전신 작업 ID를 지정하세요.")
    plan=read(folder,"plan.json")
    from scripts.handoff import active
    need((active(plan) or plan.get("integration",{}).get("motion")=="active") and policy.enabled(folder),
         "가동 전신과 후보 검수 절차가 등록된 작업에 사용하세요.")
    # pipeline.py publish와 동일한 후보·작업 이력, 승인본과 저장본 대조를 유지한다.
    rc=gates.dispatch(folder,Namespace(action="publish",video=video))
    need(rc==0,"전신 작업지의 인계 검사에 실패했습니다. 동작·수집 단계는 실행하지 마세요.")
