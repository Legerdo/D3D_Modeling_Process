"""작업별 차수와 검토 기록. 최신 소스와 실제 촬영에 묶이지 않은 승인은 사용하지 않는다."""
import json
import shutil
import subprocess
import re
from .base import ROOT, safe, read, sha, write, need, clock, next_folder, digest, hashes, verify_hashes
from .environment import call_blender
from .plan import validate, by_id, ordered, parts, coverage
from .validation.metrics import assess, evidence
from .validation import inspection, fit
from .bases import library
from .deform import contract as deformation


def locked(folder):
    lock=read(folder,"review_lock.json")
    verify_hashes(folder,lock["inputs"])
    plan=validate(read(folder,"reference_manifest.json"),read(folder,"plan.json"))
    from . import handoff
    handoff.preflight(folder,plan,lock["inputs"])
    library.frozen(folder, plan, lock["inputs"])
    if "integration" in plan:
        from .fullbody import dependencies
        need(all(x.relative_to(folder).as_posix() in lock["inputs"] for x in dependencies(folder,plan)),
             "잠근 두상·전신의 원형 또는 연결 기록이 없습니다.")
    deformation.frozen(folder, plan, lock["inputs"])
    if "appearance" in plan:
        from .appearance.contract import frozen
        frozen(folder, plan, lock["inputs"])
        need("source_analysis/registration.json" in lock["inputs"],"최초 등록 기록 누락")
    else:
        need(not safe(folder, "appearance.json").exists() and "appearance.json" not in lock["inputs"] and
             not safe(folder,"source_analysis/registration.json").exists(),
             "잠근 작업에 새 외관 설정을 추가할 수 없습니다.")
    from .validation.functional import profiles
    for profile in profiles(folder,plan):
        if profile:need(profile.name in lock["inputs"],"잠금에 필요한 관절·의상 계획이 없습니다.")
    need(lock["version"]==plan["version"],"잠금과 작업의 형식 불일치")
    if plan["version"]>=3:
        from .quality import alignment
        key=lock["reference"]+"/alignment.json"
        need(key in lock["inputs"] and read(folder,key)==alignment(plan),"배율 대조표가 잠금과 일치하지 않습니다.")
    cameras=lock["cameras"]
    if "projection" in lock:
        from .reference.projection import validate_lock
        validate_lock(plan,cameras,lock["projection"])
    need(cameras["meshes"]==cameras["rigs"]==0 and set(cameras["views"])=={v["id"] for v in plan["views"]},
         "빈 장면의 기준 또는 카메라 목록이 다릅니다.")
    need(lock["coverage"]==coverage(plan),"검증 범위가 다릅니다.")
    raw=read(folder,"source_analysis/current.json")
    need(raw["path"]==lock["reference"],"준비한 원본 위치가 바뀌었습니다.")
    if "form" in plan:
        need(lock["reference"]+"/form.json" in lock["inputs"], "등록 그림의 관찰·배율 대조가 없습니다.")
    need(digest(read(folder,lock["reference"]+"/prepared.json")["inputs"])==
         digest({k:v for k,v in lock["inputs"].items() if not k.endswith(("cameras.json","current.json","prepared.json"))}),
         "등록 자료 목록이 다릅니다.")
    targets=[k for k in lock["inputs"] if k.endswith("/cameras.json")]
    need(len(targets)==1 and read(folder,targets[0])==cameras,"등록 카메라 파일 불일치")
    return plan,lock


