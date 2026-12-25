"""동일 시점의 동기화 대조. 첫 화면에는 번호·변형 방향·진단값을 싣지 않는다."""

from html import escape
from urllib.parse import quote
import os

import numpy as np
from PIL import Image

from ..base import need, read, safe, write
from .cli import CLAY, FLAT

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f6f5f0;color:#192d35;font:16px/1.58 system-ui,sans-serif}
main{max-width:1660px;padding:2rem clamp(1rem,3vw,3.6rem) 4rem;margin:auto}
h1,h2,p,figure{margin:0 0 .72rem}h1{font-size:clamp(1.65rem,3vw,2.3rem);line-height:1.25}
h2{margin-top:1.7rem;font-size:1.23rem}small{display:block;font-weight:700;letter-spacing:.09em;color:#12685b;margin-bottom:.6rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,275px),1fr));gap:12px}
.grid img,figure img{display:block;width:100%;aspect-ratio:1;object-fit:contain;background:#e6ebea}
figure{border:1px solid #d3dedb;border-radius:8px;overflow:hidden;background:white}
figcaption{padding:.58rem .85rem;font-weight:650;overflow-wrap:anywhere}a{color:#114f46}
nav{display:flex;gap:.35rem;flex-wrap:wrap;padding:.6rem 0;margin:.3rem 0}
button{padding:.48rem .74rem;line-height:1.3;font:inherit;border-radius:6px;border:1px solid #92aca6;background:white;color:#17483f;cursor:pointer}
button[aria-pressed=true]{background:#155e55;color:#fff;border-color:#155e55}
:focus-visible{outline:3px solid #df8820;outline-offset:2px}
details{border-block-start:1px solid #c8d5d1;padding:1rem 0}summary{cursor:pointer;font-weight:650;margin-bottom:.6rem}
table{border-collapse:collapse;width:100%;text-align:left;white-space:nowrap}th,td{padding:.6rem .86rem;border-bottom:1px solid #ccd7d4}
th{background:#23474b;color:white}.scroll{overflow:auto}li{padding:.35rem 0}.notice{background:#fff4d5;padding:1rem;border-left:4px solid #c58317}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,280px));gap:10px}header{border-top:5px solid #156755;padding-top:1rem}
#compare a{display:block;overflow:hidden;cursor:zoom-in}#compare img{transform:scale(var(--scale,1));transform-origin:var(--at,50% 50%)}
.viewbar{display:flex;align-items:center;gap:.8rem;flex-wrap:wrap;margin:.7rem 0}
.viewbar input{accent-color:#156755;width:min(14rem,50vw);vertical-align:middle}.viewbar output{min-width:3em}
.viewbar span{font-size:.91rem;color:#41595b}#compare figcaption{border-top:1px solid #d3dedb}
@media(min-width:720px) and (max-width:1200px){#compare{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:719px){
 main{padding:1rem}header p,.viewbar span{font-size:.89rem}h2{margin-top:.9rem}
 nav{flex-wrap:nowrap;overflow-x:auto;gap:.32rem;margin:0;scrollbar-width:thin}
 button{flex-shrink:0;font-size:.9rem;padding:.47rem .55rem}
 .viewbar{gap:.45rem}.viewbar input{width:31vw}.viewbar span{display:none}
 #compare{grid-template-columns:repeat(2,minmax(0,1fr));gap:.5rem}
 figcaption{padding:.3rem .6rem;font-size:.9rem}
}
"""

SCRIPT = """
const buttons=document.querySelectorAll('button[data-view]');
function choose(b){
 for(const x of buttons)x.setAttribute('aria-pressed',String(x===b));
 for(const im of document.querySelectorAll('#compare img')){
  const url=im.dataset.slot+'/'+b.dataset.view+'.png';
  im.src=url; im.closest('a').href=url; im.alt=im.dataset.slot+' · '+b.textContent;
 }
 document.querySelector('#current').textContent=b.textContent;
}
for(const b of buttons)b.onclick=()=>choose(b);
document.addEventListener('keydown',event=>{
 if(event.target.matches('input')||!['ArrowLeft','ArrowRight'].includes(event.key))return;
 const current=[...buttons].findIndex(b=>b.getAttribute('aria-pressed')==='true');
 const next=buttons[(current+(event.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length];
 choose(next);next.scrollIntoView({block:'nearest',inline:'nearest'});event.preventDefault();
});
const grid=document.querySelector('#compare'), zoom=document.querySelector('#zoom');
function magnify(){
 grid.style.setProperty('--scale',zoom.value);
 document.querySelector('output').textContent=Number(zoom.value).toFixed(1)+'×';
}
zoom.oninput=magnify;
document.querySelector('#reset').onclick=()=>{zoom.value=1;grid.style.removeProperty('--at');magnify()};
for(const pane of grid.querySelectorAll('a')){
 pane.addEventListener('pointermove',e=>{
  if(zoom.value=== '1'||e.pointerType!=='mouse')return;
  const r=pane.getBoundingClientRect();
  grid.style.setProperty('--at',100*(e.clientX-r.left)/r.width+'% '+100*(e.clientY-r.top)/r.height+'%');
 });
}
"""


def lower_cheek(a, b, view, box_top, guide):
    """같은 높이의 양 끝을 따로 읽는다. 픽셀 부호는 외곽 바깥 방향이 양수다."""
    camera = view["camera"]
    if not guide or camera["distance_m"] is not None or camera["elevation"] != 0 or view.get("level") != "head":
        return None
    w, h = view["crop"][2:]
    scale = max(w, h) / camera["span_m"]
    row = h / 2 + (camera["target_m"][2] - guide["mouth_z_m"]) * scale - box_top
    radius = (guide["eye_z_m"] - guide["mouth_z_m"]) * scale * 0.13
    rows = abs(np.arange(len(a)) + 0.5 - row) <= radius
    valid = rows & a.any(1) & b.any(1)
    valid &= ~(a[:, 0] | b[:, 0] | a[:, -1] | b[:, -1])
    if not valid.any():
        return None
    distances = [
        float(np.median(np.argmax(a[valid, ::s], axis=1) - np.argmax(b[valid, ::s], axis=1))) for s in (1, -1)
    ]
    return dict(rows=int(valid.sum()), left_px=distances[0], right_px=distances[1])


def compare_masks(folder, d, plan, req, samples):
    lock = read(folder, "review_lock.json")
    stages = {s["id"]: s for s in plan["stages"]}
    views = {v["id"]: v for v in plan["views"]}
    guide = read(folder, "appearance.json")["cheek"] if req["profile"] == "face" else None
    if guide and guide["part"] != req["object"]:
        guide = None
    rows = {}
    for label, cid in req["labels"].items():
        rows[cid] = {}
        for key, record in samples["cards"][cid]["references"].items():
            ref = safe(folder, lock["reference"] + "/" + key + "_subject.png", file=True)
            with Image.open(ref) as source, Image.open(d / label / ("ref_" + key + ".png")) as render:
                need(source.size == render.size and render.mode == "RGBA", "기준 촬영 크기·알파 오류")
                x, y, w, h = stages[req["stage"]]["regions"].get(key, [0, 0, *source.size])
                box = (x, y, x + w, y + h)
                a, b = [np.asarray(pic.crop(box).getchannel("A")) > 127 for pic in (source, render)]
            if not record["complete"] or not (a.any() and b.any()):
                rows[cid][key] = None
                continue
            # 원화의 차이는 참고 자료다. 기존 stage 통과 조건이나 선발 순서를 만들지 않는다.
            inter = int((a & b).sum())
            rows[cid][key] = dict(
                iou=inter / int((a | b).sum()),
                dice=2 * inter / int(a.sum() + b.sum()),
                cheek=lower_cheek(a, b, views[key], y, guide),
                outside_px=int((b & ~a).sum()),
                inside_missing_px=int((a & ~b).sum()),
            )
    write(d / "alignment.json", rows)


def figure(src, title, slot=""):
    src = quote(src, safe="/._-")
    attr = f' data-slot="{slot}"' if slot else ""
    title = escape(title)
    return (
        f'<figure><a href="{src}" target="_blank" rel="noopener"><img src="{src}" alt="{title}"{attr}></a>'
        f"<figcaption>{title}</figcaption></figure>"
    )


def table(head, rows):
    def cells(tag, fields):
        return "<tr>" + "".join(f"<{tag}>{escape(str(x))}</{tag}>" for x in fields) + "</tr>"

    return (
        '<div class="scroll"><table><thead>'
        + cells("th", head)
        + "</thead><tbody>"
        + "".join(cells("td", r) for r in rows)
        + "</tbody></table></div>"
    )


def diagnostics(d, req, samples):
    rows, details = [], []
    comparison = read(d, "alignment.json")
    for label, cid in req["labels"].items():
        q = samples["cards"][cid]
        path = " + ".join(f"{s['axis']} {s['amount']:+.3g}" for s in req["recipes"][cid]) or "공통 초안"

        def bounds(k):
            return f"{q[k][0]:.3f}–{q[k][3]:.3f}"

        turns = q["turn_change_deg"]
        rows.append(
            [
                label,
                cid,
                path,
                f"{q['max_mm']:.3f}",
                bounds("edge_ratio"),
                bounds("area_ratio"),
                f"{turns[2]:.2f}°" if turns else "미확인",
                q["flipped"],
                "검토 가능" if q["valid"] else "구조 보류",
            ]
        )
        for view, item in comparison[cid].items():
            data = (
                ["표시 범위 부족", "—", "—", "—"]
                if item is None
                else [
                    f"{item['iou']:.4f}",
                    f"{item['dice']:.4f}",
                    item["outside_px"],
                    item["inside_missing_px"],
                ]
            )
            cheek = item and item.get("cheek")
            side = f"{cheek['left_px']:+.1f} / {cheek['right_px']:+.1f}" if cheek else "—"
            details.append([label, view, *data, side])
    return (
        "<h2>구조 진단</h2><p>면의 방향·붕괴와 새로 생긴 자기 교차를 구분합니다. "
        "관측 가능한 범위에서 검토 가능하다는 뜻이며 미적 승인과 최종 가동 판정은 별도입니다.</p>"
        + table(
            ["표시", "ID", "변형", "최대 이동 mm", "변 길이비", "면적비", "법선각 변화 P95", "반전", "판정"],
            rows,
        )
        + "<details><summary>등록 시점의 전경 대조</summary><p>같은 표시 범위의 전체 전경 또는 등록 구역을 비교합니다. "
        "입 높이의 좌우 값은 화면 양끝의 중앙값입니다. 양수는 원화 밖에 위치하며 외곽선·목도 포함할 수 있습니다.</p>"
        + table(["표시", "구도", "IoU", "Dice", "외부 px", "부족 px", "입 높이 좌/우 px"], details)
        + '</details><p><a href="samples.json">형상과 표정별 교차 기록</a> · '
        '<a href="request.json">조형 설정</a> · <a href="observation.json">최초 관찰</a></p>'
    )


def board(folder, d, req, revealed=False):
    samples = read(d, "samples.json")
    cards = samples["cards"]
    title = "선발 검토" if revealed else "첫인상 비교"
    output = [
        '<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>D3D · {title}</title><style>{STYLE}</style><main><header><small>D3D / {'1.7' if req.get('form_version') == 2 else '1.6' if req.get('edition') == 2 else '1.5'} &nbsp; · &nbsp; {escape(req['target'])} / {d.name}</small>",
        f"<h1>{title}</h1><p>공통 초안의 비례와 연결부를 확인한 뒤 같은 각도에서 인상과 굴곡을 비교하세요. "
        "사진을 열면 원본 크기로 볼 수 있습니다.</p></header>",
        '<details><summary>공통 초안의 정면과 측면</summary><div class="pair">',
        figure("proxy_0.png", "정면"),
        figure("proxy_90.png", "측면"),
        "</div></details>",
    ]
    if revealed:
        output.append(diagnostics(d, req, samples))
        if req.get("edition") == 2:
            pairs = read(d, "pairs.json")
            if "contours" in pairs:
                from ..form.contours import cells, HEADERS
                output.append("<h2>입 옆의 곡면과 턱 경사</h2><p>같은 높이의 가로 기울기와 입 위에서 턱으로 내려가는 전후 차이를 따로 보세요. "
                              "각도별 값은 등록한 입선이 피부 안쪽으로 남은 투영 거리(mm)입니다. 음수는 외곽을 넘어선 경우로 실제 가림·관통과 구별합니다. "
                              "입선과 피부, 중립과 힘준 표정을 확인합니다. 수치에 미적 합격선은 없습니다.</p>")
                output.append(table(["후보", *HEADERS], [[label, *cells(pairs["contours"][cid])]
                                                          for label, cid in req["labels"].items()]))
            output.append("<h2>판독 영역의 실제 차이</h2><p>같은 원래 정점 " + str(pairs["vertices"])
                          + "개를 비교했습니다. 사진은 해당 구역을 감싼 사각형입니다. 빛·가림도 영향을 줍니다.</p>")
            output.append(table(["안", "좌표", "이동점", "P95 mm", "최대 mm", "+45° px", "−45° px", "+60° px", "−60° px"],
                [[k, "구별" if q["distinct"] else "중복", q["changed"], round(q["p95_mm"], 4), round(q["max_mm"], 4),
                  *[pairs["pixels"][p][k] for p in ("flat_45", "flat_-45", "clay_60", "clay_-60")]]
                 for k,q in pairs["pairs"].items()]))
            output.append(table(["후보", "해석", "재적합 부속과 최대 변위 mm"],
                [[cid, title, ", ".join(f'{k} {v["peak_mm"]:.3f}' for k,v in cards[cid]["attachments"].items()) or "미지정"]
                 for cid,title in req["intents"].items()]))
            output.append("<p>qualification.draft.json에서 유효안 네 개를 지정하고 목록 순서 1~4의 여섯 쌍을 기록하세요. 부족하면 보류하고 다른 해석을 추가하세요.</p>")
            rows = [[k, c["id"], c["pose"], round(c["center_mm"], 4), round(c["max_mm"], 4),
                     "충족" if c["passed"] else "보류"] for k, q in cards.items() for c in q.get("closures", [])]
            if rows:
                output.append(table(["안", "입술", "표정", "중앙 높이차 mm", "최대 간격 mm", "판정"], rows))
    elif req.get("edition") == 2:
        output.append("<p>원작의 특징과 입체의 연결, 표정과 부착을 먼저 보고 각 안의 실제 차이와 가능 여부를 기록하세요. "
                      "조형 참고 그림의 선을 맞추기 위해 다른 구도의 인상을 훼손하지 않습니다.</p>")
    picks = [(f"clay_{y}", f"단색 {y}°") for y in CLAY]
    picks += [(f"flat_{y}", f"무조명 {y}°") for y in FLAT]
    poses = [p for p in next(iter(cards.values()))["crossings"] if p != "rest"]
    for p in poses:
        action, intensity = p.rsplit("_", 1)
        from ..form.contract import EXTRA
        name = {**EXTRA, "blink": "눈 감기", "smile": "미소", "open": "개구", "mixed": "미소·개구", "return": "복귀"}.get(action, action)
        picks.append(("pose_" + p, f"{name} {intensity}%"))
    output.append('<h2>한 각도씩 돌려 보기 · <span id="current" aria-live="polite">단색 45°</span></h2><nav>')
    for tag, text in picks:
        active = str(tag == "clay_45").lower()
        output.append(
            f'<button type="button" data-view="{tag}" aria-pressed="{active}">{escape(text)}</button>'
        )
    output.append(
        '</nav><div class="viewbar"><label for="zoom">동시 확대</label>'
        '<input id="zoom" type="range" min="1" max="4" value="1" step="0.1">'
        '<output for="zoom">1.0×</output><button id="reset" type="button">원래 크기</button>'
        "<span>사진 위에서 마우스를 움직이면 모두 같은 부분을 보여 줍니다.</span></div>"
        '<div class="grid" id="compare">'
    )
    for label in req["labels"]:
        output.append(figure(label + "/clay_45.png", label, label))
    output.append("</div>")
    if not poses:
        output.append(
            '<p class="notice">초안에서 촬영한 표정 키가 없습니다. 표정·관절 가동은 미확인입니다.</p>'
        )
    output.append(
        "<p>단색은 선택 영역의 기하 표면입니다. 무조명과 표정은 지정한 부속까지 함께 봅니다. "
        "실제 장착·최종 재질·교환본은 조립에서 확인합니다.</p><h2>등록 원화와 대조</h2>"
    )
    if not req["views"]:
        output.append(
            '<p class="notice">직접 대조 미확인 · ' + escape(req["settings"]["hidden_reason"]) + "</p>"
        )
    root = read(folder, "review_lock.json")["reference"]
    for key in req["views"]:
        src = os.path.relpath(folder / root / (key + "_subject.png"), d).replace(chr(92), "/")
        output.append(f'<details><summary>{escape(key)}</summary><div class="grid">' + figure(src, "등록 원화"))
        output.extend(figure(f"{label}/ref_{key}.png", label) for label in req["labels"])
        output.append("</div></details>")
    output.append(f"<script>{SCRIPT}</script></main></html>")
    write(d / ("comparison.html" if revealed else "inspection.html"), "\n".join(output))
