"""기존 모델의 검토 화면을 가리키는 단일 로컬 색인. 원본 파일은 복제하지 않고 얼굴 대조에는 축소본만 넣는다."""
from html import escape
import json
from pathlib import Path
from urllib.parse import quote

from scripts.base import ROOT, read, safe, sha, need
from tools.geometry.strides import LENGTHS
from .turns import plan as poses

STAMP="<!-- d3d-motion-library-v1 -->"


def keyframes(report):
    """모델별 동작명이 다른 인사와 소체 컷도 같은 줄에 맞춘다."""
    result={}
    for sheet,rows in poses(report).items():
        for i,row in enumerate(rows):
            name=row["action"]
            label="Body" if sheet=="base" else name if name in LENGTHS else "Hello"
            result.setdefault(label,[]).append({
                "sheet":sheet,"row":i,"label":row["title"],"frame":row["frame"],
                "mode":row["mode"],"clip":name})
    return result


def compact(profile, movements):
    """본문 표에 쓸 최소·최대값과 방향을 먼저 정한다. 모르는 단면은 수치 0으로 채우지 않는다."""
    codes={"calf":"무릎","foot":"발목","thigh":"고관절","pelvis":"골반","upperarm":"위팔",
           "lowerarm":"팔꿈치","hand":"손목","clavicle":"쇄골","spine_01":"허리",
           "spine_02":"몸통","spine_03":"등","neck_01":"목","head":"머리"}
    by_zone={}
    for prefix,title in codes.items():
        for side,tag in (("_l","왼쪽"),("_r","오른쪽"),("","중앙")):
            bone=profile["joints"].get(prefix+side)
            if bone:
                for name in bone.get("bands",[]):
                    by_zone.setdefault(title,{})[name]=tag
    out={}
    for label,m in movements.items():
        if not m:
            continue
        need(m["passed"] and not m["failures"],label+"의 피부 단면을 재검토하세요.")
        clip=label if label in LENGTHS else "Hello"
        need(clip not in out,"인사 비교는 모델마다 한 동작이어야 합니다.")
        zones={}
        for zone,reference in by_zone.items():
            data=[(m["bands"][k],hand) for k,hand in reference.items() if k in m["bands"]]
            if not data:
                continue
            sides={}
            for mode in ("native","glb"):
                stats=[]
                for attr in ("width","area","min","max"):
                    series=[(*sample[mode][attr],hand) for sample,hand in data]
                    v,t,s=(min if attr!="max" else max)(series,key=lambda item:item[0])
                    need(1<=t<=m["frames"] and v>0,"가동 단면에 유효하지 않은 시점이나 비율이 있습니다.")
                    stats.append([v,t,s])
                sides[mode]=stats
            zones[zone]=sides
        out[clip]=dict(clip=label,zones=zones,frames=m["frames"],error=m["max_mm"])
    return out


def panel_data(path, plan, document, full):
    results={k:v.get("posed_bands")for k,v in document["movements"].items()}
    if not all(results.values()):
        if not full:
            return ""
        from .movement import check_bands
        measured=check_bands(path.name)
        need(measured["passed"] and measured["asset"]==document["asset"] and
             measured["native"]==document["native"],plan["name"]+"의 가동 단면 확인 실패")
        results=measured["movements"]
    need(set(results)==set(document["movements"]) and
         all(v["frames"]==len(document["movements"][k]["frames"]) for k,v in results.items()),
         "전체 재생 프레임과 단면 측정 수가 다릅니다.")
    return escape(json.dumps(compact(read(path,"joints.json"),results),ensure_ascii=False,
                              separators=(",",":"),allow_nan=False),quote=True)


def portrait_sheet(page,asset):
    """서명을 검사한 현행 구도만 4열 비교에 맞게 축소한다. 별도 이미지 묶음은 만들지 않는다."""
    import base64
    import io
    from PIL import Image
    from .face_section import ANGLES,POSES
    block=page.partition("<!--oblique-head-->")[2].partition("<!--/oblique-head-->")[0]
    marker="const data="
    need(block.count(marker)==1,"촬영 구도 대장이 없거나 중복입니다.")
    packet,_=json.JSONDecoder().raw_decode(block.partition(marker)[2])
    last=packet["models"][-1]
    need(last["asset"]==asset and packet["angles"]==list(ANGLES),"현행 단면표의 인물 또는 각도가 다릅니다.")
    series={}
    for role in POSES:
        values=[]
        for i,angle in enumerate(ANGLES):
            need(last["poses"][role][i]["angle"]==angle,"얼굴 촬영의 각도 순서가 다릅니다.")
            raw=base64.b64decode(last["pictures"]["face_"+role+"_"+str(i)],validate=True)
            with Image.open(io.BytesIO(raw)) as im:
                need(im.format=="WEBP" and im.width==im.height and 265<=im.width<=2048,
                     "얼굴 촬영의 형식 또는 크기가 다릅니다.")
                p=im.convert("RGBA").resize((308,308),Image.Resampling.LANCZOS)
                dest=Image.new("RGB",p.size,"#1a2530")
                dest.paste(p,mask=p.getchannel("A"))
                out=io.BytesIO()
                dest.save(out,format="WEBP",method=4,quality=89)
                values.append(base64.b64encode(out.getvalue()).decode("ascii"))
        series[role]=values
    return dict(angles=ANGLES,series=series)