def source_key(folder,plan,sid):
    from .stage_inputs import includes
    ids=ordered(plan)
    active=ids[:ids.index(sid)+1]
    files=[safe(folder,"source/"+s+".py",file=True) for s in active]
    skip={s+".py" for s in ids}
    for p in safe(folder,"source").rglob("*"):
        if "__pycache__" in p.parts or not p.is_file() or p.suffix==".pyc":
            continue
        if p.relative_to(folder/"source").as_posix() not in skip and includes(folder,plan,p,sid):
            files.append(p)
    # 공통 조형 코드가 변경된 경우도 장면을 재생성한다.
    tools=hashes(ROOT,[ROOT/"scripts/blender"/name for name in ("worker.py","assembly.py")])
    if sid=="assembly":
        if plan.get("deformation"):
            from .deform import run
            tools.update(run.tools())
        tools.update(hashes(ROOT,[ROOT/"scripts/model_pipeline"/n for n in
            ("joint_probe.py","joint_math.py","clothing_probe.py","rig_review.py","bake_volume.py")]))
        tools.update(hashes(ROOT,[ROOT/"scripts/validation/functional.py"]))
    if plan["version"]>=3:
        tools.update(hashes(ROOT,[ROOT/"scripts"/name for name in
            ("quality.py","validation/details.py","validation/inspection.py","validation/metrics.py")]))
        if sid=="assembly" and plan["quality"]["fits"]:
            tools.update(hashes(ROOT,[ROOT/"scripts/blender/fit_probe.py",ROOT/"scripts/validation/fit.py"]))
    if plan["version"] >= 3 and safe(folder, library.SELECTED).is_file():
        tools.update(hashes(ROOT, [ROOT / "scripts/bases" / name for name in
                                  ("fit.py", "sections.py", "library.py", "attachment.py")]))
    if plan.get("deformation") and any(p.name.endswith(".drape.npz") for p in files):
        tools.update(hashes(ROOT, [ROOT / "scripts/cloth" / name for name in ("bake.py", "transfer.py")]))
    if "appearance" in plan:
        from .appearance.contract import tool_hashes
        tools.update(tool_hashes(sid))
    if "form" in plan:
        from .form.provenance import sources
        tools.update(sources())
    if "gaze" in plan:
        from .gaze.provenance import files as gaze_files
        tools.update(hashes(ROOT, gaze_files()))
    if "projection" in read(folder,"review_lock.json"):
        tools.update(hashes(ROOT,[ROOT/"scripts"/name for name in (
            "reference/projection.py","blender/stage_views.py","bases/maintenance.py")]))
    if "integration" in plan:
        from .fullbody import modules
        tools.update(hashes(ROOT,modules(sid)))
    if "handoff" in plan:
        from . import handoff
        tools.update(hashes(ROOT,handoff.modules(sid)))
    return {"job_files":hashes(folder,files),"tools":tools}


def captured(d, stage, plan, lock):
    files = evidence(d, stage, plan)
    if plan.get("appearance") and stage["id"]=="assembly":
        from .appearance import run as appearance
        files.extend(appearance.files(d))
    if local_check(plan, stage):
        files.extend(safe(d, "checks/deformation/" + f, file=True) for f in ("neutral.npz", "index.html"))
    if library.SELECTED in lock["inputs"]:
        path = safe(d, "attachment.json", file=True)
        need(read(d, path.name)["candidate"] == sha(d / "candidate.blend"), "소체 검사와 촬영본 불일치")
        files = [*files, path]
        if plan.get("appearance") and stage["id"]=="head":
            from .appearance import proportions
            files.extend(proportions.check(d.parents[3], d))
    return files


def local_check(plan, stage):
    return stage["id"] == "assembly" and bool(plan.get("deformation"))


def review_items(plan, stage):
    names = dict.fromkeys(stage["checks"], "")
    if plan.get("appearance") and stage["id"]=="head":
        names["proportions"]=""
    if plan.get("appearance") and stage["id"]=="assembly":
        names["glb/appearance"]=""
    if plan.get("gaze", {}).get("mode") == "rigid" and stage["id"] in ("head", "assembly"):
        names["gaze/visibility"]=""
    names.update(dict.fromkeys(inspection.focus(plan, stage), ""))
    if local_check(plan, stage):
        names["deformation"] = ""
    return names


def measured(folder, plan, lock, stage, d, *, make=False):
    data = assess(folder, plan, lock, stage, d, make=make)
    if "projection" in lock:
        from .reference import projection
        data["projection"]={"viewport":projection.workspace(plan,lock,d)}
        if stage["id"]=="assembly" and plan.get("appearance"):
            data["projection"]["appearance"]=projection.appearance(d/"appearance")
    if "form" in plan:
        from .form import finish
        data["finish"] = finish.measure(folder, plan, d, stage["id"])
    if plan.get("appearance") and stage["id"]=="assembly":
        from .appearance import run as appearance
        visual=appearance.assess(folder,plan,d)
        data["appearance"]=visual
        data["functional"]["appearance"]=visual["passed"]
        data["passed"] &= visual["passed"]
    if local_check(plan, stage):
        from .deform import run
        out = safe(d, "checks/deformation")
        summary = run.assess(folder, plan, out, d)
        need(summary == read(out, "summary.json"), "국소 변형 기록과 재측정치 불일치")
        data["functional"]["deformation"] = summary["passed"]
        data["passed"] &= summary["passed"]
        data["deformation"] = {k: summary[k] for k in deformation.MODES}
    return data


