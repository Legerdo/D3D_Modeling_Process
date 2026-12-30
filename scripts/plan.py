"""한 대상에 한 개의 계획. 도면에 없는 방향을 잠금 파일에 추가하지 않는다."""
from . import quality
from .base import SCHEMA, END, need, names, token, nonempty, finite, vector

DIRECTIONS = {"front":0, "side":90, "back":180, "top":0, "other":0}
KINDS = ("character","animal","prop","custom")
CHARACTER = ("head","body","hair","clothes","assembly")
STEPS = {
    "head": ("두상과 표정", ["outline","profile","features","neck"]),
    "body": ("중립 본체", ["proportions","joints","surface","extremities"]),
    "hair": ("모발과 부착물", ["volume","fasteners","occlusion"]),
    "clothes": ("복식과 장비", ["layers","attachments","movement"]),
    "form": ("기본 구조", ["silhouette","depth","sections"]),
    "parts": ("분리 부품", ["connections","detail","clearance"]),
    "assembly": ("최종 조립", ["appearance","turnaround","visibility","motion"]),
}
LIMITS = dict(iou=.95, dice=.95, center=.015, front_size=.03, size=.05, point=.01)


def defaults(manifest):
    kind = manifest["kind"]
    stages = CHARACTER if kind == "character" else ("form","parts",END)
    return dict(version=SCHEMA, quality=quality.defaults(manifest), name=manifest["name"], kind=kind, rig=manifest["rig"],
                **({"appearance":manifest["appearance"]} if "appearance" in manifest else {}),
                **({"deformation": manifest["deformation"]} if "deformation" in manifest else {}),
                scope="", scale_note="", sources_note="", assumptions=[], primary="", limits=LIMITS.copy(),
                materials="material", probes=[], views=[], wardrobe=kind=="character",wardrobe_note="",
                stages=[dict(id=k, title=STEPS[k][0], parts=[], views=[], regions={},
                             checks=STEPS[k][1]+((["joints"] if manifest["rig"] else [])+(["garment"] if kind=="character" else []) if k==END else [])) for k in stages])


def rect(r, size, label):
    need(isinstance(r, list) and len(r)==4 and all(type(v) is int for v in r), label+" 픽셀 영역을 확인하세요.")
    x,y,w,h = r
    need(min(x,y)>=0 and min(w,h)>=8 and x+w<=size[0] and y+h<=size[1], label+" 이미지 영역을 벗어났습니다.")
    return x,y,x+w,y+h


def by_id(rows, label, minimum=1):
    need(isinstance(rows,list) and all(isinstance(r,dict) for r in rows),label+" 목록이 필요합니다.")
    keys = names([r["id"] for r in rows],label,minimum)
    return dict(zip(keys,rows))


def references(values, available, title):
    need(isinstance(values,list) and all(isinstance(x,str) for x in values),title+" 목록 오류")
    need(len(set(values))==len(values) and set(values)<=set(available),title+" 참조 오류")


def ordered(plan):
    return [s["id"] for s in plan["stages"]]


def parts(plan, stop=END):
    result = {}
    for stage in plan["stages"]:
        result.update(by_id(stage["parts"],"부품",0))
        if stage["id"]==stop:
            return result
    raise ValueError(f"알 수 없는 단계 {stop}")


def shown(parts_by_name, view, *, restored=False):
    selected = set(view["show"])
    hide = set(view["hide"])
    restore = set(view["restore"]) if restored else set()
    visible = set()
    for k,p in parts_by_name.items():
        labels={k,p["group"]}
        if (not selected or labels & selected) and not labels & hide or labels & restore:
            visible.add(k)
    return sorted(visible)


