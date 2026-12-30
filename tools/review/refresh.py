"""폴더를 옮길 수 없을 때 검증된 가시 사본을 파일별로 갱신한다."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

from scripts import outputs, presentation
from scripts.base import ROOT, need, safe, sha, write, read
from . import assets


def _copy(source,target,digest):
    target.parent.mkdir(parents=True,exist_ok=True)
    with source.open("rb") as a, target.open("xb") as b:
        shutil.copyfileobj(a,b,1024*1024)
    need(sha(target)==digest,"파일 대조 실패 "+target.name)


def _retire(subject,directory,old,new,allow):
    """이전 작업지에 그대로 남은 승인 사본만 교체 대기 목록에 넣는다."""
    previous=old["preview"]
    missing=sorted(set(previous)-set(new["preview"]))
    if not missing:
        return []
    need(allow and old["job"]!=new["job"],"기존 파일이 빠집니다. 새 인계의 이전 미리보기 사본인 경우에만 --retire-copies를 사용하세요.")
    folder=safe(directory,old["job"])
    need(sha(safe(folder,"delivery.json",file=True))==old["delivery"],"이전 인계 기록 변경")
    need(sha(safe(folder,"Review/checksums.sha256",file=True))==previous.get("Review/checksums.sha256"),
         "이전 검토 목록 변경")
    removals=[]
    for name in missing:
        need(name.startswith("Review/") and not name.endswith("/")
             and presentation._allowed(name[len("Review/"):]),"이전 검토 자료의 사본 이외에는 수집으로 정리하세요. "+name)
        origin=safe(folder,name,file=True)
        visible=safe(subject,outputs.PREVIEW+"/"+name,file=True)
        need(origin.resolve(strict=True)==origin and visible.resolve(strict=True)==visible and
             sha(origin)==sha(visible)==previous[name],"이전 작업 원본이나 미리보기 사본이 달라졌습니다. "+name)
        removals.append((None,visible,previous[name],None))
    return removals


def _plan(subject,directory,stage,old,new,retire=False):
    old_view=old["preview"]
    view=new["preview"]
    removals=_retire(subject,directory,old,new,retire)
    need({k for k in view if k.endswith("/")}=={k for k in old_view if k.endswith("/")},
         "사본의 하위 폴더 구성이 다릅니다.")
    work=[]
    for name,digest in view.items():
        if name.endswith("/"):
            continue
        source=safe(stage,outputs.PREVIEW+"/"+name,file=True)
        to=safe(subject,outputs.PREVIEW+"/"+name)
        if old_view.get(name)!=digest:
            work.append((source,to,old_view.get(name),digest))
    for name in outputs._names(subject.name):
        if old["files"][name]!=new["files"][name]:
            work.append((safe(stage,name,file=True),safe(subject,name),old["files"][name],new["files"][name]))
    work.extend(removals)
    pointer=safe(directory,outputs.POINTER,file=True)
    need(read(directory,outputs.POINTER)==old,"작업 중 최신 인계가 바뀌었습니다.")
    staged=safe(stage,outputs.POINTER,file=True)
    if work or sha(pointer)!=sha(staged):
        work.append((staged,pointer,sha(pointer),sha(staged)))
    return work


def _transfer(items,stash,verify):
    """전체 백업과 파일별 대조가 끝난 뒤에만 변경하며 최신 대장은 마지막에 교체한다."""
    backup={}
    stash.mkdir()
    for i,(source,dest,prior,expected) in enumerate(items):
        need(dest.resolve()==dest,"사본 연결 경로가 있습니다.")
        if source is None:
            need(prior is not None and expected is None,"검증된 이전 사본이 필요합니다.")
        else:
            need(source.resolve(strict=True)==source and sha(source)==expected,
                 "준비한 파일의 경로 또는 내용이 바뀌었습니다.")
        if prior is not None:
            copy=stash/str(i)
            _copy(dest,copy,prior)
            backup[dest]=copy
        else:
            need(not dest.exists(),"같은 이름의 새 자료가 있습니다.")
    replaced=[]
    held_files={}
    try:
        for source,dest,prior,expected in items:
            need(dest.resolve()==dest,"출력 경로가 달라졌습니다.")
            if source is None:
                need(sha(dest)==prior,"사본 변경을 감지했습니다. "+dest.name)
                held=stash/("replaced-"+str(len(replaced)))
                os.replace(dest,held)
                held_files[dest]=held
                replaced.append((dest,prior,expected))
                need(sha(held)==prior,"파일을 옮기는 동안 변경이 생겼습니다. "+dest.name)
                continue
            if prior is None:
                # 같은 볼륨의 배타적인 파일 생성으로 사용자가 방금 추가한 파일을 보존한다.
                os.link(source,dest)
            else:
                need(sha(dest)==prior,"편집을 감지하여 취소합니다. "+dest.name)
                os.replace(source,dest)
            replaced.append((dest,prior,expected))
        verify()
    except BaseException:
        errors=[]
        for dest,prior,expected in reversed(replaced):
            try:
                need(dest.resolve()==dest,"복원할 파일 경로가 달라졌습니다.")
                if expected is None:
                    need(not dest.exists(),"복구 전에 새 자료가 발견됐습니다.")
                    os.link(held_files[dest],dest)
                    continue
                need(sha(dest)==expected,"교체 도중 사본이 변경되었습니다.")
                if prior is None:
                    dest.unlink()
                else:
                    os.replace(backup[dest],dest)
            except (OSError,ValueError) as exc:
                errors.append(str(exc))
        if errors:
            (stash/"keep").write_text("\n".join(errors),encoding="utf8")
            raise ValueError("파일 복구를 마치지 못해 백업을 유지했습니다. "+str(stash))
        raise


def refresh(name,apply=False,*,retire=False):
    folder,plan,_,_=assets.delivery(name)
    need(outputs.grouped(folder) and folder.name==name,"승인한 작업 ID를 지정하세요.")
    subject=outputs._subject(folder)
    need(subject.name==plan["name"] and subject.resolve(strict=True)==subject,"모델 경로가 다릅니다.")
    directory=folder.parent
    # 수집과 동일한 검증 명령을 거친다. 작업 대장과 사용자의 판독 상태는 고치지 않는다.
    check=subprocess.run([sys.executable,"-B","pipeline.py","verify",name],
                         cwd=ROOT,capture_output=True,timeout=1500)
    need(check.returncode==0,"승인 대조 실패 "+(check.stdout+check.stderr).decode("utf8","replace")[-550:])
    with outputs._exclusive(directory,"publish"):
        old=outputs._current(subject,directory)
        need(old and old["version"]==2,"파일별 대장이 있는 이전 인계가 필요합니다.")
        outputs.verify_visible(safe(directory,old["job"]))
        meta=outputs._checked_delivery(folder)
        work=safe(ROOT,"runtime/transient")
        work.mkdir(parents=True,exist_ok=True)
        stage=Path(tempfile.mkdtemp(prefix="refresh-",dir=work))
        stash=stage/"previous"
        try:
            keys=outputs._names(subject.name)
            for k in keys[:2]:
                _copy(safe(folder,k,file=True),stage/k,meta["files"][k])
            preview=presentation.prepare(folder,stage/outputs.PREVIEW,meta)
            write(stage/outputs.INDEX,outputs._page(folder,meta,stage))
            current=dict(version=2,preview=preview,job=folder.name,delivery=sha(folder/"delivery.json"),
                         files={k:sha(stage/k)for k in keys})
            write(stage/outputs.POINTER,current)
            items=_plan(subject,directory,stage,old,current,retire)
            amount=sum(s.stat().st_size for s,*_ in items if s is not None)
            if apply:
                outputs.verify_visible(safe(directory,old["job"]))
                _transfer(items,stash,lambda:outputs.verify_visible(folder))
            return dict(job=name,previous=old["job"],count=len(items),bytes=amount,updated=apply,
                        retired_copies=sum(src is None for src,*_ in items))
        finally:
            if not (stash/"keep").exists():
                need(stage.parent==work and stage.resolve(strict=True)==stage and stage.name.startswith("refresh-"),
                     "임시 폴더 범위가 달라졌습니다.")
                shutil.rmtree(stage)