def newest(folder,sid):
    parent=safe(folder,"validation/stages/"+sid)
    if not parent.exists():
        return None
    results=sorted(p for p in parent.iterdir() if re.fullmatch(r"r[0-9]{4}",p.name))
    return safe(parent,results[-1].name) if results else None


def compact(metrics):
    summary={"numeric":metrics["passed"],"functional":metrics["functional"],"silhouette":metrics["silhouette"],
            "landmarks":metrics["locations"],"motion":metrics["motion"],"clearance":metrics["clearance"],
            "scores":{key:{k:round(val[k],6) for k in ("iou","dice")} for key,val in metrics["views"].items()}}

    if "projection" in metrics:
        summary["projection"]=metrics["projection"]
    if "details" in metrics:
        summary["details"]={k:("visual_only" if q["visual_only"] else q["passed"])
                            for k,q in metrics["details"].items()}
    if "deformation" in metrics:
        summary["deformation"] = metrics["deformation"]
    if "appearance" in metrics:
        summary["appearance"]=metrics["appearance"]
    if "reference" in metrics:
        summary["reference"] = metrics["reference"]
        summary["finish"] = {k:{name:v for name,v in item.items() if name not in ("profiles", "contours")}
                             for k,item in metrics["finish"].items()}
        summary["raw_mask_and_pin_values"] = "외곽·위치 원시값. 참고 그림의 오차는 직접 판독합니다."
    return summary


def review_key(folder,sid):
    latest=newest(folder,sid)
    return sha(safe(latest,"review.json",file=True))


def check_run(folder,plan,lock,stage,previous, *, approved):
    sid=stage["id"]
    d=newest(folder,sid)
    need(d is not None,sid+" 단계 촬영 전입니다.")
    r=read(d,"capture.json")
    need(r["id"]==sid and r["revision"]==d.name and r["lock"]==sha(folder/"review_lock.json"),sid+" 잠금 변경")
    need(r["based_on"]==previous,sid+" 이전 단계가 바뀌었습니다.")
    from .form.provenance import same_source
    need(same_source(plan, r["source"], source_key(folder,plan,sid)),sid+" 제작 코드가 바뀌었습니다. 다시 촬영하세요.")
    verify_hashes(d,r["files"])
    need(set(r["files"])=={p.relative_to(d).as_posix() for p in captured(d,stage,plan,lock)},sid+" 촬영 근거 누락")
    data=measured(folder,plan,lock,stage,d)
    need(data==read(d,"measured.json"),sid+" 실측 결과와 기록 불일치")
    if approved:
        report=read(d,"review.json")
        check_notes(report,r,stage,d,plan)
        if inspection.required(plan,stage):
            inspection.confirm(plan,stage,d,report)
            if plan.get("appearance"):
                from .appearance import display
                display.check(d,read(d,"audit.json"))
        need(data["passed"] and report["decision"]=="pass" and not report["defects"],sid+" 재작업이 남았습니다.")
    return data


def check_notes(notes,record,stage,d,plan):
    need(notes.get("capture")==sha(d/"capture.json") and notes.get("stage")==stage["id"],
         "촬영 차수와 작성된 검토가 일치하지 않습니다.")
    need(isinstance(notes["reviewer"],str) and notes["reviewer"].strip(),"검토자를 기록하세요.")
    need(notes["decision"] in ("pass","hold"),"판정은 pass 또는 hold입니다.")
    defects=notes["defects"]
    need(isinstance(defects,list) and all(isinstance(v,str) and v.strip() for v in defects),"결함 목록 오류")
    need(bool(defects)==(notes["decision"]=="hold"),"보류하면 결함을 기입하고 해결되기 전까지 pass로 바꾸지 마세요.")
    need(isinstance(notes["checks"],dict) and notes["checks"].keys()==review_items(plan, stage).keys(),"검토 질문이 다릅니다.")
    for key,value in notes["checks"].items():
        need(isinstance(value,str) and len(value.strip())>=8,key+" 관찰을 구체적으로 기록하세요.")
    if plan["version"]>=3:
        need(isinstance(notes["differences"],list) and all(isinstance(x,str) and x.strip() for x in notes["differences"]),"남은 차이 목록 오류")
    if "form" in plan and notes["decision"] == "pass":
        findings = read(d, "measured.json")["reference"]["differences"]
        if findings:
            need(any(len(x.strip()) >= 8 for x in notes["differences"]),
                 "참고 그림과 달라진 위치·표현을 유지한 이유를 differences에 기록하세요.")
    need(notes["seen"]==sorted(f for f in record["files"] if f.endswith(".png")),"검토 그림 목록 변경")


