"""독립 검토 전용. 지정한 작업 ID와 봉인된 검토 차수만 링크하며 모델과 영상을 복제하지 않는다."""
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

from scripts.base import ROOT, clock, model_name, need, next_folder, projects, read, safe, sha, write
from . import assets, delivery_trial, sole_coverage


def selection(values):
    pairs=[]
    for item in values:
        key,separator,number=item.partition("/")
        need(separator and re.fullmatch(r"r[0-9]{4,}",number) and model_name(key) and
             Path(key).name==key and "\\" not in key and ":" not in key,
             "독립 검토는 작업ID/r0001 형식으로 지정하세요.")
        pairs.append((key,number))
    need(pairs and len(set((k.casefold(),v)for k,v in pairs))==len(pairs),
         "검토할 작업·차수의 중복이나 빈 목록을 확인하세요.")
    return pairs


def card(base,key,revision):
    # 최신 포인터로 다른 작품을 대신 읽지 않는다. 검증 실패는 빈 카드로 바꾸지 않는다.
    proof=delivery_trial.check(key,revision)
    folder,plan,capture,_=assets.delivery(key)
    room=delivery_trial._root(folder)/revision
    review=room/"Review"
    result=read(review,"report/motion.json")
    gaze=read(capture,"appearance/gaze.json")
    cross=gaze["combined"]
    film=read(review,"report/film.json")
    ledger=read(folder,"delivery.json")
    # 발 접지와 피부 교차가 양호해도 신발의 밑면이 열려 있을 수 있다.
    ground=(read(folder,"appearance.json").get("grounding") or {}).get("parts", [])
    shoe=None
    if ground and not set(ground).intersection(plan["gaze"]["skin"]):
        shoe=sole_coverage.check(key,poses=[("Yoga",824),("Jump",20)])
        need(shoe["asset"]==proof["asset"],"신발과 전신의 검사 대상이 달라졌습니다.")
    def href(path):
        return quote(Path(os.path.relpath(path,base)).as_posix(),safe="/-._")
    def source(path):
        tag=path.relative_to(folder).as_posix()
        need(sha(safe(folder,tag,file=True))==ledger["files"].get(tag),"검토할 사진의 인계 지문이 다릅니다.")
        return href(path)
    pictures={}
    for group in ("face_worn","face_base","worn"):
        angles=(0,45,90,135,180,225,270,315) if group=="worn" else (0,45,60,90,270,300,315)
        for angle in angles:
            tag=group+f"_{angle:03d}"
            file=capture/"appearance/images"/(tag+".png")
            if file.relative_to(folder).as_posix()in ledger["files"]:
                pictures[tag]=source(file)
    need("worn_000" in pictures and "face_worn_000"in pictures,"필수 정면 이미지 누락")
    clips=result["movements"]
    hello=result["greeting_eyes"]["clip"]
    leads=clips[hello]["performance"]["hops"]
    widths=[(float(v["thin"]["ratio"]),name,part,int(v["thin"]["frame"]))
            for name,row in clips.items() for part,v in row["limbs"].items() if v.get("thin")]
    need(widths,"단면 측정 누락")
    width,action,part,frame=min(widths)
    return dict(job=key,revision=revision,title=read(folder,"source/optics.json")["title"],
                name=plan["name"],asset=proof["asset"],native=proof["native"],home=href(room/"Start.html"),
                detail=href(review/"Start.html"),view=href(review/"Showroom.html"),gaze=source(capture/"appearance/gaze.html"),
                video=href(review/"Motion.mp4"),video_sha256=film["video"],chapters=film["chapters"],
                pictures=pictures,eyes=len(gaze["rows"]),cross=len(cross["rows"]),
                oral=len(cross["oral"]["rows"]) if cross.get("oral") else None,
                hands=proof["hands"],shots=proof["angle_count"],morph=proof["morph_parts"],
                hops=[v["peak"] for v in leads],hello=hello,frames=proof["frames"],clips=len(proof["clips"]),
                narrow=dict(clip=action,part=part,frame=frame,ratio=width),
                off="wardrobe" in result,sole=shoe,hash=sha(room/"result.json"))


def create(values):
    pairs=selection(values)
    parent=safe(projects(),"_checks/active_delivery/lineup")
    rows=[card(parent/"reserved",k,v)for k,v in pairs]
    need(all(row["chapters"]==rows[0]["chapters"]for row in rows),"영상의 공통 구간이 다릅니다.")
    template=Path(__file__).with_suffix(".html").read_text("utf8")
    config=dict(created=clock(),items=rows)
    data=json.dumps(config,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    out=next_folder(parent,"r")
    write(out/"items.json",config)
    write(out/"Start.html",template.replace("%%DATA%%",data))
    return dict(entry=(out/"Start.html").relative_to(ROOT).as_posix(),count=len(rows),
                motions=sum(r["frames"] for r in rows),hands=sum(r["hands"] or 0 for r in rows))
