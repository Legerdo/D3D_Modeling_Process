"""새 인계 사본을 게시하지 않고 저장된 전신을 다시 검사한다."""
from contextlib import redirect_stdout
from html import escape
import io
import os
from pathlib import Path
import re
from types import SimpleNamespace
from urllib.parse import quote

from scripts import handoff, outputs, review_package, workflow
from scripts.base import ROOT, clock, need, next_folder, projects, read, safe, sha, write
from scripts.candidates import gates, policy
from . import assets, film, movement


def _root(folder):
    return safe(projects(), "_checks/active_delivery/"+folder.name)


def validate_destination(folder, directory):
    parent = _root(folder)
    need(re.fullmatch(r"r[0-9]{4,}",directory.parent.name) and directory.name=="Review"
         and directory==safe(parent,directory.parent.name+"/Review") and directory.parent.is_dir(),
         "검토판 경로는 이 작업의 독립 검사 차수여야 합니다.")


def _identity(folder):
    p=read(folder,"plan.json")
    name=p["name"]
    manifest=read(folder,"delivery.json")
    state=folder.parent/"current.json"
    result=dict(job=folder.name,delivery=sha(folder/"delivery.json"),plan=sha(folder/"plan.json"),
                current=sha(state) if state.exists() else None)
    for ext in (".blend",".glb"):
        key=name+ext
        result[key]=sha(safe(folder,key,file=True))
        need(result[key]==manifest["files"][key], "검토할 인계 원본이 변경됐습니다. "+key)
    return result


def _approved(folder):
    stream=io.StringIO()
    with redirect_stdout(stream):
        rc=(gates.dispatch(folder,SimpleNamespace(action="verify")) if policy.enabled(folder)
            else workflow.status(folder,final=True))
    need(rc==0,"작업지의 기존 승인 확인 실패 "+stream.getvalue()[:500])
    outputs.verify_visible(folder)


def _eligible(plan):
    need(handoff.active(plan) or plan.get("integration",{}).get("motion")=="active",
         "저장 동작이 없는 시범은 이 검토로 승격할 수 없습니다. 신규 가동 작업부터 진행하세요.")


def _home(folder,capture,root,result):
    def link(f,t):
        path=Path(os.path.relpath(f,root)).as_posix()
        return '<a href="'+quote(path,safe="/._-")+'">'+escape(t)+'</a>'
    p=read(folder,"plan.json")
    anchors=[link(capture/"appearance/gaze.html","시선·표정"),
             link(folder/"comparison.html","원화 비교"),
             link(folder/(p["name"]+".blend"),"편집본"),
             link(folder/(p["name"]+".glb"),"교환본")]
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(p['name'])} · 독립 전신 검토</title>
<style>*{{box-sizing:border-box}}body{{background:#eef2f4;font:16px/1.7 'Malgun Gothic',sans-serif;color:#152e39;margin:0;word-break:keep-all}}main{{max-width:920px;margin:6vh auto;border-radius:22px;background:white;padding:clamp(20px,4vw,52px)}}small{{color:#076f62;font-weight:bold}}h1{{margin:.2em 0}}nav{{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}}a{{color:#134555;text-decoration:none;padding:9px 14px;border-radius:8px;background:#e7f0f2;font-weight:bold}}a:first-child{{background:#076f62;color:#fff}}video{{width:100%;border-radius:10px;background:#1d2b38}}code{{overflow-wrap:anywhere;font-size:12px}}</style>
<main><small>D3D　/　가동 전신 독립 검토 · {root.name}</small><h1>{escape(p['name'].replace('_',' '))}</h1>
<p>BLEND와 GLB에 저장한 일곱 동작 · 24 fps · {result["frames"]:,}프레임. 손가락과 파지는 화면 시범입니다. 기존 모델 폴더는 그대로 유지합니다.</p>
<nav><a href="Review/Showroom.html">3D 전신 재생</a><a href="Review/Start.html">동작·정밀 검사</a>
<a href="Review/Showroom.html#face/30/neutral/worn">얼굴 30°</a><a href="Review/Showroom.html#face/45/neutral/worn">얼굴 45°</a>
{('<a href="Review/Showroom.html#hands">손가락</a><a href="Review/Showroom.html#grip">파지</a>' if result['hands'] else '')}</nav>
<video src="Review/Motion.mp4" preload="metadata" controls playsinline></video><nav>{''.join(anchors)}</nav>
<p>새 검토판은 인계된 파일을 참조합니다. 원본 또는 검토판을 이동하면 링크가 바뀝니다.</p>
<code>{escape(folder.name)}<br>GLB SHA-256　{result["asset"]}</code></main></html>"""


def run(arg, resume=None):
    folder,plan,capture,_=assets.delivery(arg)
    _eligible(plan)
    need(arg==folder.name and outputs.grouped(folder),"기존 인계를 가리키는 정확한 작업 ID를 지정하세요.")
    identity=_identity(folder)
    _approved(folder)
    if resume:
        need(re.fullmatch(r"r[0-9]{4,}",resume), "재개할 검토 번호를 확인하세요.")
        root=safe(_root(folder),resume)
        need(not (root/"result.json").exists() and read(root,"inputs.json")==identity,
             "이미 완료한 검토이거나 입력이 다릅니다. 새 검토를 사용하세요.")
    else:
        root=next_folder(_root(folder),"r")
        write(root/"inputs.json",identity)
    target=safe(root,"Review")
    validate_destination(folder,target)
    print("독립 전신 검토 · "+str(root.relative_to(ROOT)),flush=True)
    if not (target/"checksums.sha256").exists():
        movement.deliver_model(arg,trial=target)
    if not (target/"Motion.mp4").is_file():
        film.attach(arg,trial=target)
    result=review_package.verify(folder,review=target,trial=True)
    need(identity==_identity(folder),"검사 중 작업지 또는 모델 대장 변경")
    outputs.verify_visible(folder)
    page=_home(folder,capture,root,result)
    if (root/"Start.html").exists():
        need(safe(root,"Start.html",file=True).read_text("utf8").strip()==page.strip(),"기존 검토 홈을 보존하세요.")
    else:
        write(root/"Start.html",page)
    result.update(revision=root.name,when=clock(),index=sha(target/"checksums.sha256"),
                  home=sha(root/"Start.html"),entry=(root/"Start.html").relative_to(ROOT).as_posix())
    write(root/"result.json",result)
    return result


def check(arg, revision=None):
    folder,plan,_,_=assets.delivery(arg)
    _eligible(plan)
    _approved(folder)
    if revision is None:
        return review_package.verify(folder)
    need(re.fullmatch(r"r[0-9]{4,}",revision), "검토 번호 오류")
    root=safe(_root(folder),revision)
    review=safe(root,"Review")
    validate_destination(folder,review)
    record=read(root,"result.json")
    prior=read(root,"inputs.json")
    # 승인 이후 현재 모델 포인터가 넘어가도 이 차수의 작업지와 원본은 그대로 대조한다.
    now=_identity(folder)
    need(dict(prior,current=now["current"])==now and record["revision"]==revision and
         record["index"]==sha(safe(review,"checksums.sha256",file=True)) and
         record["home"]==sha(safe(root,"Start.html",file=True)), "검토 당시 인계나 구성 파일 불일치")
    result=review_package.verify(folder,review=review,trial=True)
    need(all(record[k]==v for k,v in result.items()),"보관한 독립 검토 결과와 재측정 불일치")
    return record
