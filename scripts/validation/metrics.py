"""촬영본이 잠긴 기준과 같은지 먼저 확인하고 원본 화소에서 계측한다."""
import math
import numpy as np
from PIL import Image, ImageFilter
from ..base import need, read, sha, safe, vector
from ..plan import parts, shown, by_id, ordered, rect
from ..model_pipeline.check_dual import silhouette

BG = (246,245,242)
COMMON = (55,65,78)
ONLY_ART = (203,55,45)
ONLY_MODEL = (0,110,176)
FILES = ("actual","overlay","delta","inner")


def rgb(image):
    image=image.convert("RGBA")
    background=Image.new("RGBA",image.size,BG+(255,))
    background.alpha_composite(image)
    return background.convert("RGB")


def alpha(path):
    with Image.open(path) as im:
        need(im.mode=="RGBA",path.name+"에 투명 채널이 없습니다.")
        return np.asarray(im.getchannel("A"))>127


def box_mask(a,b,view,plan):
    t=plan["limits"]
    k="look_front" if view["id"]==plan["primary"] and view["direction"]=="front" else ("detail_front" if view["direction"]=="front" else "side")
    settings={"bbox_size_front_max":t["front_size"], "bbox_size_other_max":t["size"],
              "front_mask_iou_min":t["iou"],"each_view_dice_min":t["dice"],
              "bbox_center_max_fraction":t["center"]}
    out=silhouette(a,b,k,settings)
    if view["id"]==plan["primary"]:
        out["passed"] = out["passed"] and out["iou"]>=t["iou"]
    return out


def proofs(a,b,r,m,d,key):
    warm,cool=(r&~m),(m&~r)
    delta=np.full((*m.shape,3),BG,np.uint8)
    delta[r&m]=COMMON
    delta[warm]=ONLY_ART
    delta[cool]=ONLY_MODEL
    x=rgb(a);y=rgb(b)
    matched=np.asarray(Image.fromarray((r&m).astype("uint8")*255).filter(ImageFilter.MinFilter(7)))>0
    def contrast(im):
        q=im.convert("L").filter(ImageFilter.GaussianBlur(.84))
        lo=np.asarray(q.filter(ImageFilter.MinFilter(3)),dtype=np.int16)
        hi=np.asarray(q.filter(ImageFilter.MaxFilter(3)),dtype=np.int16)
        return (hi-lo>31)&matched
    c=contrast(x);e=contrast(y)
    lines=np.full_like(delta,BG)
    lines[c|e]=COMMON
    def vicinity(mask):
        return np.asarray(Image.fromarray(mask.astype(np.uint8)).filter(ImageFilter.MaxFilter(7)))>0
    lines[c&~vicinity(e)]=ONLY_ART
    lines[e&~vicinity(c)]=ONLY_MODEL
    pair=Image.new("RGB",(x.width*2,x.height),BG)
    pair.paste(x);pair.paste(y,(x.width,0))
    for ident,im in zip(FILES,(pair,Image.blend(x,y,.5),Image.fromarray(delta),Image.fromarray(lines))):
        im.save(d/(key+"_"+ident+".png"))


def geometry_ok(metadata,plan,stage):
    listing=metadata["inventory"]["parts"]
    planned=parts(plan,stage["id"])
    need(set(listing)==set(planned),"조립 수량 불일치")
    for name,q in listing.items():
        need(q["group"]==planned[name]["group"] and q["vertices"]>=3 and q["triangles"]>0,
             name+" 빈 부품 또는 그룹 오류")
        if stage["id"]=="assembly" and plan["rig"]:
            need(q["skin"] and 1<=q["influences"]<=4 and q["max_error"]<1.e-5,name+" 가중치 오류")
    final=stage["id"]=="assembly"
    probes=metadata["poses"]
    expect=set(plan["probes"]) if final else set()
    need(set(probes)==expect,"요구한 동작 검사가 없습니다.")
    poses=all(q["returns"] and q["change_m"]>1.e-7 for q in probes.values())
    if final:
        need(set(metadata["intersections"])==expect|{"rest"},"교차 검사 범위 오류")
        for table in metadata["intersections"].values():
            need(set(table)=={a+"/"+b for a,b in plan.get("clearance",[])},"교차 검사 부품 누락")
    contacts=all(n==0 for t in metadata["intersections"].values() for n in t.values())
    return poses,contacts


def evidence(folder,stage,plan=None):
    meta=read(folder,"measurements.json")
    shots=read(folder,"shots.json")
    files=[folder/"candidate.blend",folder/"shots.json",folder/"measurements.json",folder/"measured.json"]
    if plan and "form" in plan:
        from ..form import finish
        files.extend(finish.files(folder, meta))
    for key,shot in shots.items():
        files.append(folder/(key+".png"))
        files.extend(folder/(key+"_"+suffix+".png") for suffix in FILES)
        if "restored" in shot:
            files.append(folder/(key+"_restored.png"))
    for label in meta["inspection"]:
        files.append(folder/(label+".png"))
    if stage["id"]=="assembly":
        for extra in ("exchange","checks"):
            base=safe(folder,extra)
            if base.is_dir():
                files.extend(p for p in base.rglob("*") if p.is_file() and p.suffix in (".json",".png",".glb"))
    if plan and plan["version"]>=3:
        from ..quality import details_at
        files.extend(safe(folder,"details/"+q["id"]+".png",file=True) for q in details_at(plan,stage["id"]))
        if stage["id"]=="assembly":
            files.append(safe(folder,"inspection.html",file=True))
    return files