def before(folder,plan,lock,target):
    stages=by_id(plan["stages"],"단계")
    need(target is None or target in stages,"단계 ID 오류")
    previous=None
    for k,stage in stages.items():
        if k==target:
            return stage,previous
        try:
            check_run(folder,plan,lock,stage,previous,approved=True)
        except (ValueError,OSError,KeyError,TypeError) as err:
            if target is None:
                return stage,previous
            raise ValueError(f"먼저 {k} 단계를 확인하세요. {err}") from err
        previous=review_key(folder,k)
    return None,previous


def all_accepted(folder,plan,lock):
    stage,last=before(folder,plan,lock,None)
    need(stage is None, "미완료 단계가 있습니다. "+(stage or {}).get("id",""))
    return last


def build(folder,sid):
    plan,lock=locked(folder)
    explicit=sid is not None
    stage,prev=before(folder,plan,lock,sid)
    need(stage is not None,"모든 단계가 승인됐습니다. 재촬영하려면 --stage로 명시하세요.")
    sid=stage["id"]
    old=newest(folder,sid)
    if old and (old/"capture.json").exists() and not (old/"review.json").exists():
        oldr=read(old,"capture.json")
        need(explicit or (oldr["source"]!=source_key(folder,plan,sid) or oldr["based_on"]!=prev or
             not read(old,"measured.json")["passed"]),
             "이전 촬영본을 검토해 review를 실행하세요. 재촬영을 의도했으면 --stage를 지정하세요.")
    source=source_key(folder,plan,sid)
    d=next_folder(safe(folder,"validation/stages/"+sid),"r")
    print("단계",sid,d.name,flush=True)
    if "projection" in lock:
        from .bases.maintenance import run_bundled
        run_bundled("blender/stage_views",d/"stage.log","stage",folder.name,d.relative_to(folder).as_posix(),sid)
    else:
        call_blender("stage",folder,d,sid)
    if library.SELECTED in lock["inputs"]:
        from .bases.maintenance import blender_worker
        blender_worker("attachment", d / "attachment.log", folder.name, d.relative_to(folder).as_posix())
        if plan.get("appearance") and sid=="head":
            from .appearance import proportions
            proportions.run(folder,d)
    if sid=="assembly":
        # 수동 검토할 파일을 먼저 만들어 그 파일 그대로 인계한다.
        from .validation.functional import run
        out=d/"exchange"
        out.mkdir()
        write(out/"exchange.json",exchange(folder,plan,d,out,False))
        run(folder,plan,d)
        if local_check(plan, stage):
            from .deform.run import measure
            measure(folder, plan, safe(d, "checks/deformation"), d)
        if plan["version"]>=3 and plan["quality"]["fits"]:
            fit.run(folder,d)
        if plan.get("appearance"):
            from .appearance import run as appearance
            appearance.run(folder,plan,d/"candidate.blend",out/"asset.glb",d,read(folder,"appearance.json"))
    need(source==source_key(folder,plan,sid),"생성 도중 소스 변경")
    locked(folder)
    data=measured(folder,plan,lock,stage,d,make=True)
    write(d/"measured.json",data)
    if inspection.required(plan,stage):
        if plan.get("appearance"):
            from .appearance import display
            display.board(d,folder,plan,lock)
        else:
            inspection.page(folder,d,stage,plan,lock)
    files=hashes(d,captured(d,stage,plan,lock))
    capture={"id":sid,"revision":d.name,"created":clock(),"source":source,"files":files,
             "lock":sha(folder/"review_lock.json"),"based_on":prev}
    write(d/"capture.json",capture)
    draft={"stage":sid,"capture":sha(d/"capture.json"),"seen":sorted(k for k in files if k.endswith(".png")),
           "reviewer":"","decision":"hold","checks":review_items(plan,stage),"defects":[],"differences":[]}
    write(d/"review.draft.json",draft)
    if inspection.required(plan,stage):
        first=inspection.draft(plan,stage,d)
        if plan.get("appearance"):
            display.add_draft(d,first)
        write(d/"audit.draft.json",first)
        print(json.dumps({"stage":sid,"folder":d.relative_to(folder).as_posix(),
                          "next":"inspection.html에서 먼저 관찰하고 audit.draft.json 작성 후 audit를 실행하세요."},
                         ensure_ascii=False))
        return 0 if data["passed"] else 1
    from .validation.gallery import gallery
    gallery(folder,d,stage,plan,lock,data,approved=False)
    print(json.dumps({"stage":sid,"folder":d.relative_to(folder).as_posix(),**compact(data),
                      "visual":"pending","next":"비교 화면과 원본을 검토한 뒤 review.draft.json을 작성하세요."},ensure_ascii=False,indent=2))
    return 0 if data["passed"] else 1


