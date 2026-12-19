"""3형식 공통 품질 계획. 원화 사이의 판단을 모델 생성 전에 확정한다."""
from math import dist
from statistics import median

from .base import END, finite, names, need, nonempty, vector


def defaults(manifest):
    return dict(author="", audit_mode="independent", audit_note="",
                sources=[dict(image=n, role="", use="", exclude="")
                         for n in range(1,len(manifest["sources"])+1)],
                alignment=[], alignment_note="", details=[], surfaces=[], surface_note="",
                fits=[], fit_note="")


def records(rows,label,minimum=0):
    need(isinstance(rows,list) and all(isinstance(r,dict) for r in rows),label+" 목록 오류")
    names([r["id"] for r in rows],label,minimum)
    return rows


def selection(values,choices,label,required=True):
    need(isinstance(values,list) and all(isinstance(v,str) for v in values)
         and (values or not required) and len(values)==len(set(values)) and set(values)<=set(choices),
         label+" 참조를 확인하세요.")


def point(xy,view):
    u,v=vector(xy,2,"도면 기준점")
    w,h=view["crop"][2:]
    need(0<=u<w and 0<=v<h,view["id"]+" 도면 기준점이 잘라낸 영역 밖입니다.")
    return u,v


def alignment(plan):
    """두 시점에서 같은 길이의 픽셀 수 비율을 비교한다. 입력 카메라는 변경하지 않는다."""
    q=plan["quality"]
    views={v["id"]:v for v in plan["views"]}
    domains={(v["image"],v.get("level","look")) for v in views.values()}
    links=records(q["alignment"],"배율 대조")
    if not links:
        need(len(domains)==1,"시트·확대도 사이의 대응 길이 또는 비교 불가 사유를 등록하세요.")
        nonempty(q["alignment_note"],"같은 원화의 방향·가림·척도 검토")
    graph={k:set() for k in domains}
    out={}
    for link in links:
        key=link["id"]
        selection(link["views"],views,key)
        need(len(link["views"])==2,key+" 비교할 두 구도를 선택하세요.")
        a,b=(views[k] for k in link["views"])
        u,v=[(c["image"],c.get("level","look")) for c in (a,b)]
        graph[u].add(v)
        graph[v].add(u)
        nonempty(link["decision"],key+" 부위별 채택 기준과 차이")
        need(isinstance(link.get("segments",[]),list),key+" 대응 선분 목록 오류")
        if not link.get("segments"):
            nonempty(link.get("unavailable"),key+" 측정 불가 근거")
            out[key]={"unavailable":link["unavailable"]}
            continue
        need(not link.get("unavailable"),key+" 대응 선분과 측정 불가 사유가 충돌합니다.")
        segments=records(link["segments"],key+" 대응 길이",2)
        ratios={}
        seen=[set(),set()]
        for item in segments:
            lengths=[]
            for i,(view,name) in enumerate(((a,"a"),(b,"b"))):
                pair=item[name]
                need(isinstance(pair,list) and len(pair)==2,key+" 선분은 두 점입니다.")
                ends=tuple(sorted(point(x,view) for x in pair))
                length=dist(*ends)
                need(length>=1 and ends not in seen[i],key+" 길이가 없거나 중복된 대응 선분입니다.")
                seen[i].add(ends)
                lengths.append(length)
            ratios[item["id"]]=lengths[1]/lengths[0]
        scale=median(ratios.values())
        camera=None
        if all(t["camera"]["distance_m"] is None for t in (a,b)):
            density=[max(t["crop"][2:])/t["camera"]["span_m"] for t in (a,b)]
            camera=density[1]/density[0]
            need(finite(camera) and camera>0,key+" 카메라의 배율이 유효하지 않습니다.")
        spread=(max(ratios.values())-min(ratios.values()))/scale
        deviation=max(spread,abs(camera/scale-1) if camera is not None else 0)
        conflict=deviation>plan["limits"]["front_size"]+1.e-9
        if conflict:
            nonempty(link.get("resolution"),key+" 배율 상충 · 원본을 확인하고 채택값과 근거를 기록하세요.")
        out[key]=dict(ratios=ratios,median=scale,camera=camera,deviation=deviation,conflict=conflict)
    visited=set()
    pending=[next(iter(domains))]
    while pending:
        node=pending.pop()
        if node not in visited:
            visited.add(node)
            pending.extend(graph[node]-visited)
    need(visited==domains,"원본과 상세 구도를 연결하는 배율 대조가 빠졌습니다.")
    return out