def assess(job,plan,lock,stage,d,make=False):
    """검토 시에도 저장된 점수를 신뢰하지 않고 실제 마스크와 기준점을 다시 읽는다."""
    shots=read(d,"shots.json")
    metadata=read(d,"measurements.json")
    need(set(shots)==set(stage["views"]),"필수 촬영 누락")
    vmap=by_id(plan["views"],"시점")
    views={};marks={}
    active=parts(plan,stage["id"])
    for key,shot in shots.items():
        view=vmap[key]
        camera=lock["cameras"]["views"][key]
        a_image=safe(job,lock["reference"]+"/"+key+"_subject.png",file=True)
        actual=safe(d,key+".png",file=True)
        need(shot["camera"]==camera and camera["locked"],key+" 카메라 불일치")
        need(shot["sha256"]==sha(actual),key+" 촬영 파일 변경")
        selected=shown(active,view)
        full=shown(active,view,restored=True)
        need(shot["visible"]==selected,key+" 촬영한 부품 불일치")
        need(("restored" in shot)==(full!=selected),key+" 복원 상태 누락")
        if full!=selected:
            restored=shot["restored"]
            im=safe(d,key+"_restored.png",file=True)
            need(restored["visible"]==full and restored["camera"]==camera and restored["pose"]==shot["pose"],
                 key+" 복원 상태의 부품·포즈·카메라 불일치")
            need(sha(im)==restored["sha256"],key+" 복원 파일 변경")
            with Image.open(im) as tmp:
                need(list(tmp.size)==camera["resolution"] and tmp.mode=="RGBA",key+" 복원 해상도 오류")
        w,h=view["crop"][2:]
        area=stage["regions"].get(key,[0,0,w,h])
        box=rect(area,(w,h),key)
        with Image.open(a_image) as a, Image.open(actual) as b:
            need(a.size==b.size==(w,h) and a.mode==b.mode=="RGBA",key+" 크기 또는 형식 불일치")
            ref=a.crop(box)
            render=b.crop(box)
        r=np.asarray(ref.getchannel("A"))>127
        m=np.asarray(render.getchannel("A"))>127
        result=box_mask(r,m,view,plan)
        if make:
            proofs(ref,render,r,m,d,key)
        views[key]=result
        for point in view["landmarks"]:
            ids=ordered(plan)
            if ids.index(point.get("stage","assembly"))>ids.index(stage["id"]):
                continue
            ident=point["id"]
            found=vector(shot["landmarks"][ident],2,key+" "+ident)
            error=math.dist(point["xy"],found)
            limit=point["basis_px"]*plan["limits"]["point"]
            marks[key+"/"+ident]={"target":point["xy"],"observed":found,"error_px":error,
                                 "tolerance_px":limit,"passed":error<=limit}
    pose_ok,fit_ok=geometry_ok(metadata,plan,stage)
    checks={}
    if stage["id"]=="assembly":
        from .functional import results
        need(read(d,"exchange/exchange.json")["glb"],"재개방 결과 누락")
        checks=results(job,plan,d)
        if plan["version"]>=3 and plan["quality"]["fits"]:
            from .fit import results as fit_results
            checks.update(fit_results(job,plan,d))
    silhouette_ok=all(v["passed"] for v in views.values())
    point_ok=all(v["passed"] for v in marks.values())
    expect={"clay_high","clay_low"}
    if stage["id"]=="assembly":
        expect.update("angle_%03d"%i for i in range(0,360,15))
        expect.update("motion_"+p for p in plan["probes"])
    else:
        expect.update(("left_oblique","right_oblique"))
    need(set(metadata["inspection"])==expect,"사선 또는 자세 증빙 누락")
    for k,v in metadata["inspection"].items():
        need(sha(safe(d,k+".png",file=True))==v,"추가 렌더 변경 "+k)
    report={"views":views,"landmarks":marks,"silhouette":silhouette_ok,"locations":point_ok,
            "functional":checks,"motion":pose_ok,"clearance":fit_ok,"point_count":len(marks),
            "passed":silhouette_ok and point_ok and pose_ok and fit_ok and all(checks.values())}
    if plan["version"]>=3:
        from . import details
        report["details"]=details.assess(plan,stage,d,safe(job,lock["reference"]),shots,make)
        report["passed"] &= all(q["passed"] for q in report["details"].values())
    if "form" in plan:
        from ..form.intake import adjudicate
        adjudicate(plan, stage, report)
    return report