def audit(folder):
    plan,lock=locked(folder)
    stage,previous=before(folder,plan,lock,"assembly")
    need(inspection.required(plan,stage),"신규 3형식 조립 작업에서만 audit를 사용합니다.")
    d=newest(folder,"assembly")
    need(d is not None and not (d/"audit.json").exists(),"감사할 미기록 조립 차수가 필요합니다.")
    data=check_run(folder,plan,lock,stage,previous,approved=False)
    if plan.get("appearance"):
        from .appearance import display
        display.check(d,read(d,"audit.draft.json"))
    record=inspection.seal(plan,stage,d)
    if plan.get("appearance"):
        print("실제 GLB 표정·재질·경계와 재생 검사",d/"appearance/report.html")
    if local_check(plan, stage):
        print("관절의 늘어남·눌림과 좌우 분리 검토", d/"checks/deformation/index.html")
    from .validation.gallery import gallery
    gallery(folder,d,stage,plan,lock,data,approved=False)
    print(json.dumps({"audit":record["decision"],"mode":record["mode"],**compact(data),
                      "next":"comparison.html과 실측을 대조한 뒤 review.draft.json을 작성하세요."},ensure_ascii=False))
    return 0 if record["decision"]=="pass" and data["passed"] else 1


def review(folder,sid):
    plan,lock=locked(folder)
    stage,previous=before(folder,plan,lock,sid)
    need(stage is not None,"모든 검토가 끝났습니다.")
    sid=stage["id"]
    d=newest(folder,sid)
    need(d is not None,sid+" 촬영이 필요합니다.")
    need(not (d/"review.json").exists(),"이미 기록한 차수입니다. 수정은 새 촬영으로 남기세요.")
    data=check_run(folder,plan,lock,stage,previous,approved=False)
    notes=read(d,"review.draft.json")
    check_notes(notes,read(d,"capture.json"),stage,d,plan)
    if inspection.required(plan,stage):
        need((d/"audit.json").is_file(),"점수 대조 전에 audit를 먼저 실행하세요.")
        inspection.confirm(plan,stage,d,notes,saving=True)
        if plan.get("appearance"):
            from .appearance import display
            display.check(d,read(d,"audit.json"))
    need(notes["decision"]!="pass" or data["passed"],"수치 또는 구조 미달을 승인할 수 없습니다.")
    notes["reviewed"]=clock()
    write(d/"review.json",notes)
    approved=notes["decision"]=="pass"
    from .validation.gallery import gallery
    gallery(folder,d,stage,plan,lock,data,approved=approved)
    print(json.dumps({"stage":sid,"decision":notes["decision"],"defects":notes["defects"]},ensure_ascii=False))
    return 0 if approved else 1


