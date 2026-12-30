"""인계 사본과 일치하는 회전 영상의 임시 재촬영만 정리한다."""
from pathlib import Path
import json
import os
import shutil
import subprocess

from scripts.base import need, read, safe, sha, job
from scripts import outputs


def _snapshot(path):
    """연결 경로와 작업 중 변경된 대상이 있으면 내용을 지우기 전 중단한다."""
    result={}
    for home in (path,path/"frames"):
        for item in os.scandir(home):
            facts=item.stat(follow_symlinks=False)
            need(not item.is_symlink() and not getattr(facts,"st_file_attributes",0)&1024,
                 "연결 경로는 지우지 않습니다. "+item.name)
            current=Path(item.path)
            if current==path/"frames":
                need(item.is_dir(follow_symlinks=False),"프레임 폴더 오류")
                continue
            need(item.is_file(follow_symlinks=False),"예상하지 않은 하위 폴더 "+item.name)
            rel=current.relative_to(path).as_posix()
            need(current.resolve(strict=True).is_relative_to(path),"영상 임시 경로 이탈")
            result[rel]=(facts.st_size,facts.st_mtime_ns)
    return result


def clean_video(arg, apply=False):
    """편집 파일이나 조립 근거에 손대지 않고, 전달된 영상과 동명이 겹치는 작업 폴더 하나만 검사한다."""
    folder=job(arg)
    need(outputs.grouped(folder),"현재 프로젝트 단위의 작업 ID가 필요합니다.")
    meta=read(folder,"delivery.json")
    root=folder.parent
    pointer=read(root,"current.json")
    need(pointer["job"]==folder.name and pointer["delivery"]==sha(folder/"delivery.json"),
         "현재 인계 중인 작업만 정리할 수 있습니다.")
    outputs.verify_visible(folder)
    movie="previews/orbit.mp4"
    expected=meta["files"].get(movie)
    video=safe(folder,"validation/videos")
    if not expected or not video.exists() or not any(video.iterdir()):
        return dict(removed=False,files=0,bytes=0)
    need(sha(safe(folder,movie,file=True))==expected,"인계한 영상이 바뀌었습니다.")
    plan=read(folder,"plan.json")
    compatible=[]
    for sub in video.iterdir():
        if sub.name.startswith("v") and sub.name[1:].isdigit():
            path=safe(video,sub.name)
            if path.is_dir() and safe(path,"orbit.mp4").is_file() and sha(path/"orbit.mp4")==expected:
                compatible.append(path)
    need(len(compatible)==1,"같은 회전 영상의 작업 경로를 하나로 정할 수 없습니다.")
    path=compatible[0].resolve(strict=True)
    need(path.parent==video.resolve(strict=True) and path.is_relative_to(folder.resolve(strict=True)),
         "회전 영상 임시 범위가 다릅니다.")
    need(not any(q.startswith(path.relative_to(folder).as_posix()+"/")for q in meta["files"]),
         "전달한 근거는 지울 수 없습니다.")
    frames=safe(path,"frames")
    need(frames.is_dir() and frames.resolve(strict=True)==path/"frames","회전 프레임 위치를 확인하세요.")
    known={"reopen.json","reopen.log","orbit.mp4"}
    separate = "previews/orbit.json" in meta["files"]
    if not separate:
        known.update(("shots.json","asset.glb","exchange_front.png","exchange_side.png","exchange_back.png"))
        known.update(s+".png"for s in plan["stages"][-1]["views"])
        known.update(k+"_restored.png" for k,row in read(safe(folder,meta["exchange"]),"shots.json").items()
                     if "restored" in row)
    known.update("frames/%04d.png"%i for i in range(144))
    files=_snapshot(path)
    need(set(files)==known,"별도 작업 파일 또는 미완성 프레임이 있습니다. "+str(sorted(known^files.keys())[:4]))
    approved=safe(folder,meta["exchange"])
    need(read(approved,"reopen.json")==read(path,"reopen.json"),"인계 장면의 재개방 기록과 다릅니다.")
    if separate:
        from scripts.orbit import receipt
        record=safe(folder,"previews/orbit.json",file=True)
        need(sha(record)==meta["files"]["previews/orbit.json"] and
             read(folder,"previews/orbit.json")==receipt(approved.parent,path,path/"orbit.mp4"),
             "회전 영상에 연결된 편집본·교환본 또는 촬영 지문이 바뀌었습니다.")
    else:
        need(sha(safe(approved,"asset.glb",file=True))==sha(path/"asset.glb"),"작업본 GLB가 승인본과 다릅니다.")
        need(set(read(approved,"shots.json"))==set(read(path,"shots.json")),"다른 작업 구도입니다.")
    ffprobe=shutil.which("ffprobe")
    need(ffprobe,"영상 검증에 ffprobe가 필요합니다.")
    raw=subprocess.run([ffprobe,"-v","error","-count_frames","-select_streams","v:0","-show_entries",
                        "stream=width,height,nb_read_frames,r_frame_rate","-of","json",str(folder/movie)],
                       check=True,capture_output=True,timeout=120)
    stream=json.loads(raw.stdout)["streams"][0]
    need(int(stream["nb_read_frames"])==144 and stream["width"]==stream["height"]==960
         and stream["r_frame_rate"]=="24/1","최종 영상의 길이·화면이 다릅니다.")
    summary=dict(removed=False,frames=144,files=len(files),bytes=sum(size for size,_ in files.values()),
                 video=expected,job=folder.name)
    if apply:
        need(_snapshot(path)==files,"정리 대상이 변경됐습니다.")
        for k in sorted(files):
            f=path/k
            need(f.resolve(strict=True)==f and f.is_relative_to(path),"정리 경로 재확인 실패")
            f.unlink()
        frames.rmdir()
        path.rmdir()
        if not any(video.iterdir()):
            video.rmdir()
        summary["removed"]=True
    return summary