def details_at(plan,sid):
    if plan["version"]==2:
        return []
    stages={s["id"]:s for s in plan["stages"]}
    ids=list(stages)
    return [r for r in plan["quality"]["details"] if ids.index(r["stage"])<=ids.index(sid)
            and r["view"] in stages[sid]["views"]]


def validate_detail(item,views,stages):
    from .plan import rect
    key=item["id"]
    nonempty(item["focus"],key+" 세부 특징")
    sid=item["stage"]
    need(sid in stages and item["view"] in stages[sid]["views"],key+" 최초 검사 구도와 단계 오류")
    view=views[item["view"]]
    x,y,r,b=rect(item["box"],view["crop"][2:],key)
    marks={m["id"]:m for m in view["landmarks"]}
    lines=item.get("spans",[])
    gaps=item.get("distances",[])
    need(isinstance(lines,list) and isinstance(gaps,list),key+" 측정 방식 오류")
    records(lines+gaps,key+" 세부 계측")
    if not lines and not gaps:
        nonempty(item.get("visual_only"),key+" 수치 검증이 불가능한 이유")
    else:
        need(not item.get("visual_only"),key+" 계측과 관찰 전용을 구분하세요.")
    for check in lines+gaps:
        err=check["max_error_px"]
        need(finite(err) and err>=0,key+" 허용 오차는 0 이상의 픽셀 값입니다.")
    for line in lines:
        axis=line["axis"]
        need(axis in ("x","y"),key+" 폭은 x, 높이는 y로 적으세요.")
        length=b-y if axis=="x" else r-x
        offsets=line["offsets"]
        need(isinstance(offsets,list) and offsets and all(type(i) is int and 0<=i<length for i in offsets)
             and len(set(offsets))==len(offsets),key+" 측정선 위치 오류")
        if "rgb" in line:
            colors=line["rgb"]
            need(isinstance(colors,list) and len(colors)==2 and
                 all(isinstance(c,list) and len(c)==3 and all(type(n) is int and 0<=n<=255 for n in c)
                     for c in colors) and all(a<=z for a,z in zip(*colors)),key+" RGB 최솟값·최댓값 오류")
    for gap in gaps:
        pair=gap["points"]
        selection(pair,marks,key)
        need(len(pair)==2,key+" 거리에는 기준점 두 개가 필요합니다.")
        for label in pair:
            mark=marks[label]
            u,v=mark["xy"]
            need(x<=u<r and y<=v<b and list(stages).index(mark.get("stage",END))<=list(stages).index(sid),
                 key+" 기준점이 영역 밖에 있거나 검사 시점까지 만들어지지 않습니다.")
        need(dist(*(marks[n]["xy"] for n in pair))>0,key+" 두 기준점이 겹칩니다.")