def card(folder, i, *, bands=False, portraits=None):
    key=folder.name
    local=ROOT/"projects"/key
    pointer=read(local,"current.json")
    delivery=safe(local,pointer["job"])
    summary=read(delivery,"source/optics.json")
    title=escape(summary["title"])
    main,separator,edition=title.partition(" · ")
    heading=main+(f'<span class="edition">{edition}</span>' if separator else "")
    plan=read(delivery,"plan.json")
    review=folder/"Preview/Review"
    table=read(review,"report/motion.json")
    need(table["conform"] and set(table["movements"])>=set(LENGTHS),key+"의 동작 목록이 다릅니다.")
    need(table["asset"]==sha(folder/(key+".glb")) and table["native"]==sha(folder/(key+".blend")),
         key+"의 검사 기록과 인계본이 다릅니다.")
    for p in ("Start.html","Preview/preview.png","Preview/Gaze.html","Preview/Review/Start.html",
              "Preview/Review/Showroom.html","Preview/comparison.html"):
        safe(folder,p,file=True)
    link='../../../models/'+quote(key)
    before=(f'<a href="{link}/Preview/Review/Portrait.html">눈매 전후</a>'
            if (review/"Portrait.html").is_file() else "")
    for filename,expected in pointer["preview"].items():
        if filename.startswith("Review/") and not filename.endswith("/"):
            path=safe(folder,"Preview/"+filename,file=True)
            need(sha(path)==expected,"검토 화면이나 대조 그림이 변경되었습니다. "+key+"/"+filename)
    token=pointer["preview"]["Review/Showroom.html"][:12]
    room=link+"/Preview/Review/Showroom.html?v="+token
    movie=""
    if (review/"report/film.json").is_file():
        clip=read(review,"report/film.json")
        need(clip["asset"]==table["asset"] and sha(safe(review,"Motion.mp4",file=True))==clip["video"],
             "동작 영상과 인계본이 다릅니다.")
        from .film import check_sequence
        need(clip["fps"]==24,"동작 영상 재생 속도 확인")
        check_sequence(clip["chapters"],clip["count"])
        chapters=escape(json.dumps(clip["chapters"],ensure_ascii=False,separators=(",",":")),quote=True)
        movie=f'<a class="movie" data-chapters="{chapters}" href="{link}/Preview/Review/Motion.mp4">▶　{clip["count"]/24:g}초 영상</a>'
    if table.get("face_sections"):
        section=table["face_sections"]
        need(section["asset"]==table["asset"],"다른 교환본의 하관 단면입니다.")
        caption="하관 전후" if section.get("before")else "볼·턱 사선"
        before+=f'<a href="{link}/Preview/Review/Start.html#cheek">{caption}</a>'
        if section.get("fine",{}).get("count")==361:
            before+=f'<a href="{room}#face/39/neutral/worn">얼굴 정밀 회전</a>'
    if table.get("greeting_eyes"):
        info=table["greeting_eyes"]
        need(info["asset"]==table["asset"],"다른 교환본의 인사 표정 기록입니다.")
        eyes=info["eyes"]
        frames=[i+1 for i,(l,r) in enumerate(zip(eyes["L"]["samples"],eyes["R"]["samples"],strict=True))
                if max(l["blink"],r["blink"])<=.1]
        need(frames,"인사에서 양쪽 눈을 뜬 시점을 확인하세요.")
        at=min(frames,key=lambda i:abs(i-.62*info["frames"]))
        before+=f'<a href="{room}#{quote(info["clip"],safe="")}/{at}/0/worn/portrait">인사 눈 확대</a>'
    if portraits is not None:
        file=safe(review,"Start.html",file=True)
        need("Review/Start.html" in pointer["preview"],"검토판이 현행 대장에 없습니다.")
        portraits.append(portrait_sheet(file.read_text("utf8"),table["asset"]))
    trace=keyframes(table)
    for picture,count in table["turns"].items():
        safe(review,"images/"+picture+".webp",file=True)
        need(count==sum(item["sheet"]==picture for seq in trace.values() for item in seq)*8
             if picture!="focus" else count==12,"미리 보기 촬영 수가 다릅니다.")
    need(({item["sheet"]for seq in trace.values()for item in seq}|{"focus"})==set(table["turns"]),
         "전신 대조표 누락")
    source=escape(json.dumps(trace,ensure_ascii=False,separators=(",",":")),quote=True)
    bend=(f'<a href="{link}/Preview/Review/images/joints.webp">관절 전후</a>'
          if (review/"images/joints.webp").is_file()and table.get("hinges",{}).get("after")==table["asset"]else "")
    if "fold_comparison" in table:
        safe(review,"images/folds.webp",file=True)
        need(table["fold_comparison"]["asset"]==table["asset"],"다른 모델의 무릎 단면입니다.")
        bend+=f'<a href="{link}/Preview/Review/images/folds.webp">무릎 뒤 단면</a>'
    measurements=panel_data(delivery,plan,table,bands)
    return f"""<article data-bands="{measurements}" data-poses="{source}" data-model="{link}" data-room="{room}" data-name="{title}">
      <a class="poster launch" href="{room}#Walk" aria-label="{title} 동작 열기">
        <img class="neutral" src="{link}/Preview/preview.png" alt="{title} 전신">
        <span class="capture" hidden><img alt="{title} 동작"></span>
        <span class="number">{i:02}</span><span class="frame" hidden></span>
      </a>
      <div class="meta"><h2><a href="{link}/Start.html" aria-label="{title}">{heading}</a></h2>
      <small>{escape(plan["name"].replace("_"," "))}</small></div>
      <div class="buttons">
        <a class="primary launch" href="{room}#Walk"><b>걷기</b><span>↗</span></a>
        {movie}
        <a href="{link}/Preview/Gaze.html">시선과 표정</a>
        <a href="{link}/Preview/Review/Start.html">검토 기록</a>
        <a href="{link}/Preview/Review/images/focus.webp">눈과 손 확대</a>
        {bend}
        {before}
        <a href="{link}/Preview/comparison.html">원화 비교</a>
        <a href="{link}/Start.html">모델 파일</a>
      </div>
    </article>"""