def validate(manifest, plan):
    from . import handoff
    handoff.registration(manifest, plan)
    from .form import contract as form
    form.registration(manifest, plan)
    from .gaze import contract as eyes
    eyes.registration(manifest, plan)
    need(type(plan["version"]) is int and plan["version"]==manifest["version"] and plan["version"] in (2,SCHEMA), "이 제작 도구가 지원하는 계획 형식이 아닙니다.")
    for k in ("name","kind","rig"):
        need(plan[k]==manifest[k], "최초 등록과 불일치 "+k)
    if "appearance" in manifest or "appearance" in plan:
        from .appearance.contract import REV
        need(plan["version"] == 3 and type(manifest.get("appearance")) is int and
             type(plan.get("appearance")) is int and manifest["appearance"] == plan["appearance"] == REV,
             "최초 등록한 외관 검사 버전이 다릅니다.")
    if "deformation" in manifest or "deformation" in plan:
        from .deform.contract import REV
        need(plan["rig"] and type(manifest.get("deformation")) is int and
             type(plan.get("deformation")) is int and manifest["deformation"] == plan["deformation"] == REV,
             "최초 등록한 변형 검사 버전을 확인하세요.")
    need(plan["kind"] in KINDS and type(plan["rig"]) is bool,"유형 또는 리그 설정 오류")
    need(type(plan.get("wardrobe")) is bool,"의상 또는 가려진 외피 검사 여부를 정하세요.")
    if plan["kind"]=="character" and not plan["wardrobe"]:
        nonempty(plan["wardrobe_note"],"의복이 없는 대상인지 기록하세요.")
    for k in ("scope","scale_note","sources_note"):
        nonempty(plan[k],k)
    need(isinstance(plan["assumptions"],list),"가정 목록 오류")
    for note in plan["assumptions"]:
        nonempty(note,"가정")
    limits=plan["limits"]
    for k,default in LIMITS.items():
        v=limits[k]
        need(finite(v) and 0<v<=1 and (v>=default if k in ("iou","dice") else v<=default), "공통 최소 품질을 충족하지 않는 값 "+k)
    need(plan["materials"] in ("material","vertex"),"materials는 material 또는 vertex입니다.")
    probes=names(plan["probes"],"동작")
    need("rest" not in probes and (probes or not plan["rig"]), "리그는 rest 이외의 동작 검사가 필요합니다.")
    views=by_id(plan["views"],"장면")
    stages=by_id(plan["stages"],"단계")
    need(ordered(plan)[-1]==END,"마지막 단계는 assembly여야 합니다.")
    if plan["kind"]=="character":
        need(tuple(stages)==CHARACTER, "사람형은 두상, 본체, 모발, 복식, 조립 순으로 진행하세요.")
    need(plan["primary"] in views, "대표 장면을 지정하세요.")
    assembled = parts(plan)
    if "gaze" in plan:
        eyes.validate(plan["gaze"], parts(plan, "head"))
        need(not eyes.active(plan) or plan["candidates"]["face"], "가동 안구에는 얼굴 후보가 필요합니다.")
    names([p["id"] for s in stages.values() for p in s["parts"]],"부품 ID",1)
    groups=set()
    for p in assembled.values():
        group=token(p["group"],"부품 그룹")
        groups.add(group)
        nonempty(p["role"],"부품의 역할")
    names(list(groups),"부품 그룹",1)
    need(not set(k.casefold() for k in groups)&set(k.casefold() for k in assembled),"부품과 그룹의 이름을 구분하세요.")
    labels=set(assembled)|groups
    need(type(plan.get("uv_required", False)) is bool,"uv_required 형식 오류")
    pairs=set()
    for pair in plan.get("clearance",[]):
        need(isinstance(pair,list) and len(pair)==2 and pair[0]!=pair[1]
             and all(k in assembled for k in pair),"서로 다른 두 부품의 교차 검사 쌍이 필요합니다.")
        edge=tuple(sorted(pair))
        need(edge not in pairs,"중복 교차 검사 쌍")
        pairs.add(edge)
    seen=set()
    files={"clay_high","clay_low","left_oblique","right_oblique","exchange_front","exchange_side","exchange_back","comparison","preview"}
    files.update("angle_%03d"%i for i in range(0,360,15))
    files.update("motion_"+k.casefold() for k in probes)
    for ident in views:
        products={ident.casefold()+suffix for suffix in ("","_restored","_actual","_inner","_delta","_overlay","_mask","_subject","_outline")}
        need(not products&files,"다른 산출물과 파일명이 겹치는 시점 "+ident)
        files.update(products)
    for key,v in views.items():
        n=v["image"]
        need(type(n) is int and 1<=n<=len(manifest["sources"]), key+" 원본 번호 오류")
        src=manifest["sources"][n-1]
        rect(v["crop"],src["size"],key)
        k=(n,tuple(v["crop"]))
        need(k not in seen,key+" 같은 원본 영역을 다시 사용했습니다.")
        seen.add(k)
        direction=v["direction"]
        need(direction in DIRECTIONS, key+" 방향 오류")
        if v.get("level","look") not in ("look","head","doll","detail"):
            raise ValueError(key+"의 level을 확인하세요.")
        token(v["pose"],"자세")
        need(isinstance(v["note"],str) and isinstance(v.get("label",key),str),key+" 메모·표시 이름 오류")
        for f in ("show","hide","restore"):
            references(v[f],labels,key+" "+f)
        need(not set(v["show"]) & set(v["hide"]),key+" 표시와 숨김이 충돌합니다.")
        need(shown(assembled,v), key+" 화면에 남은 부품이 없습니다.")
        if v["restore"]:
            need(set(shown(assembled,v))<set(shown(assembled,v,restored=True)),key+" 복원할 부품을 확인하세요.")
        if v["hide"] or v["restore"] or v["show"]:
            nonempty(v["note"],key+" 가림·표시 이유")
        cam=v["camera"]
        yaw,angle=cam["yaw"],cam["elevation"]
        need(finite(yaw) and finite(angle) and -90<=angle<=90,key+" 카메라 각도 오류")
        if direction=="top":
            need(angle>0,key+" 내려다보는 각도가 필요합니다.")
        elif direction!="other":
            need(angle==0 and yaw%360 in ((90,270) if direction=="side" else [DIRECTIONS[direction]]),
                 key+" 정면은 0°, 측면은 ±90°, 후면은 180°입니다. 기울어진 자료는 other를 사용합니다.")
        vector(cam["target_m"],3,key+" 중심")
        span=cam["span_m"]; dist=cam["distance_m"]
        need(finite(span) and span>0,key+" 긴 변 기준의 실제 폭 또는 높이가 필요합니다.")
        need(dist is None or finite(dist) and dist>0,key+" 원근 거리 오류")
        for name,mark in by_id(v["landmarks"],"기준점",0).items():
            x,y=vector(mark["xy"],2,name+" 화면 위치")
            w,h=v["crop"][2:]
            need(0<=x<w and 0<=y<h and finite(mark["basis_px"]) and mark["basis_px"]>0,
                 name+" 기준점 범위 오류")
            need(mark.get("stage",END) in stages,name+" 기준점의 단계 오류")
        need(v["mask"]["mode"] in ("alpha","manual","background"),key+" 마스크 방법 확인")
    for sid,stage in stages.items():
        nonempty(stage["title"],sid+" 단계 이름")
        names(stage["checks"],sid+" 검토 질문",1)
        references(stage["views"],views,sid+" 해당 시점")
        need(stage["views"],sid+"에 실제 자료가 보이는 구도를 지정하세요.")
        if sid==END:
            for required,question in [(plan["rig"],"joints"),(plan["wardrobe"],"garment")]:
                if required:need(question in stage["checks"],"최종 관찰 항목 누락 "+question)
            need(set(stage["views"])==set(views) and not stage["regions"],"최종 조립은 모든 전체 구도가 필요합니다.")
        need(set(stage["regions"])<=set(stage["views"]),sid+" 영역의 장면 ID 확인")
        active=parts(plan,sid)
        for k in stage["views"]:
            need(shown(active,views[k]),f"{sid}/{k}에 표시할 부품이 없습니다.")
            if k in stage["regions"]:
                rect(stage["regions"][k],views[k]["crop"][2:],k+" 부분 대조")
    selection = [v for v in views.values() if v.get("level","look")=="look"]
    if any(v["direction"]=="front" for v in selection):
        need(views[plan["primary"]] in selection and views[plan["primary"]]["direction"]=="front","대표는 완성 형태의 정면으로 지정하세요.")
    if plan["version"]>=3:
        quality.validate(plan,manifest,views,stages,assembled)
        if "form" in plan:
            form.validate(plan["form"], plan, views, assembled)
        # 등록한 모든 결합쌍을 실제 조립 시험 자세에도 포함한다. 원본 JSON은 유지한다.
        clearance=list(plan.get("clearance",[]))
        for fit in plan["quality"]["fits"]:
            for a in fit["inside"]:
                for b in fit["shell"]:
                    edge=tuple(sorted((a,b)))
                    if edge not in pairs:
                        clearance.append([a,b])
                        pairs.add(edge)
        return dict(plan,clearance=clearance)
    return plan


