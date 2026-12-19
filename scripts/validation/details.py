"""잠긴 원본 크롭에서만 국소 길이를 읽는다. 전체 IoU로 실패를 상쇄하지 않는다."""
from math import dist
import numpy as np
from PIL import Image
from ..base import need, safe
from ..plan import rect
from ..quality import details_at


def samples(image,line):
    pixels=np.asarray(image.convert("RGBA"))
    mask=pixels[:,:,3]>127
    if "rgb" in line:
        lo,hi=line["rgb"]
        color=pixels[:,:,:3]
        mask&=np.all((color>=lo)&(color<=hi),axis=2)
    if line["axis"]=="y":
        mask=mask.T
    for pos in line["offsets"]:
        selected=np.flatnonzero(mask[pos])
        yield None if not selected.size else [int(selected[0]),int(selected[-1])]


def check_reference(plan,prep):
    """원본에서 빈 줄을 발견하면 조형 전에 좌표와 선택 조건을 고칠 수 있게 한다."""
    for item in plan["quality"]["details"]:
        with Image.open(safe(prep,item["view"]+"_subject.png",file=True)) as im:
            part=im.crop(rect(item["box"],im.size,item["id"]))
        for line in item.get("spans",[]):
            size=part.width if line["axis"]=="x" else part.height
            for span in samples(part,line):
                key=item["id"]+"/"+line["id"]
                need(span is not None,key+" 원본 측정선에 대상이 없습니다.")
                need(0<span[0] and span[1]<size-1,key+" 측정선 끝이 잘립니다. 여백을 두고 영역을 정하세요.")


def measure(item,a,b,marks,projected):
    data={}
    for line in item.get("spans",[]):
        limit=line["max_error_px"]
        size=b.width if line["axis"]=="x" else b.height
        for pos,p,q in zip(line["offsets"],samples(a,line),samples(b,line)):
            need(p is not None,item["id"]+" 원본 측정선 누락")
            # 양 끝의 평행 이동과 폭 변화를 따로 검사해 한쪽의 오차가 가려지지 않게 한다.
            length=p[1]-p[0]+1
            width=q[1]-q[0]+1 if q else None
            error=max(abs(length-width),abs(p[0]-q[0]),abs(p[1]-q[1])) if q else None
            data[line["id"]+"/"+str(pos)]=dict(target=p,observed=q,target_px=length,observed_px=width,
                error_px=error,limit_px=limit,passed=error is not None and error<=limit and 0<q[0] and q[1]<size-1)
    for gap in item.get("distances",[]):
        p,q=gap["points"]
        length=dist(marks[p],marks[q])
        actual=dist(projected[p],projected[q])
        error=abs(actual-length)
        data[gap["id"]]=dict(target_px=length,observed_px=actual,error_px=error,
                             limit_px=gap["max_error_px"],passed=error<=gap["max_error_px"])
    return {"samples":data,"visual_only":not data,"passed":all(s["passed"] for s in data.values())}


def assess(plan,stage,folder,art,shots,make):
    views={v["id"]:v for v in plan["views"]}
    result={}
    for item in details_at(plan,stage["id"]):
        name=item["id"]
        key=item["view"]
        view=views[key]
        box=rect(item["box"],view["crop"][2:],name)
        with Image.open(safe(art,key+"_subject.png",file=True)) as source, \
             Image.open(safe(folder,key+".png",file=True)) as actual:
            a,b=source.crop(box),actual.crop(box)
        target={m["id"]:m["xy"] for m in view["landmarks"]}
        result[name]=measure(item,a,b,target,shots[key]["landmarks"])
        if make:
            dest=safe(folder,"details/"+name+".png")
            dest.parent.mkdir(exist_ok=True)
            pair=Image.new("RGBA",(2*a.width,a.height),(247,245,241,255))
            pair.alpha_composite(a)
            pair.alpha_composite(b,(a.width,0))
            pair.convert("RGB").save(dest)
    return result