def status(folder,final=False):
    if not (folder/"review_lock.json").exists():
        print("원화 준비와 카메라 등록 전입니다. prepare → lock")
        return 1
    plan,lock=locked(folder)
    reports={}
    last=None
    for stage in plan["stages"]:
        sid=stage["id"]
        d=newest(folder,sid)
        try:
            if not d or not (d/"capture.json").is_file():
                raise ValueError("촬영 전 또는 실패한 촬영입니다. build로 진행하세요.")
            metrics=check_run(folder,plan,lock,stage,last,approved=True)
            reports[sid]={**compact(metrics),"visual":True,"revision":d.name}
            last=review_key(folder,sid)
        except (ValueError,OSError,KeyError,TypeError) as e:
            reason=str(e)
            if d and (d/"review.draft.json").exists() and not (d/"review.json").exists():
                if inspection.required(plan,stage) and not (d/"audit.json").exists() and "review.json" in reason:
                    reason="미감사 상태입니다. inspection.html 확인 후 audit를 실행하세요."
                elif "review.json" in reason:
                    reason="미검토 상태입니다. review.draft.json 작성 뒤 review를 실행하세요."
            print(json.dumps({"passed":False,"stopped_at":sid,"detail":reason,"scope":lock["coverage"],
                              "path":d.relative_to(folder).as_posix() if d else None},ensure_ascii=False))
            return 1
    result={"passed":True,"scope":lock["coverage"],"stages":reports,"published":False}
    if plan["version"]>=3:
        result["audit_mode"]=plan["quality"]["audit_mode"]
    file=folder/"delivery.json"
    if file.exists():
        meta=read(folder,"delivery.json")
        need(meta.get("handoff")==plan.get("handoff"),"잠근 인계 범위와 저장 기록이 다릅니다.")
        need(meta["review_sha256"]==last,"인계 이후 승인 내용이 바뀌었습니다.")
        verify_hashes(folder,meta["files"])
        need(set(outputs(plan))<=set(meta["files"]),"인계 파일 목록 오류")
        if plan.get("appearance"):
            from .appearance import run as appearance
            appearance.delivery(folder,plan,d,meta,lock)
        result["published"]=True
    else:
        result["passed"]=not final
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result["passed"] else 1


def outputs(plan):
    return [plan["name"]+".blend",plan["name"]+".glb","preview.png","comparison.html","comparison.png","README.md"]


def export_compare(d,a,b):
    from PIL import Image
    import numpy as np
    x,y=[np.asarray(Image.open(safe(dir_,name+".png",file=True)).convert("RGBA")) for dir_,name in (a,b)]
    need(x.shape==y.shape,"재검사 해상도 불일치")
    u,v=x[:,:,3]>127,y[:,:,3]>127
    shared=u&v
    need(shared.any(),"재개방 후 공통 전경 없음")
    return {"iou":float(shared.sum()/(u|v).sum()),"changed":int((u^v).sum()),
            "color_mae":float(np.abs(x[shared,:3].astype(float)-y[shared,:3]).mean())}


def exchange(folder,plan,d,out,video):
    import struct
    call_blender("reopen",folder,out,*(["video"] if video else []),blend=d/"candidate.blend")
    old=read(d,"shots.json")
    new=read(out,"shots.json")
    info=read(out,"reopen.json")
    measured=read(d,"measurements.json")
    need(set(old)==set(new) and info["inventory"]==measured["inventory"],"재개방한 장면의 구조가 바뀌었습니다.")
    repeated={}
    for k,row in old.items():
        for sub in ([None,"restored"] if "restored" in row else [None]):
            p,q=(row,new[k]) if sub is None else (row[sub],new[k][sub])
            for field in ("camera","visible","pose","landmarks"):
                need(p.get(field)==q.get(field),k+" 재개방 불일치 "+field)
            name=k+("_restored" if sub else "")
            score=export_compare(d,(d,name),(out,name))
            need(score["changed"]==0 and score["color_mae"]<.1,k+" 재개방 후 윤곽·색이 다릅니다.")
            repeated[name]=score
    glb=safe(out,"asset.glb",file=True)
    with glb.open("rb") as f:
        tag,ver,length,n,chunk=struct.unpack("<4sIII4s",f.read(20))
        need(tag==b"glTF" and ver==2 and chunk==b"JSON" and length==glb.stat().st_size and n<length,"GLB 헤더 오류")
        document=json.loads(f.read(n))
    need(not document.get("cameras") and not any("uri" in item for data in ("buffers","images")
         for item in document.get(data,[])),"카메라 또는 의존 파일이 GLB에 남아 있습니다.")
    call_blender("roundtrip",folder,out)
    roundtrip=read(out,"roundtrip.json")
    need(roundtrip["meshes"]==len(parts(plan)),"다시 가져온 메시 수 불일치")
    if plan["rig"]:
        need(roundtrip["bones"]>=info["inventory"]["deform_bones"],"교환본의 뼈 수가 부족합니다.")
    scores={}
    for label in ("front","side","back"):
        pair=export_compare(out,(out,"exchange_"+label),(out,"glb_"+label))
        need(pair["iou"]>=.995 and pair["color_mae"]<3, label+" 교환 전후 기본 자세의 형상·색 불일치 "+str(pair))
        scores[label]=pair
    result={"reopened":repeated,"glb":scores,"contents":roundtrip}
    from .handoff import active
    if active(plan):
        from .active_proof import pair
        from .appearance.glb import GLB
        result["stored"]=pair(folder,GLB(glb),d/"candidate.blend",info)
    return result