def coverage(plan):
    """자료가 실제로 있는 장면만 판정한다. 완전한 캐릭터 검증과 제한된 구도를 분리한다."""
    character = plan["kind"]=="character"
    levels = ("look","head","doll") if character else ("look",)
    missing=[]
    views=plan["views"]
    for level in levels:
        for d in ("front","side","back","top"):
            if not any(v.get("level","look")==level and v["direction"]==d for v in views):
                missing.append(level+"/"+d)
    if character and len({v["image"] for v in views})<2:
        missing.append("독립된 본체 시트")
    if not any(v["landmarks"] for v in views):
        missing.append("형상 기준점")
    if character:
        for level in levels:
            if not any(v.get("level","look")==level and v["landmarks"] for v in views):
                missing.append("기준점 "+level)
        for level in ("head","doll"):
            if not any(v.get("level","look")==level and (v["hide"] or v["show"]) for v in views):
                missing.append("부품 분리 "+level)
    if plan.get("version",2)>=3:
        q=plan["quality"]
        if q["audit_mode"]=="recheck":
            missing.append("제작자와 분리된 독립 검토")
        missing.extend("축척 대조 "+r["id"] for r in q["alignment"] if not r.get("segments"))
        missing.extend("국소 계측 "+r["id"] for r in q["details"] if r.get("visual_only"))
    extra = {}
    if "form" in plan:
        from .form.contract import coverage as form_scope
        extra["form"] = form_scope(plan)
        if extra["form"]["body"] == "hidden":
            missing.append("가림 해제만 확인 · 소체 상태 미확인")
    return {"scope":"limited" if missing else "full","missing":missing,"observed_views":len(views),**extra}
