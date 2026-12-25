"""원화와 실제 Blender 촬영을 한 창에서 비교하는 상대 경로 HTML과 정적 인계표."""
import json
import html
import os
from urllib.parse import quote
from PIL import Image,ImageDraw,ImageOps
from ..base import ROOT,read,write,safe
from .metrics import FILES
from ..quality import details_at

def gallery(job,d,stage,plan,lock,metrics,*,approved,home=None):
    home=home or d
    art=safe(job,lock["reference"])
    def url(p):
        return quote(os.path.relpath(p,home).replace("\\","/"))
    def image(p):
        return url(safe(p.parent,p.name,file=True))
    def photo(k):
        return image(d/(k+".png"))
    catalog={v["id"]:v for v in plan["views"]}
    shots=read(d,"shots.json")
    entries={}
    for k,v in metrics["views"].items():
        cfg=catalog[k]
        fields={field:photo(k+"_"+field) for field in FILES}
        pt=[r for name,r in metrics["landmarks"].items() if name.startswith(k+"/")]
        point=(f'기준점 {len(pt)}개 · 최대 거리 {max(q["error_px"] for q in pt):.2f} px' if pt else '이 구도는 기준점 미지정')
        cam=cfg["camera"]
        label="정투영" if cam["distance_m"] is None else "원근"
        extra = []
        if "form" in plan:
            extra = [row["note"] for row in plan["form"]["observations"] if row["view"] == k]
        entries[k]=dict(label=cfg.get("label") or k,metrics=v,model=photo(k),art=image(art/(k+"_subject.png")),
            **fields,restore=photo(k+"_restored") if "restored" in shots[k] else "",
            note=" · ".join([cfg["note"], *extra]),points=point,crop=k in stage["regions"],
            camera=f'{label} · 수평 {cam["yaw"]}° · 고도 {cam["elevation"]}°')
    primary=plan["primary"] if plan["primary"] in entries else next(iter(entries))
    orbit=[];thumbs=[]
    for name in read(d,"measurements.json")["inspection"]:
        if name.startswith("angle_"):
            orbit.append(photo(name))
        else:
            thumbs.append((name,photo(name)))
    for area in ("checks","exchange"):
        base=safe(d,area)
        if base.is_dir():
            for pic in sorted(base.rglob("*.png")):
                thumbs.append((pic.relative_to(d).with_suffix("").as_posix(),image(pic)))
    details=[]
    for item in details_at(plan,stage["id"]):
        key=item["id"]
        result=metrics["details"][key]
        details.append(dict(id=key,view=item["view"],focus=item["focus"],
                            image=image(d/"details"/(key+".png")),result=result))
    status="승인" if approved else ("보류" if (d/"review.json").is_file() else "외관 검토 전")
    if not metrics["passed"]:
        status="수치 또는 기능 보류"
    missing=lock["coverage"]["missing"]
    scope="부분 검증" if missing else "계획 구도 전체"
    notes=[]
    for k, row in metrics.get("finish", {}).items():
        before, after = row["original_to_choice"], row["choice_to_finish"]
        notes.append((k+" · 마감 추적", f'{row["choice"]} · {row["count"]}점 · 원형→선발 최대 {before["peak_mm"]:.3f} mm, '
                      f'선발→마감 최대 {after["peak_mm"]:.3f} mm'))
        if row.get("exported"):
            notes.append((k+" · GLB", f'마감과 위치 차이 최대 {row["exported"]["peak_mm"]:.5f} mm'))
        if "along" in row.get("direction", {}):
            v = row["direction"]
            notes.append((k+" · 선택 방향", f'초안 대비 선발 방향 성분 {v["along"]:.3f}배 · '
                          f'그 밖의 변화 RMS {v["other_rms_mm"]:.3f} mm. 형태 보존은 사진으로 판단합니다.'))
        if "contours" in row:
            from ..form.contours import cells
            for name, v in zip(("초안", "선발", "마감"), ("original", "selected", "finished"), strict=True):
                roll, depth = cells(row["contours"][v])[:2]
                notes.append((k+" · "+name, f"입 옆 기울기 {roll}, 입–턱 깊이차(mm) {depth}"))
        if home == d and safe(d, "finish/"+k).is_dir():
            for camera in ("clay_60", "flat_45", "flat_-45", "clay_-60"):
                origin=safe(job, "candidates/"+k+"/"+row["round"]+"/"+row["slot"]+"/"+camera+".png",file=True)
                thumbs.append((k+" · 선발 "+camera, image(origin)))
                thumbs.append((k+" · 마감 "+camera, image(safe(d, "finish/"+k+"/"+camera+".png",file=True))))
    if (d/"review.json").is_file():
        report=read(d,"review.json")
        notes+=list(report["checks"].items())+[("남은 차이",v) for v in report.get("differences",[])]+[("결함",v) for v in report["defects"]]
    if plan["version"]>=3 and stage["id"]=="assembly" and (d/"audit.json").is_file():
        audit=read(d,"audit.json")
        kind="독립 감사" if audit["mode"]=="independent" else "제작자 재검토"
        notes.extend([(kind+" · "+k,v) for k,v in audit["observations"].items()])
        notes.extend([("감사 결함",v) for v in audit["defects"]])
    record=dict(details=details,views=entries,primary=primary,orbit=orbit,thumbs=thumbs,status=stage["title"]+" · "+scope+" · "+status,
                coverage="미확인 · "+", ".join(missing) if missing else "등록된 관찰 범위를 기준으로 합니다.",
                notes=notes,when=read(d,"capture.json")["created"])
    template=(ROOT/"templates/comparison.html").read_text("utf8")
    js=json.dumps(record,ensure_ascii=True,separators=(",",":")).replace("<",r"\u003c")
    rendered=template.replace("__DATA__",js).replace("__NAME__",html.escape(plan["name"]))
    write(home/"comparison.html",rendered,replace=home==d and (home/"comparison.html").exists())


def poster(folder,d,plan,metrics,path):
    """긴 그림을 제각각 확대하지 않고 같은 크기의 원화와 모델 두 장을 함께 배치한다."""
    keys=list(metrics["views"])
    cols=2 if len(keys)>1 else 1
    cw,ch=960,660
    page=Image.new("RGB",(cw*cols,88+ch*((len(keys)+cols-1)//cols)),"#faf9f3")
    text=ImageDraw.Draw(page)
    text.rectangle((0,0,page.width,83),fill="#183742")
    text.text((22,25),"D3D    /    SOURCE   +   BLENDER",fill="#ffffff",font_size=31)
    text.text((page.width-170,30),f"{len(keys):02d}   VIEWS",fill="#9ae7cc",font_size=23)
    for i,k in enumerate(keys):
        x,y=(i%cols)*cw,(i//cols)*ch+88
        v=metrics["views"][k]
        text.text((x+20,y+8),k,fill="#183742",font_size=19)
        text.text((x+cw-352,y+8),f"IoU {v['iou']*100:.2f}%    Dice {v['dice']*100:.2f}%",fill="#126653",font_size=22)
        with Image.open(d/(k+"_actual.png")) as im:
            fit=ImageOps.contain(im,(cw-32,ch-65),Image.Resampling.LANCZOS)
            page.paste(fit,(x+(cw-fit.width)//2,y+44+(ch-65-fit.height)//2))
    page.save(path)
