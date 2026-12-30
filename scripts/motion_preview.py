"""완성 사본을 모으는 단계에서만 사용하는 전신 열람판. 기존 검토판과 원본 자산을 보존한다."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import ROOT, need, read, safe, sha
from .environment import blender


def hand_data(asset, info, scratch):
    """표준 화면과 전용 화면의 별도 손 검사가 같은 GLB·판정 기준을 사용한다."""
    if not info["supports_hands"]:
        return None,[]
    exe=blender()
    need(exe,"손 피부와 관절의 가동 점검에는 Blender가 필요합니다.")
    hands=Path(scratch)/"hands.json"
    run=subprocess.run([exe,"-b","--factory-startup","--disable-autoexec",
                        "--python-exit-code","1","-P",str(ROOT/"tools/geometry/hand_pose.py"),
                        "--",str(asset),str(hands)],capture_output=True,timeout=300,cwd=ROOT)
    need(run.returncode==0,"손 자세 계산 실패 "+(run.stdout+run.stderr)[-1400:].decode("utf8","replace"))
    report=json.loads(hands.read_text(encoding="utf8"))
    need(report["asset"]==info["asset"],"손가락 점검과 인계본의 지문이 다릅니다.")
    need(report["titles"],"양손이 함께 통과한 자세가 없습니다.")
    return hands,report["held"]


def prepare_motion(folder, dest, meta, *, video=True):
    plan=read(folder,"plan.json")
    if plan.get("kind")!="character" or not plan.get("rig") or not plan.get("appearance"):
        return
    from tools.review.standard_motion import describe, build
    base=plan["name"]
    asset=dest.parent/(base+".glb")
    info=describe(asset,plan,read(folder,"appearance.json"))
    if not info:
        print("공용 전신 동작판 적용 대상이 아닙니다. 별도 리그와 움직임을 확인하세요.")
        return
    need(meta["files"][asset.name]==sha(asset),"동작판과 인계 GLB가 다릅니다.")
    temp=safe(ROOT,"runtime/transient")
    temp.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=temp,prefix="preview-") as scratch:
        poses=None
        if not info["native"]:
            cfg=read(folder,"appearance.json")
            if not cfg.get("grounding") or not (folder/"reference/d3d-topology/selection.json").is_file():
                print("공용 기준망이나 발 지지면이 없어 자동 동작을 생성할 수 없습니다.")
                return
            poses=Path(scratch)/"poses.json"
            exe=blender()
            need(exe,"열람용 동작을 계산할 Blender가 없습니다.")
            subprocess.run([exe,"-b","--factory-startup","--disable-autoexec",str(dest.parent/(base+".blend")),
                            "--python-exit-code","1","-P",str(ROOT/"tools/review/preview_pose.py"),
                            "--",str(poses),str(folder/"appearance.json")],check=True,timeout=240,cwd=ROOT)
        room=dest/"Review"/"Showroom.html"
        room.parent.mkdir(exist_ok=True)
        hands,held=hand_data(asset,info,scratch)
        if held:
            print("손가락 자세 보류",held)
        build(room,asset,info,poses,hands)
        from .appearance import runtime
        engine,_=runtime.selected()
        node=shutil.which("node")
        need(node,"동작판 실제 재생 점검에 Node.js가 필요합니다.")
        subprocess.run([node,str(ROOT/"tools/review/preview_capture.cjs"),str(engine),runtime.browser(),
                        str(room),(shutil.which("ffmpeg") or "") if video else ""],
                       cwd=ROOT,timeout=720,check=True,env=runtime.clean_env())


def refresh_room(folder):
    """디렉터리 교체가 차단된 환경에서 현재 승인본의 표준 동작판만 갱신한다."""
    import os
    from . import outputs
    from .base import write

    need(outputs.grouped(folder), "모델별 최신 인계를 지정하세요.")
    subject=outputs._subject(folder)
    directory=folder.parent
    room_key="Review/Showroom.html"
    pointer=safe(directory,outputs.POINTER,file=True)
    with outputs._exclusive(directory,"publish"):
        current=outputs._current(subject,directory)
        need(current and current["version"]==2 and current["job"]==folder.name,
             "선택한 인계가 현재 사본이 아닙니다.")
        outputs.verify_visible(folder)
        need(room_key in current["preview"] and not (folder/room_key).exists(),
             "기존 전용 검토판은 유지합니다. 표준판만 갱신할 수 있습니다.")
        room=safe(subject,outputs.PREVIEW+"/"+room_key,file=True)
        old_hash=sha(pointer)
        meta=outputs._checked_delivery(folder)
        with tempfile.TemporaryDirectory(dir=directory,prefix=".preview-") as tmp:
            base=Path(tmp)
            for key in outputs._names(subject.name)[:2]:
                shutil.copyfile(safe(folder,key,file=True),base/key)
                need(sha(base/key)==meta["files"][key],"인계본 불일치 "+key)
            dest=base/outputs.PREVIEW
            dest.mkdir()
            prepare_motion(folder,dest,meta,video=False)
            new=safe(dest,room_key,file=True)
            updated=dict(current,preview={**current["preview"],room_key:sha(new)})
            write(base/"next.json",updated)
            outputs.verify_visible(folder)
            shutil.copyfile(room,base/"prior.html")
            shutil.copyfile(pointer,base/"prior.json")
            need(sha(base/"prior.html")==current["preview"][room_key]==sha(room)
                 and sha(base/"prior.json")==old_hash==sha(pointer),"갱신 중 사본 변경")
            os.replace(new,room)
            try:
                os.replace(base/"next.json",pointer)
                outputs.verify_visible(folder)
            except BaseException:
                os.replace(base/"prior.html",room)
                os.replace(base/"prior.json",pointer)
                raise
    print("동작판 갱신",room)


if __name__=="__main__":
    import argparse
    from . import environment
    from .base import job
    parser=argparse.ArgumentParser(description="현재 인계의 표준 동작판만 다시 생성하고 검증합니다.")
    parser.add_argument("job")
    environment.use_library()
    refresh_room(job(parser.parse_args().job))
