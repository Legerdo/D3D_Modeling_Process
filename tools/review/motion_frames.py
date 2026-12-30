"""원화·등록·승인 사진은 보존하고 잘린 동작 사진의 배율만 보완한다."""
import base64
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from scripts.appearance import motion, runtime, views
from scripts.base import ROOT, need, next_folder, projects, read, safe, sha, write
from . import assets
from .pose_batch import ReviewAsset


def targets(view, samples):
    shots=[s for s in view["shots"] if s["category"]=="motion"]
    need(len({s["id"] for s in shots})==len(shots), "동작 구도가 중복됐습니다.")
    selected=[]
    for item in shots:
        m=samples.get(item["id"])
        need(m and m.get("matched") and "crop" in m and "bounds_m" in m and not item.get("empty"),
             "동작 사진의 재생과 경계 표본을 먼저 확인하세요.")
        if m["crop"] or item["edge"]:
            selected.append(item["id"])
    return selected


def _inputs(folder, capture):
    out=capture/"appearance"
    frozen=read(folder,"delivery.json")["files"]
    for name in ("asset.json","views.json","motion.json"):
        p=safe(out,name,file=True)
        need(sha(p)==frozen.get(p.relative_to(folder).as_posix()),"기존 외관 기록이 달라졌습니다.")
    return read(out,"asset.json"),read(out,"views.json"),read(out,"motion.json")


def pending(folder, capture):
    _,view,samples=_inputs(folder,capture)
    return targets(view,samples)


def _page(frames, sha256):
    tiles=[]
    for name, before, after in frames:
        def card(file,label):
            raw=base64.b64encode(file.read_bytes()).decode("ascii")
            return f'<figure><figcaption>{label}</figcaption><img src="data:image/png;base64,{raw}" alt="{label}"></figure>'
        tiles.append('<h2>'+escape(name)+'</h2><section>'+card(before,"등록한 고정 구도")+card(after,"전신 범위 보완")+'</section>')
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>도약 장면의 전신 범위</title><style>body{{background:#edf2f2;color:#142e3e;max-width:1130px;margin:auto;padding:3%;font:16px/1.65 'Malgun Gothic',sans-serif}}section{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}figure{{background:white;border-radius:12px;margin:0;overflow:hidden}}figcaption{{padding:8px 16px;font-weight:bold;color:#006f62}}img{{width:100%;display:block}}h2{{font-size:19px}}code{{word-break:break-all}}</style>
<h1>도약 장면의 전신 범위</h1><p>같은 GLB의 같은 프레임과 각도입니다. 동작 전체의 표본을 기준으로 중심과 배율을 조정했습니다. 원래 사진과 원화 대조 카메라는 보존했습니다.</p>{''.join(tiles)}<p><code>GLB　{sha256}</code></p></html>"""


def capture_missing(folder, capture, g, dest):
    meta,view,samples=_inputs(folder,capture)
    need(g.sha==view["asset"]==meta["sha256"],"동작의 교환 파일이 다릅니다.")
    wanted=targets(view,samples)
    if not wanted:
        return dict(asset=g.sha,shots=[],count=0)
    p=read(folder,"plan.json")
    cfg=read(folder,"appearance.json")
    basis,_=views.camera(p,cfg,meta)
    lower,upper=np.array(meta["bounds_m"],dtype=float)
    for s in view["shots"]:
        if s["category"]=="motion":
            lo,hi=samples[s["id"]]["bounds_m"]
            lower=np.minimum(lower,lo)
            upper=np.maximum(upper,hi)
    center,span=motion.common_frame(basis,lower,upper)
    _,requested=views.shots(p,cfg,meta,g,dict(orbit=[center,span]))
    shots=[s for s in requested if s["id"]in wanted]
    old={s["id"]:s for s in view["shots"]}
    need([x["id"]for x in shots]==wanted,"촬영 구도 또는 장면 순서 불일치")
    for s in shots:
        first=old[s["id"]]
        need(all(s[k]==first[k]for k in s if k not in ("span_m","center")) and
             s["distance_m"] is None and s["span_m"]>=first["span_m"],"구도 외의 동작·재질·광원 변경")
    rows=[]
    with TemporaryDirectory(dir=ROOT/"runtime/transient",prefix="motion-bounds-")as work:
        info=runtime.invoke(dict(action="capture",verify_accessors=[],asset=str(g.path.resolve()),hash=g.sha,
                                 dest=work,size=cfg["size"],shots=shots),timeout=480)
        need(not info.get("errors") and not info["validation"]["issues"]["numErrors"] and
             info["environment_id"]==view["environment"] and sha(g.path)==g.sha,"재촬영 환경 또는 입력 변경")
        frames=[]
        for item,render in zip(shots,info["frames"],strict=True):
            label=item["id"]
            before=safe(capture,"appearance/images/"+label+".png",file=True)
            after=safe(Path(work),label+".png",file=True)
            need(render["id"]==label and render["visible"]==item["nodes"] and
                 item["ibl_rotation"]==render["ibl_rotation"] and
                 sha(before)==old[label]["sha256"] and sha(after)==render["sha256"],"촬영 지문·재생 상태 불일치")
            check=motion.sample(g,{**item,**render},meta["bounds_by_part"])
            pixels=views.check_pixels(after,cfg["size"])
            need(check["matched"] and not check["crop"] and not pixels["empty"] and not pixels["edge"],
                 "보충 구도에서도 동작이 잘리거나 재생이 다릅니다. "+label)
            clip=g.doc["animations"][item["animation"]]
            low=min(float(g.array(x["input"]).min()) for x in clip["samplers"])
            number=round((item["seconds"]-low)*24)+1
            frames.append((f'{clip["name"]}　·　{number}프레임　·　{item["yaw"]}°',before,after))
            rows.append(dict(id=label,clip=clip["name"],frame=number,previous=old[label]["sha256"],
                             after=render["sha256"],original_crop=samples[label]["crop"],crop=check["crop"],
                             matched=check["matched"],edge=pixels["edge"],seconds=item["seconds"]))
        write(dest,_page(frames,g.sha))
    return dict(asset=g.sha,shots=rows,count=len(rows),center=center,span_m=span,proof=sha(dest))


def run(arg):
    folder,_,capture,asset=assets.delivery(arg)
    if not pending(folder,capture):
        return dict(job=folder.name,count=0,asset=sha(asset))
    root=next_folder(safe(projects(),"_checks/motion_frames/"+folder.name),"r")
    out=root/"Start.html"
    result=capture_missing(folder,capture,ReviewAsset(asset),out)
    result.update(job=folder.name,entry=out.relative_to(ROOT).as_posix())
    write(root/"result.json",result)
    return result