def studies(target,pages):
    """현행 모델의 관찰 기록에 연결된 전후 대조 자료만 불러온다."""
    path=safe(target,"Studies.json")
    if not path.is_file():
        return []
    bundle=read(target,path.name)
    need(isinstance(bundle,dict) and bundle.get("version")==1 and isinstance(bundle.get("items"),list),
         "수선 사례 대장 형식을 확인하세요.")
    current={p.name:read(ROOT/"projects"/p.name,"current.json")["files"][p.name+".glb"]for p in pages}
    rows=[]
    for item in bundle["items"]:
        need(isinstance(item,dict) and set(item)=={"when","label","file","sha256"}
             and isinstance(item["label"],str) and item["label"].strip() and isinstance(item["when"],dict)
             and item["when"],"수선 사례는 비교 구도, 파일, 지문과 적용 모델을 함께 지정하세요.")
        if any(not isinstance(digest,str) or current.get(name)!=digest for name,digest in item["when"].items()):
            continue
        filename=item["file"]
        need(isinstance(filename,str) and "/" not in filename and "\\" not in filename and
             not filename.startswith(".") and Path(filename).suffix.lower() in (".webp",".png",".mp4"),
             "같은 검토 폴더의 사진 또는 영상만 사용할 수 있습니다.")
        source=safe(target,filename,file=True)
        need(sha(source)==item["sha256"],"수선 사례의 파일이 변경되었습니다. "+filename)
        rows.append(dict(label=item["label"],url=quote(filename)+"?v="+item["sha256"][:12],
                         movie=source.suffix.lower()==".mp4"))
    return rows


def choose(pages,models):
    """이미 확인한 모델 폴더에서만 고른다. 과거 인계나 다른 물체를 다시 재생하지 않는다."""
    if models is None:return pages,"Motion.html"
    names={p.name:p for p in pages}
    need(isinstance(models,(list,tuple)) and models and all(isinstance(n,str) and n in names for n in models),
         "동작 검사를 마친 모델의 실제 폴더 이름을 지정하세요.")
    need(len(models)==len(set(models)),"중복 모델 이름")
    return [names[n]for n in models],"Selected.html"


def create(*, bands=False, faces=False,models=None):
    root=ROOT/"models"
    pages=sorted((p for p in root.iterdir() if p.is_dir() and not p.is_symlink()
                  and not getattr(p,"is_junction",lambda:False)() and (p/"Preview/Review/report/motion.json").is_file()),
                 key=lambda p:p.name.casefold())
    need(pages,"전신 동작 측정표가 있는 인계본이 없습니다.")
    pages,filename=choose(pages,models)
    target=safe(ROOT,"projects/_checks/comparisons")
    target.mkdir(parents=True,exist_ok=True)
    page=safe(target,filename)
    if page.exists():
        need(page.read_text("utf8").startswith(STAMP),"기존 시작 파일을 보존하세요.")
    text=(Path(__file__).parent/"lineup.html").read_text("utf8")
    markers="<span> · </span>".join([str(len(pages))+"개 모델","24 FPS"])
    if models and (target/"FullBody.html").is_file():
        markers='<a class="homeLink" href="FullBody.html">← 전신 모델 검토실</a>'
    portraits=[] if faces else None
    cards="\n".join(card(p,i+1,bands=bands,portraits=portraits)for i,p in enumerate(pages))
    records=json.dumps(studies(target,pages),ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    text=text.replace("%%STUDIES%%",records)
    text=text.replace("%%PORTRAITS%%",json.dumps(portraits or [],allow_nan=False,separators=(",",":")))
    text=text.replace("%%CARDS%%",cards).replace("%%COUNT%%",markers)
    page.write_text(STAMP+"\n"+text,encoding="utf8",newline="\n")
    return {"entry":page.relative_to(ROOT).as_posix(),"names":[p.name for p in pages]}