def publish(folder,video):
    from .validation.gallery import gallery,poster
    plan,lock=locked(folder)
    signature=all_accepted(folder,plan,lock)
    d=newest(folder,"assembly")
    names=outputs(plan)+(["previews/orbit.mp4","previews/orbit.json"] if video else [])
    for name in names+["delivery.json"]:
        p=safe(folder,name)
        need(not p.exists(), "기존 결과를 보존하세요. 새 작업 버전이 필요합니다. "+p.name)
    if video:
        need(shutil.which("ffmpeg"),"영상에 FFmpeg가 필요합니다. 영상이 필요 없으면 --video를 생략하세요.")
    out=d/"exchange"
    if video:
        video_out=next_folder(safe(folder,"validation/videos"),"v")
        # 최초 재개방·GLB 내보내기·재수입은 조립 승인 시 마쳤다. 영상은 같은 기본 자세로만 촬영한다.
        call_blender("reopen",folder,video_out,"orbit-only",blend=d/"candidate.blend")
        need(read(video_out,"reopen.json")==read(out,"reopen.json"),"회전 영상과 승인 장면의 재개방 결과 불일치")
        subprocess.run(["ffmpeg","-nostdin","-n","-v","error","-framerate","24","-i",str(video_out/"frames"/"%04d.png"),
                    "-frames:v","144","-c:v","libx264","-preset","medium","-crf","16","-threads","4",
                    "-pix_fmt","yuv420p","-movflags","+faststart",str(video_out/"orbit.mp4")],check=True)
        need((video_out/"orbit.mp4").stat().st_size>0,"영상이 비어 있습니다.")
        from .orbit import receipt
        video_record=receipt(d,video_out,video_out/"orbit.mp4")
    need(all_accepted(folder,*locked(folder))==signature,"내보내는 중 원본이나 판정이 변경됐습니다.")
    stage=plan["stages"][-1]
    metrics=read(d,"measured.json")
    gallery(folder,d,stage,plan,lock,metrics,approved=True,home=folder)
    poster(folder,d,plan,metrics,folder/"comparison.png")
    for source,rel in ((d/"candidate.blend",names[0]),(out/"asset.glb",names[1]),
                       (d/(plan["primary"]+".png"),"preview.png")):
        with source.open("rb") as a,safe(folder,rel).open("xb") as b:
            shutil.copyfileobj(a,b)
    if video:
        with (video_out/"orbit.mp4").open("rb") as a,safe(folder,"previews/orbit.mp4").open("xb") as b:
            shutil.copyfileobj(a,b)
        need(sha(folder/"previews/orbit.mp4")==video_record["movie"],"복사 중 영상 변경")
        write(folder/"previews/orbit.json",video_record)
    created=clock()
    label="부분 검증" if lock["coverage"]["scope"]=="limited" else "계획 구도 전체 검증"
    memo=["# "+plan["name"],"",created+" · "+label,
          "",plan["scope"],"","[비교 화면](comparison.html) · [비교표](comparison.png) · [작업지](PRODUCTION.md) · [검증](VALIDATION.md)",
          "",f"편집본은 `{names[0]}`, 교환본은 `{names[1]}`입니다.",
          "","원본과 같은 카메라로 측정한 전경의 겹침입니다. 입체의 동일 비율을 뜻하지 않습니다.",
          "","| 장면 | IoU | Dice |","|---|---:|---:|"]
    for k,v in metrics["views"].items():
        memo.append(f'| {k} | {100*v["iou"]:.2f}% | {100*v["dice"]:.2f}% |')
    if "form" in plan:
        memo += ["", "## 원본별 판정 범위", "",
                 "참고 그림의 전경·기준점·국소 차이는 진단용입니다. 인물의 닮음은 관찰 기록을 따릅니다."]
        for mode, label in (("illustration", "조형 참고"), ("measured", "실측 기준")):
            memo.append("- " + label + " · " + (", ".join(lock["coverage"]["form"][mode]) or "없음"))
        memo += ["", "소체 구분 · " + lock["coverage"]["form"]["body"]]
    if library.SELECTED in lock["inputs"]:
        model = read(folder, library.SELECTED)["model"]
        memo += ["", f'기준 소체 · [`{model["id"]}` 선정 기록]({library.SELECTED}) · {model["license"]}']
    if lock["coverage"]["missing"]:
        memo+=["","미확인 · "+", ".join(lock["coverage"]["missing"])]
    if plan["assumptions"]:
        memo+=["","## 가정",*["- "+s for s in plan["assumptions"]]]
    if "projection" in lock:
        from .reference.projection import ORTHO
        row=lock["projection"]["views"][plan["primary"]]
        mode="직교" if row["mode"]==ORTHO else "원근"
        memo+=["","## 촬영 기준","",f"대표 카메라는 {mode} 투영입니다. 거리 {row['distance_m']:.4f} m, 높이 {row['height_m']:.4f} m입니다.",
               "같은 시점과 투영에서 원화를 비교합니다. 별도 원근 사진은 가림과 인상을 확인할 때 씁니다.",
               f"시점별 기록은 `python -B -m tools camera-check {folder.name} --details`로 확인합니다."]
    memo+=["","## 검토 결과"]
    records=[]
    for phase in plan["stages"]:
        run=newest(folder,phase["id"])
        link=run.relative_to(folder).as_posix()
        note=read(run,"review.json")
        memo+=["",f'[{phase["title"]}]({link}/comparison.html) · [관찰 기록]({link}/review.json)']
        memo.extend("- "+s for s in note.get("differences",[]))
        records.extend([run/"comparison.html",run/"review.json",run/"capture.json"])
    if inspection.required(plan,stage):
        audit=read(d,"audit.json")
        kind="독립 외관 감사" if audit["mode"]=="independent" else "제작자 재검토 · 독립 감사 미실시"
        rel=d.relative_to(folder).as_posix()
        memo+=["",f"[{kind}]({rel}/audit.json) · [점수 없는 비교]({rel}/inspection.html) · [부위별 측정]({rel}/measured.json)"]
        records.extend([d/"audit.json",d/"audit.lock.json",d/"inspection.html",d/"measured.json"])
        if plan["quality"]["fits"]:
            records.extend([d/"checks/native_fit.json",d/"checks/glb_fit.json"])
            memo+=["",f"[편집본 결합]({rel}/checks/native_fit.json) · [교환본 결합]({rel}/checks/glb_fit.json)"]
    if video:
        memo+=["","[기본 자세 회전](previews/orbit.mp4)"]
    memo+=["","[재개방과 GLB 대조]("+out.relative_to(folder).as_posix()+"/exchange.json)"]
    if plan["rig"] or plan["wardrobe"]:
        memo+=["","[관절·의상 수치와 실패 여부]("+d.relative_to(folder).as_posix()+"/checks/result.json)"]
    if local_check(plan, stage):
        evidence_dir = d/"checks/deformation"
        records.extend(evidence_dir/f for f in ("index.html","summary.json","native.json","glb.json","settings.json"))
        memo+=["","[국소 변형과 좌우 분리 검사]("+evidence_dir.relative_to(folder).as_posix()+"/index.html)"]
    records.extend(out/k for k in ("shots.json","roundtrip.json","exchange.json","reopen.json"))
    records.extend(out.glob("*.png"))
    if plan.get("appearance"):
        from .appearance import run as appearance
        records.extend(appearance.files(d))
        records.append(folder/"appearance.json")
        if plan.get("gaze", {}).get("mode") == "rigid":
            memo.append(f"[가동 안구와 눈꺼풀]({rel}/appearance/gaze.html)")
        if library.SELECTED in lock["inputs"]:
            first=newest(folder,"head")
            records.extend([first/"proportions.json",first/"proportions.html"])
            memo.append(f'[선정한 소체의 전신 비례]({first.relative_to(folder).as_posix()}/proportions.html)')
        proof=read(d,"audit.json").get("target_proof",{})
        records.extend(safe(d,"target/"+k,file=True) for k in proof.get("images",{}))
        memo.extend(["",f"[실제 GLB 외관 검사 기록]({rel}/appearance/report.html)",
                     "지정 사용 뷰어 · "+(read(folder,"appearance.json")["target_viewer"] or "미지정 · 기준 렌더러만 확인")])
    write(folder/"README.md","\n".join(memo))
    record={"created":created,"review_sha256":signature,"scope":lock["coverage"],
            "exchange":out.relative_to(folder).as_posix(),"files":hashes(folder,records+[folder/k for k in names])}
    if "handoff" in plan:
        record["handoff"]=plan["handoff"]
    write(folder/"delivery.json",record)
    return status(folder,True)
