"""점수 노출 전의 관찰 자료와 최초 판정을 촬영 차수에 묶는다."""
import html
import os
from urllib.parse import quote

from ..base import END, clock, need, nonempty, read, safe, sha, write
from ..quality import details_at

QUESTIONS={
    "identity":"원화와 처음 보이는 차이가 무엇이며 대상의 인상·기능에 어떤 영향을 주는가?",
    "rotation":"회전과 상하 사선에서 두께·측면·숨은 면·접합 상태가 어떻게 보이는가?",
    "assembly":"장착 전후와 교환본에서 가림·간섭·부품 위치가 어떻게 달라지는가?",
}


def required(plan,stage):
    return plan["version"]>=3 and stage["id"]==END


def focus(plan,stage):
    if plan["version"]==2:
        return {}
    notes={"detail/"+x["id"]:x["focus"] for x in details_at(plan,stage["id"])}
    if "form" in plan:
        from ..form.contract import questions as form_questions
        notes.update(form_questions(plan, stage["id"]))
    order={p["id"]:i for i,step in enumerate(plan["stages"]) for p in step["parts"]}
    for key in ("surfaces","fits"):
        for item in plan["quality"][key]:
            members=item["parts"] if key=="surfaces" else item["inside"]+item["shell"]
            first=plan["stages"][max(order[k] for k in members)]["id"]
            if stage["id"] in (first,END):
                notes[key+"/"+item["id"]]=item["why"]
    return notes


def questions(plan,stage):
    checks=dict(QUESTIONS)
    if plan["rig"]:
        checks["motion"]="가동 중과 복귀 시 표면의 틈·홈·단차와 움직임은 어떻게 보이는가?"
    checks.update(focus(plan,stage))
    return checks


def page(job,d,stage,plan,lock):
    """측정값·제작자 판단·후속 판정은 이 화면에 넣지 않는다."""
    def figure(path,title):
        url=quote(os.path.relpath(path,d).replace("\\","/"))
        label=html.escape(title)
        return f'<figure><figcaption>{label}</figcaption><a href="{url}"><img loading="lazy" alt="{label}" src="{url}"></a></figure>'
    blocks=['<!doctype html><html lang="ko"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            '<title>조립 외관 검토</title><style>body{font:16px/1.6 sans-serif;background:#f4f3f0;color:#213740;margin:3% auto;max-width:1280px;padding:1rem}div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,350px),1fr));gap:1rem}figure{margin:0}img{width:100%;height:auto}figcaption{overflow-wrap:anywhere}h2{border-top:1px solid #80969c;padding-top:.5rem}</style>',
            '<h1>조립 외관 검토</h1><p>이미지를 눌러 원본 크기로 보세요. 먼저 차이를 기록한 뒤 검사값을 대조하세요.</p>']
    for label,text in questions(plan,stage).items():
        blocks.append('<p><b>'+html.escape(label)+'</b>　'+html.escape(text)+'</p>')
    for key in stage["views"]:
        blocks.append('<h2>'+html.escape(key)+'</h2><div>')
        blocks.append(figure(safe(job,lock["reference"]+"/"+key+"_subject.png",file=True),"원화"))
        blocks.append(figure(d/(key+".png"),"모델"))
        if (d/(key+"_restored.png")).is_file():
            blocks.append(figure(d/(key+"_restored.png"),"복원"))
        blocks.append('</div>')
    blocks.append('<h2>부위별 확대 · 왼쪽 원화 / 오른쪽 모델</h2>')
    for row in plan["quality"]["details"]:
        blocks.append(figure(d/"details"/(row["id"]+".png"),row["id"]))
    blocks.append('<h2>사선·회전·가동·가림·형식 비교</h2><div>')
    for key in read(d,"measurements.json")["inspection"]:
        blocks.append(figure(d/(key+".png"),key))
    for sub in ("exchange","checks"):
        for path in sorted(safe(d,sub).rglob("*.png")):
            blocks.append(figure(path,path.relative_to(d).with_suffix("").as_posix()))
    blocks.append('</div></html>')
    write(d/"inspection.html","\n".join(blocks))


def draft(plan,stage,d):
    return dict(capture=sha(d/"capture.json"),mode=plan["quality"]["audit_mode"],reviewer="",
                decision="hold",observations={k:"" for k in questions(plan,stage)},defects=[])


def validate(plan,stage,d,record):
    expected=draft(plan,stage,d)
    need(record["capture"]==expected["capture"] and record["mode"]==expected["mode"],
         "감사 차수 또는 검토 방식이 다릅니다.")
    reviewer=nonempty(record["reviewer"],"감사자").strip().casefold()
    author=plan["quality"]["author"].strip().casefold()
    need((reviewer!=author)==(record["mode"]=="independent"),"제작자와 감사자의 역할을 확인하세요.")
    answers=record["observations"]
    need(isinstance(answers,dict) and set(answers)==set(expected["observations"]),"감사 항목 누락")
    for k,v in answers.items():
        need(len(nonempty(v,k).strip())>=8,k+" 부위와 차이를 구체적으로 적으세요.")
    issues=record["defects"]
    need(isinstance(issues,list) and all(isinstance(v,str) and v.strip() for v in issues),"감사 결함 목록 오류")
    need(record["decision"]==("hold" if issues else "pass"),"감사 보류와 결함을 함께 기록하세요.")


def seal(plan,stage,d):
    record=read(d,"audit.draft.json")
    validate(plan,stage,d,record)
    record["reviewed"]=clock()
    write(d/"audit.json",record)
    write(d/"audit.lock.json",{"sha256":sha(d/"audit.json")})
    return record


def confirm(plan,stage,d,review,*,saving=False):
    record=read(d,"audit.json")
    validate(plan,stage,d,record)
    key=sha(safe(d,"audit.json",file=True))
    need(read(d,"audit.lock.json")=={"sha256":key},"보존한 감사 기록이 바뀌었습니다.")
    if saving:
        review["audit_sha256"]=key
    need(review.get("audit_sha256")==key,"최초 외관 감사 변경")
    need(record["decision"]=="pass" or review["decision"]=="hold","외관 감사에서 보류한 차수입니다.")
    return record