def validate(plan,manifest,views,stages,parts):
    q=plan["quality"]
    need(isinstance(q,dict),"quality 객체가 필요합니다.")
    nonempty(q["author"],"제작자")
    need(q["audit_mode"] in ("independent","recheck"),"감사 방식 오류")
    if q["audit_mode"]=="recheck":
        nonempty(q["audit_note"],"독립 검토가 불가능한 사유")
    sources=q["sources"]
    need(isinstance(sources,list) and len(sources)==len(manifest["sources"]),"원본별 판단 누락")
    used={v["image"] for v in views.values()}
    for i,row in enumerate(sources,1):
        need(isinstance(row,dict) and type(row["image"]) is int and row["image"]==i,"원본 번호 순서 오류")
        need(row["role"] in ("appearance","structure","detail","mixed","context"),"원본 역할 오류")
        need(i in used or row["role"]=="context","비교에 쓰지 않는 원본은 context로 구분하세요.")
        nonempty(row["use"],"원본 채택 범위")
        nonempty(row["exclude"],"원본에서 제외할 표시")
    alignment(plan)
    details=records(q["details"],"세부 검사",1)
    for item in details:
        validate_detail(item,views,stages)
    need(len(stages)==1 or any(item["stage"]!=END for item in details),
         "조립 전부터 대조할 부위가 하나 이상 필요합니다.")
    checked={item["view"] for item in details}
    need(plan["primary"] in checked,"대표 구도의 최종 세부 검사가 필요합니다.")
    for level in ("head","detail"):
        candidates={k for k,v in views.items() if v.get("level")==level}
        need(not candidates or candidates&checked,level+" 상세도에 검사할 부위를 지정하세요.")
        if candidates and any(k in s["views"] for k in candidates for s in list(stages.values())[:-1]):
            need(any(item["view"] in candidates and item["stage"]!=END for item in details),
                 level+" 상세도는 단독과 최종 조립에서 모두 검사하세요.")
    for layer in ("surfaces","fits"):
        rows=records(q[layer],layer)
        if not rows:
            need(layer!="surfaces" or not plan["rig"],"가동 모델의 표면 경계를 정의하세요.")
            nonempty(q["surface_note" if layer=="surfaces" else "fit_note"],layer+" 해당 없음의 근거")
    for item in q["surfaces"]:
        selection(item["parts"],parts,item["id"])
        need(item["mode"] in ("continuous","segmented"),"경계 표현 방식 오류")
        nonempty(item["why"],"표면 경계 근거")
    for item in q["fits"]:
        for label in ("inside","shell"):
            selection(item[label],parts,item["id"])
        need(set(item["inside"]).isdisjoint(item["shell"]),"안쪽 부품과 외피가 겹칩니다.")
        nonempty(item["why"],"입출구·두께·가동 여유 근거")
        path=item.get("path_m")
        if path is not None:
            need(isinstance(path,list) and len(path)>=2,"통로에 두 점 이상이 필요합니다.")
            coords=[vector(p,3,"통로") for p in path]
            need(all(dist(a,b)>0 for a,b in zip(coords,coords[1:])),"통로의 이웃 점이 겹칩니다.")
        else:
            nonempty(item.get("path_note"),"통과 경로가 없는 이유")


def validate_bones(plan,profile):
    q=plan["quality"]
    joints=profile.get("joints",{})
    for group in ("surfaces","fits"):
        for item in q[group]:
            bones=item["bones"]
            selection(bones,joints,item["id"],required=False)
            if plan["rig"] and not bones:
                nonempty(item.get("static_reason"),item["id"]+" 움직이지 않는 결합의 근거")
            for bone in bones:
                cfg=joints[bone]
                if group=="surfaces" and item["mode"]=="continuous":
                    bands=cfg.get("bands",[])
                    measured={s["mesh"] for n in bands for s in profile["bands"][n]["sections"]}
                    need(cfg["mode"]=="skin" and measured.intersection(item["parts"]),
                         item["id"]+" 연속 가동부는 해당 부품의 실제 단면과 skin 검사가 필요합니다.")
                if group=="fits":
                    need(cfg["axes"] and all(any(a!=0 for a in axis["sample"]) for axis in cfg["axes"]),
                         item["id"]+" 가동 범위가 없습니다.")


def fit_samples(item,profile):
    """결합부마다 중립에서 출발해 지정한 각 축의 단일 회전만 재생한다."""
    yield None
    for bone in item["bones"]:
        for axis in profile["joints"][bone]["axes"]:
            for angle in axis["sample"]:
                if angle!=0:
                    yield dict(bone=bone,axis=axis["id"],vector=axis["vector"],degrees=angle)
