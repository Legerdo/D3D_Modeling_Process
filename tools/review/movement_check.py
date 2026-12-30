"""전신 검사를 시작하기 전의 조립본 점검. 인계나 승인 자료는 만들지 않는다."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from scripts import environment, workflow
from scripts.base import ROOT, job, need, read, safe, sha
from scripts.candidates.gates import prior
from scripts.model_pipeline.rig_review import check_tracks
from tools.geometry.strides import LENGTHS
from .movement import _run, summary


def inspect_registration(profile):
    ids={c["id"]:c for c in profile["clips"]}
    need(len(ids)==len(profile["clips"]),"중복 동작 ID가 있습니다.")
    need(profile.get("fps")==24,"24 fps 동작 표본이 필요합니다.")
    required={}
    for name,n in LENGTHS.items():
        r=ids.get(name,{})
        need(r.get("samples")==n+1 and r.get("name")==name and r.get("bands"),
             name+"의 전체 동작 등록을 잠그기 전에 확인하세요.")
        need(r.get("cycle")== (name not in ("Walk","Run")),name+"의 복귀 유형을 확인하세요.")
        required[name]=n+1
    return required


def _call(folder, directory, action, *args):
    exe=environment.blender()
    need(exe,"Blender를 찾을 수 없습니다.")
    worker=safe(ROOT,"tools/review/movement_scene.py",file=True)
    cmd=[str(exe),"-b","--factory-startup","--disable-autoexec","-t","5","--python-exit-code","1",
         "-P",str(worker),"--",action,folder.name,"validation",str(directory),*map(str,args)]
    env={k:v for k,v in os.environ.items() if k.upper() not in {"PYTHONPATH","PYTHONHOME","PYTHONSTARTUP"}}
    output=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True,timeout=1500)
    console=(output.stdout+output.stderr).decode("utf8","replace")
    need(output.returncode==0,action+" 사전 검사 중단\n"+console[-1520:])
    return read(directory,action+".json")


def browser_load(asset,signature):
    """실제 외관 뷰어에서 가동 시료를 한 번 열어 그리기까지 확인한다."""
    from .morph_width import require
    need(asset.sha==signature,"3D 불러오기 전 교환본 변경")
    proof=require(asset)
    return dict(loaded=True,size=asset.path.stat().st_size,asset=signature,morph_programs=proof)


def precheck(arg, *, folds=False, panels=(),hip_reference=None):
    """잠근 기본 리그, 승인한 직전 단계, 조립 호출부를 사용한다. 재검수 중 점수는 공개하지 않는다."""
    folder=job(arg)
    plan,lock=workflow.locked(folder)
    order=[s["id"]for s in plan["stages"]]
    need(len(order)>1 and order[-1]=="assembly","전신 조립 계약을 확인하세요.")
    latest=workflow.newest(folder,"assembly")
    if latest is not None:
        need(not (latest/"inspection.html").exists() or (latest/"audit.json").exists(),
             "점수 없는 최초 외관 관찰 후에 다시 실행하세요.")
    profile=read(folder,"joints.json")
    counts=inspect_registration(profile)
    if plan.get('integration',{}).get('motion')=='active':
        from scripts.fullbody import validate
        validate(folder)
        counts={c['name']:c['samples']for c in profile['clips']}
    elif plan.get("handoff",{}).get("mode")=="active":
        from scripts.handoff import check_schedule, OPTICS
        counts=check_schedule(profile,read(folder,OPTICS)["clip"])
    workspace=safe(ROOT,"runtime/transient")
    workspace.mkdir(exist_ok=True,parents=True)
    if hip_reference:
        need(not folds and not panels and order[0]=="head","기본 소체의 허벅지 단면만 예측합니다.")
        with tempfile.TemporaryDirectory(dir=workspace,prefix="pose-")as temp:
            return _call(folder,Path(temp).resolve(),"hips",hip_reference)
    prior(folder,plan,lock,"assembly")
    source=workflow.newest(folder,order[-2])
    native=safe(source,"candidate.blend",file=True)
    need(read(source,"capture.json")["files"][native.name]==sha(native),"선행 장면 변경")
    signature=workflow.source_key(folder,plan,"assembly")
    with tempfile.TemporaryDirectory(dir=workspace,prefix="pose-")as temp:
        out=Path(temp).resolve()
        if folds:
            report=_call(folder,out,"folds",native,*panels)
            need(signature==workflow.source_key(folder,plan,"assembly"),"사전 진단 도중 조립 소스 변경")
            return report
        need(not panels,"--panel은 --folds에서만 지정합니다.")
        output=_call(folder,out,"assemble",native)
        check_tracks(out/"exchange/asset.glb",profile)
        # 이름만 남은 목·턱 단면이 없는지 비싼 관절 재생보다 먼저 확인한다.
        from .pose_batch import ReviewAsset
        from .nape import contours
        for_face=ReviewAsset(out/"exchange/asset.glb")
        opened=browser_load(for_face,output["asset"])
        cuts=contours(for_face,read(folder,"appearance.json")["slices"]) if (folder/"source/nape.json").is_file() else {}
        native_checks=_call(folder,out,"native_check")
        gltf_checks=_call(folder,out,"glb_check")
        from scripts.validation.fit import results
        fitted=results(folder,plan,out)
        if not all(fitted.values()):
            return dict(passed=False,load=opened, clips=counts, before_assembly=True, native=native_checks, glb=gltf_checks,
                        movement={}, trials=0, note="단독 의상 결합 실패. 교차한 부품을 고친 뒤 전신 검사를 다시 실행하세요.")
        trial=_run(folder,out/"candidate.blend",out/"exchange/asset.glb",out/"contact.json")
        need(output["asset"]==trial["asset"] and output["native"]==trial["native"],
             "자세 검사 중간 본문 변경")
        details=summary(trial)
        # 반복 재생하지 않고 이미 읽은 실측에서 실패한 연출 구간의 값을 남긴다.
        for label,row in trial["movements"].items():
            if "performance" in details[label]["failed"]:
                details[label]["performance"]=row["performance"]
            if "shell_orientation" in row:
                details[label]["shell_orientation"]=row["shell_orientation"]
        from .face_section import measure,routing
        from . import face_sweep
        face_review=routing(measure(folder,for_face))
        face_review["sweep"]=face_sweep.summary(face_sweep.evaluate(folder,for_face))
        need(signature==workflow.source_key(folder,plan,"assembly"),"점검 중 제작 소스가 변경됐습니다.")
        return dict(passed=bool(native_checks["passed"] and gltf_checks["passed"] and trial["conform"]
                                and not any(v["inspect"] for v in details.values())),
                    load=opened, clips=counts, before_assembly=True, native=native_checks, glb=gltf_checks,
                    movement=details, face_review=face_review, sections=cuts, hairline=trial.get('hairline'), trials=sum(counts.values()),
                    note="진단 결과입니다. 임시 장면은 삭제하며 최종 조립과 육안 판정은 별개입니다.")
