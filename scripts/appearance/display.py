"""최초 관찰과 수치 기록은 서로 다른 화면이다. 화면 목록은 촬영된 파일에서만 읽는다."""

import html
import os
from urllib.parse import quote

from ..base import read, write, safe, need, nonempty, sha, finite
from ..validation import inspection


def esc(value):
    return html.escape(str(value), quote=True)


def link(folder, file):
    return quote(os.path.relpath(file, folder).replace("\\", "/"))


def questions(result):
    rows = {
        "views": "같은 방향에서 소체·착장 또는 단독 부품의 외곽, 가림, 고정부에 어떤 차이가 보입니까?",
        "surface": "기본색, 조명과 법선을 바꿨을 때 새로 보이는 굴곡·끊김·재질 차이는 무엇입니까?",
        "boundary": "가림을 벗긴 경계와 가동·복귀를 확인하고 확인하지 못한 부위를 적어 주세요.",
    }
    if result.get("face"):
        rows["face"] = ("양쪽 45°·60°와 측면의 먼 눈, 입꼬리에서 볼과 턱·목으로 이어지는 면은 어떻습니까?"
                        if "form" in result else "양 사선·양 측면의 눈과 입, 턱·뒷목·옷깃이 어떻게 이어집니까?")
    if result.get("gaze"):
        rows["gaze"] = ("시선과 관찰 방향을 따로 바꿔 보세요. 코와 귀 쪽 가림, 위아래 추종, "
                        "끝각에서 감았을 때의 틈·관통과 중립 복귀는 어떻습니까?")
    if result.get("expressions"):
        rows["expression"] = "미소·개구 등 실제 제공된 표정의 중간과 끝, 복귀에서 달라지는 부분은 무엇입니까?"
    if result.get("target_viewer"):
        rows["target"] = "지정 뷰어의 실제 버전·구도·재생 표본과 결과를 기록하세요."
    return rows


def add_draft(d, draft):
    result = read(d, "appearance/result.json")
    q = questions(result)
    draft["appearance"] = {k: "" for k in q}
    draft["reading_seconds"] = None
    if result["target_viewer"]:
        draft["target_proof"] = dict(
            asset=result["asset"], viewer=result["target_viewer"], version="", images={}
        )
    return draft


def check(d, record):
    result = read(d, "appearance/result.json")
    q = questions(result)
    answers = record.get("appearance")
    duration = record.get("reading_seconds")
    need(
        duration is None or finite(duration) and duration > 0,
        "실제로 잰 판독 시간을 초 단위로 적거나 null로 두세요.",
    )
    need(isinstance(answers, dict) and set(answers) == set(q), "실제 GLB 외관 검토 질문이 누락됐습니다.")
    for k, v in answers.items():
        need(len(nonempty(v, k).strip()) >= 8, k + " 방향과 실제 관찰을 기록하세요.")
    need(result["target_viewer"] or "target_proof" not in record, "지정하지 않은 뷰어의 근거가 추가됐습니다.")
    if result["target_viewer"] and record["decision"] == "pass":
        proof = record.get("target_proof", {})
        need(
            isinstance(proof, dict)
            and proof.get("asset") == result["asset"]
            and proof.get("viewer") == result["target_viewer"],
            "지정 뷰어에 사용한 파일·도구가 다릅니다.",
        )
        nonempty(proof.get("version"), "지정 뷰어 버전")
        need(isinstance(proof.get("images"), dict) and proof["images"], "지정 뷰어의 실제 화면이 필요합니다.")
        from PIL import Image

        for file, digest in proof["images"].items():
            need(
                file.endswith(".png") and sha(safe(d, "target/" + file, file=True)) == digest,
                "지정 뷰어 화면 변경",
            )
            with Image.open(safe(d, "target/" + file, file=True)) as im:
                need(im.format == "PNG" and min(im.size) > 1, "지정 뷰어의 실제 PNG가 필요합니다.")
                need(any(a != b for a, b in im.convert("RGB").getextrema()), "지정 뷰어의 단색 화면")


STYLE = """*{box-sizing:border-box}html{color-scheme:light}body{margin:0;background:#f4f5f1;color:#16303c;
font:16px/1.6 'Malgun Gothic',system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:1350px;margin:auto;padding:18px 3vw 52px}h1,h2,h3,p,figure{margin:0}
h1{letter-spacing:-.045em;font-size:clamp(23px,3vw,34px);line-height:1.3;margin:14px 0 10px}
h2{font-size:21px;letter-spacing:-.04em}header{border-top:5px solid #216a65;padding-top:12px}
.eyebrow{color:#13625e;font-weight:bold;letter-spacing:.09em;font-size:14px}
p{margin:8px 0 14px}nav{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:12px 0}
button,a{font:inherit;color:#145f67;text-underline-offset:4px}button{background:white;border:1px solid #95acae;
border-radius:6px;min-height:44px;min-width:48px;padding:5px 13px;cursor:pointer;font-weight:650}
button:hover{background:#d6eee7}button[aria-pressed=true]{background:#0f655f;border-color:#0f655f;color:white}
:focus-visible{outline:3px solid #da690a;outline-offset:2px}section,details{margin-top:17px;border-top:1px solid #b8cacb;padding-top:12px}
summary{cursor:pointer;font-size:18px;font-weight:bold;padding:8px 0}
.pairs,.tiles,.rail{display:grid;gap:12px}
.pairs{grid-template-columns:repeat(2,minmax(0,1fr));margin:10px 0 15px}
.pairs figure:only-child{grid-column:1/-1;width:min(680px,100%);margin:auto}
@media(min-width:1160px){.pairs:has(>figure:nth-child(4)){grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(min-width:761px){.pairs:has(>figure:nth-child(3):last-child),.pairs:has(>figure:nth-child(6):last-child){grid-template-columns:repeat(3,minmax(0,1fr))}}
.tiles{grid-template-columns:repeat(auto-fit,minmax(min(295px,100%),1fr));margin:12px 0}
.rail{grid-template-columns:repeat(auto-fit,minmax(98px,1fr));gap:5px;margin-top:10px}
figcaption{font-size:14px;text-align:center;padding:7px 4px;background:#e1e9e8;color:#21454e;font-weight:600}
figure{min-width:0}figure a{display:block;background:#18212b}img{width:100%;height:auto;display:block;object-fit:contain}
.pairs img{max-height:58vh}.tiles img{max-height:540px}#turn img{max-height:65vh}
#turn{margin:6px auto;max-width:690px}.controls{display:flex;gap:12px;align-items:center;margin-top:7px}
input[type=range]{flex:1;min-width:40px;accent-color:#126b63}output{font-variant-numeric:tabular-nums;min-width:4em}
[hidden]{display:none!important}table{border-collapse:collapse;width:100%;font-size:14px;background:white}
td,th{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #d0ddde}
th{background:#193543;color:white}tbody tr:nth-child(even){background:#e9efee}
.scroll{overflow:auto}small{color:#4f676c}
@media(max-width:760px){main{padding:12px 14px}button{padding:5px 7px;min-width:44px}
.pairs{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
.pairs figure:only-child{grid-column:1/-1}nav{gap:5px}.pairs img{max-height:none}
figcaption{font-size:13px}.tiles{grid-template-columns:1fr}td,th{min-width:90px}h2{font-size:19px}}
"""


def top(title, caption):
    return (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><link rel="icon" href="data:,"><title>'
        + esc(title)
        + "</title><style>"
        + STYLE
        + '</style></head><body><main><header><div class="eyebrow">D3D　 /　 '
        + esc(caption)
        + "</div><h1>"
        + esc(title)
        + "</h1></header>"
    )


def figure(url, title, extra=""):
    return (
        f'<figure {extra}><figcaption>{esc(title)}</figcaption><a href="{esc(url)}" target="_blank" '
        f'rel="noopener"><img alt="{esc(title)}" loading="lazy" src="{esc(url)}"></a></figure>'
    )


def caption(shot, wardrobe):
    labels = {"base": "가림 해제" if shot.get("visibility_only") else "중립 소체",
              "body": "소체 전환", "worn": "착장" if wardrobe else "전체"}
    camera = (f'원근 보조 · {shot["distance_m"]:.3f} m · 세로 {shot["vfov"]:.1f}°'
              if shot.get("distance_m") is not None else '직교')
    title = camera + " · " + labels[shot["state"]] + " · " + str(shot["yaw"]) + "°"
    if shot["category"] == "gaze":
        x, y, w = shot["gaze"]
        return f"{title} · 시선 가로 {x:g}° 세로 {y:g}° · 감기 {w:.0%}"
    if shot["category"] == "face":
        return title + " · 얼굴과 목"
    if shot["category"] == "orbit":
        return title
    if shot["category"] == "holdout":
        return title + " · 고도 " + str(shot["elevation"]) + "° · " + ("미소 32% + 개구 18%" if "weights" in shot else "중립")
    channel = {
        "pbr": "최종 외관",
        "baseColor": "기본색",
        "normal": "음영 법선",
        "geometry": "기하 법선",
        "alpha": "불투명도",
        "metallic": "금속성",
        "roughness": "거칠기",
        "tangent": "탄젠트 부호",
    }[shot["channel"]]
    code = shot["id"]
    part = code.split("_")
    if shot["category"] == "oral":
        return title + " · " + ("구강만 숨김" if part[1] == "rim" else "입선·받침과 구강 숨김")
    if shot["category"] == "expression":
        from ..form.contract import EXTRA
        title += (
            " · "
            + {
                **EXTRA,
                "smile": "미소",
                "open": "입 벌리기",
                "blink": "눈 감기",
                "mixed": "미소·개구 혼합",
                "return": "중립 복귀",
            }[part[0]]
        )
        if len(part) > 1:
            title += " " + part[1] + "%"
    if "animation" in shot:
        title += f" · 동작 {shot['animation'] + 1} · {shot['seconds']:.3f}초"
    if shot["category"] == "extra" and shot.get("distance_m") is None:
        title += " · 고도 " + str(shot["elevation"]) + "°"
    if code == "mipmap_far":
        title += " · 원거리"
    return title + " · " + channel


def board(d, job, plan, lock=None):
    info = read(d, "appearance/views.json")
    result = read(d, "appearance/result.json")
    body = [top(plan["name"] + " · GLB 외관 대조", "최초 관찰" if job else "기존 인계본 진단")]
    if not job:
        body.append(
            '<p>보관한 파일의 별도 진단입니다. 기존 판정은 유지됩니다. <a href="appearance/report.html">측정 결과 보기</a></p>'
        )
    subject = "전신과 얼굴을 함께" if result["face"] else "전체 외형을"
    body.append(
        "<p>45° 사선에서 시작합니다. 방향 버튼과 좌우 방향키로 "
        + subject
        + " 돌려보세요. 사진을 누르면 원본을 엽니다.</p>"
        "<p>조형은 직교 회전에서 대조하세요. 원근 보조 사진은 시선과 가림을 볼 때 씁니다. 원화 비교에는 등록한 카메라를 사용합니다.</p>"
    )
    shots = info["shots"]

    def render(s):
        title = caption(s, len(info["states"]) >= 2)
        return figure("appearance/images/" + s["id"] + ".png", title)

    if "form" in result:
        if result["face"]:
            body.append("<p>60°와 300°(−60°)는 얼굴 확대 전용입니다. 먼 눈과 입 옆, 볼 아래에서 턱 밑까지 비교하세요.</p>")
        if result["form"]["mode"] != "single":
            body.append("<p>가림 해제는 착장 변형을 유지합니다. 실제 소체와 구분해 확인하세요.</p>")
    angles = sorted({s["yaw"] for s in shots if s["category"] in ("orbit", "face")})
    body.append(
        '<nav aria-label="관찰 방향">'
        + "".join(
            f'<button type="button" data-angle="{a}" aria-pressed="false">{a}°</button>' for a in angles
        )
        + "</nav>"
    )
    body.append('<h2 id="selected" aria-live="polite"></h2>')
    for a in angles:
        current = [s for s in shots if s["category"] in ("orbit", "face") and s["yaw"] == a]
        body.append(f'<div class="pairs" data-view="{a}">' + "".join(render(s) for s in current) + "</div>")
    body.append("<section><h2>남길 관찰</h2>")
    qs = questions(result)
    if job:
        qs.update(inspection.questions(plan, plan["stages"][-1]))
    for k, v in qs.items():
        body.append("<p><b>" + esc(k) + "</b>　" + esc(v) + "</p>")
    body.append("</section>")

    def group(name, items, opened=False):
        if items:
            body.append(
                "<details"
                + (" open" if opened else "")
                + "><summary>"
                + esc(name)
                + '</summary><div class="tiles">'
                + "".join(items)
                + "</div></details>"
            )

    if "gaze" in result:
        body.append('<p><a href="appearance/gaze.html">3D 시선·표정 조작 열기</a> · 카메라와 시선을 각각 조작합니다.</p>')
        group("시선과 눈꺼풀 · 양안, 좌우 사선과 측면",
              [render(s) for s in shots if s["category"] == "gaze"], opened=True)
    for code, title in [
        ("oral", "입선과 받침 · 같은 구도에서 구강과 받침을 차례로 가린 대조"),
        ("holdout", "선발에 쓰지 않은 별도 시점과 동작"),
        ("expression", "표정과 법선"),
        ("motion", "인계 동작"),
        ("materials", "기본색과 재질·법선"),
        ("extra", "보조 사선과 원근"),
    ]:
        items = [s for s in shots if s["category"] == code]
        if code == "oral" and items:
            # 같은 기준 컷에서 구강만 뺀 경우와 받침까지 뺀 경우를 바로 이어 놓는다.
            state = items[0]["state"]
            series = []
            for angle in (315, 45, 300, 60):
                series.extend(s for s in shots if s["category"] in ("face", "oral")
                              and s["state"] == state and s["yaw"] == angle)
            items = series
        group(title, [render(s) for s in items], opened=code == "holdout")
    pose = read(d, "appearance/seams.json")
    pairs = []
    for a, b in zip(pose["native"]["samples"], pose["glb"]["samples"], strict=True):
        if "photo" not in a:
            continue
        pictures = [
            figure(
                "appearance/poses/" + row["photo"]["file"],
                name + " · " + row["id"] + " · " + str(round(row["mix"] * 100)) + "%",
            )
            for name, row in (("편집본", a), ("GLB 재수입", b))
        ]
        pairs.append('<div class="pairs">' + "".join(pictures) + "</div>")
    if pairs:
        body.append(
            "<details><summary>수동 복합 자세 · 두 형식 대조</summary>" + "".join(pairs) + "</details>"
        )
    if job:
        old = []
        for name in plan["stages"][-1]["views"]:
            ref = safe(job, lock["reference"] + "/" + name + "_subject.png", file=True)
            old.append(figure(link(d, ref), name + " 원화"))
            old.append(figure(name + ".png", name + " 등록 모델"))
            if (d / (name + "_restored.png")).exists():
                old.append(figure(name + "_restored.png", name + " 복원"))
        group("등록 원화와 같은 구도의 모델", old)
        group(
            "단독·장착 세부 확대",
            [figure("details/" + q["id"] + ".png", q["id"]) for q in plan["quality"]["details"]],
        )
        images = read(d, "measurements.json")["inspection"]
        orbit = sorted(k for k in images if k.startswith("angle_"))
        if orbit:
            body.append(
                '<details><summary>편집 장면 24방향 · 연속 넘김</summary><div class="controls">'
                '<input aria-label="회전 위치" type="range" min="0" max="23" value="0"><output>0°</output></div>'
                '<div id="turn">'
                + figure(orbit[0] + ".png", "기본 자세")
                + '</div><div class="rail">'
                + "".join(figure(k + ".png", str(int(k[-3:])) + "°") for k in orbit)
                + "</div></details>"
            )
        group("위·아래 사선과 동작", [figure(k + ".png", k) for k in images if k not in orbit])
        for sub, title in (("exchange", "재개방과 재수입 대조"), ("checks", "관절·접합과 가림 제거")):
            group(
                title,
                [
                    figure(link(d, p), p.relative_to(d).with_suffix("").as_posix())
                    for p in sorted((d / sub).rglob("*.png"))
                ],
            )
    body.append("""<script>
const buttons=[...document.querySelectorAll('button[data-angle]')];
function choose(a){
 document.querySelectorAll('[data-view]').forEach(x=>x.hidden=x.dataset.view!==a);
 buttons.forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.angle===a)));
 document.querySelector('#selected').textContent=a+'°';
}
buttons.forEach((el,i)=>{
 el.onclick=()=>choose(el.dataset.angle);
 el.onkeydown=e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
 e.preventDefault();const b=buttons[(i+(e.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length];b.focus();b.click()}};
});
choose('45');
const range=document.querySelector('input');
if(range)range.oninput=()=>{
 const angle=Number(range.value)*15;
 document.querySelector('output').textContent=angle+'°';
 const file='angle_'+String(angle).padStart(3,'0')+'.png';
 document.querySelector('#turn img').src=file;
 document.querySelector('#turn a').href=file;
 document.querySelector('#turn figcaption').textContent='기본 자세 '+angle+'°';
};
</script></main></body></html>""")
    write(d / "inspection.html", "\n".join(body))


def table(columns, rows):
    return (
        '<div class="scroll"><table><thead><tr>'
        + "".join("<th>" + esc(x) + "</th>" for x in columns)
        + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join("<td>" + esc(x) + "</td>" for x in row) + "</tr>" for row in rows)
        + "</tbody></table></div>"
    )


def tables(out):
    lines = []
    r = read(out, "sections.json")
    if r["slices"]:
        lines.append(
            "<section><h2>몸통 단면과 이웃 높이</h2><p>실제 폭과 높이는 mm입니다. 타원과의 차이는 이상을 찾기 위한 참고값입니다.</p>"
        )
        rows = []
        for name, section in r["slices"].items():
            for x in sorted([section, *section.get("neighbors", [])], key=lambda a: a.get("height_m", 0)):
                if x.get("unavailable"):
                    rows.append([name, x["unavailable"]] + ["—"] * 6)
                    continue
                rows.append(
                    [
                        name,
                        round(1000 * x["height_m"], 2),
                        *[round(y, 2) for y in x["widths_mm"]],
                        *[round(y, 2) for y in x["deviation_pct"]],
                    ]
                )
        lines.append(
            table(["부위", "높이", "가로", "깊이", "사선 +", "사선 −", "편차 + %", "편차 − %"], rows)
        )
        lines.append("</section>")
    face = r["face"]
    if face and not face.get("unavailable"):
        lines.append(
            "<section><h2>얼굴 앞면의 깊이와 접선</h2><p>가로 위치는 본체 좌표 X의 음·양 방향으로 구분합니다. 수치는 깊이 mm와 표본 간 방향 변화 °입니다.</p>"
        )
        data = [
            ["볼 중간의 돌출량", *face["bulge_by_side_mm"]],
            ["코끝에서 옆으로 내려간 깊이", *face["nose_drop_mm"]],
        ]
        for name, c in face["curves"].items():
            data.append(
                [
                    {"jaw": "턱", "cheek": "볼", "mouth": "입가", "under_eye": "눈 아래"}[name]
                    + " 최대 회전",
                    *c.get("max_turn_deg", ["미확인", "미확인"]),
                ]
            )
        lines.append(
            table(
                ["항목", "−X", "+X"],
                [[name, *[round(x, 3) if isinstance(x, float) else x for x in row]] for name, *row in data],
            )
        )
        lines.append("</section>")
    motion = read(out, "motion.json")
    if len(motion) > 1:
        lines.append(
            "<section><h2>외부 재생 대조</h2><p>본 행렬과 모프 계수는 파일에서 같은 시점을 계산해 대조했습니다. 정지 경계를 넘은 부품 수와 촬영 범위를 벗어난 부품 수를 구분합니다.</p>"
        )
        lines.append(
            table(
                ["표본", "모프 최대 오차", "행렬 최대 오차", "정지 경계 밖", "구도 밖"],
                [
                    [
                        k,
                        f"{x['weight_error']:.3g}",
                        f"{x['matrix_error']:.3g}" if "matrix_error" in x else "—",
                        len(x["beyond_rest"]) if "beyond_rest" in x else "—",
                        len(x["crop"]) if "crop" in x else "—",
                    ]
                    for k, x in motion.items()
                ],
            )
        )
        lines.append("</section>")
    seam = read(out, "seams.json")
    if any(s["rings"] or len(s["samples"]) > 1 or s["samples"][0]["checks"] for s in seam.values()):
        lines.append("<section><h2>가동과 접합</h2>")
        rows = []
        for mode, val in seam.items():
            for item in val["samples"]:
                checks = item["checks"]
                gaps = [x["max_mm"] for x in checks if "max_mm" in x]
                hit = sum(x["count"] - x["allowed"] for x in checks if "allowed" in x)
                rows.append(
                    [
                        mode,
                        item["id"],
                        item["mix"],
                        round(item["motion_mm"], 4),
                        round(item["split_mm"], 4),
                        round(item["paired_mm"], 5) if "paired_mm" in item else "—",
                        round(max(gaps), 4) if gaps else "—",
                        hit if any("allowed" in x for x in checks) else "—",
                    ]
                )
        lines.append(
            table(
                [
                    "파일",
                    "표본",
                    "강도",
                    "이동 mm",
                    "분할 간격 mm",
                    "형식 간 mm",
                    "경계 간격 mm",
                    "예외 밖 교차",
                ],
                rows,
            )
        )
        lines.append(
            table(
                ["파일", "연결", "변", "누락"],
                [[mode, q["id"], q["edges"], q["missing"]] for mode, v in seam.items() for q in v["rings"]],
            )
        )
        intent = {"touch":"접촉", "clearance":"이격", "thickness":"두께"}
        reach = [[mode, s["id"], q["id"], r["id"], intent.get(r.get("purpose"), "거리"),
                  ", ".join(f"{x:.4f}" for x in r.get("nearest_mm", [])) or "—",
                  ", ".join(f"{x:.4f}" for x in r["gaps_mm"])]
                 for mode, val in seam.items() for s in val["samples"] for q in s["checks"] for r in q.get("reach", [])]
        if reach:
            lines.append(table(["파일", "표본", "접촉쌍", "지지 구역", "용도", "점별 최소 mm", "점별 최대 mm"], reach))
        sizes = [[mode, s["id"], key, [round(q, 3) for q in v["radius_mm"]], [round(q, 3) for q in v["axis_mm"]]]
                 for mode, val in seam.items() for s in val["samples"] for key, v in s.get("shape", {}).items()]
        if sizes:
            lines.append("<details><summary>자세별 단면 · 반경과 고리 중심 사이 거리</summary>"
                         + table(["파일", "표본", "구역", "반경 mm", "중심 거리 mm"], sizes) + "</details>")
        lines.append("</section>")
    return lines


def report(out, summary):
    e = read(out, "environment.json")
    brow = e["browser"]
    validation = read(out, "validator.json")["issues"]
    t = [
        top("GLB 외관 검사 기록", "관찰 후 대조"),
        '<p><a href="../inspection.html">관찰 화면</a></p>',
        "<p>"
        + esc(summary["coverage"])
        + " · "
        + ("검토 자료 생성" if summary["passed"] else "보류")
        + "</p>",
        table(
            ["항목", "결과"],
            [
                ["인계본 SHA-256", summary["asset"]],
                ["촬영 환경", e["webgl"]["renderer"]],
                ["브라우저", brow],
                ["환경광 SHA-256", e["hdri_sha256"]],
                ["기본 회전 / 전체", f"{summary['orbit']} / {summary['shots']}"],
                [
                    "Validator 오류 / 경고",
                    str(validation["numErrors"]) + " / " + str(validation["numWarnings"]),
                ],
            ],
        ),
        "<section><h2>확인할 사항</h2>",
        table(["검사", "상태", "내용"], [[x["topic"], x["status"], x["reason"]] for x in summary["flags"]]),
        "</section>",
    ]
    if "gaze" in summary:
        g = summary["gaze"]
        t.append('<h2>안구 가동</h2><p><a href="gaze.html">조작 화면</a> · '
                 '<a href="gaze.json">수치 원본</a> · ' + str(g["samples"]) + '자세</p>')
        t.append(table(["눈", "검사 형태", "안구 반지름 범위 mm", "상향 추종 mm", "하향 추종 mm", "테두리 탐색 최댓값 mm", "당시 시선·감기"],
                       [[side, data["shape"], data["radius_mm"], data["up_mm"], data["down_mm"], data["rim_peak_mm"], data["rim_pose"]]
                        for side, data in g["eyes"].items()]))
    t.extend(tables(out))
    if "form" in summary:
        form = summary["form"]
        if "refinement" in form:
            from ..form.contours import cells, HEADERS
            info = form["refinement"]
            profile = info["contours"]
            if "isolation" in info:
                t.append("<h2>구강과 입선의 외곽 영향</h2><p>같은 중립에서 입 높이 구간만 대조했습니다. "
                         "앞쪽에 다른 부품이 있으면 변화가 가려질 수 있습니다. 교차와 판정은 접촉 검사에서 확인하세요.</p>")
                for row in info["isolation"]:
                    if "unavailable" in row:
                        t.append("<p>" + esc(row["unavailable"]) + "</p>")
                t.append(table(["기준 사진", "분리 사진", "색 차이 px", "대응 행", "한쪽만 보인 행", "최대 외곽 변화 px"],
                               [[r[k] if r[k] is not None else "미확인" for k in
                                 ("baseline", "id", "changed_px", "paired_rows", "lost_rows", "peak_px")]
                                for r in info["isolation"] if "unavailable" not in r]))
            if "unavailable" not in profile:
                t.append("<h2>인계 GLB의 입 옆과 턱</h2><p>중립 깊이와 등록한 입선의 투영 여유(mm)를 구분합니다. 음수는 기준 피부 밖 투영입니다.</p>"
                         + table(HEADERS, [cells(profile)]))
            if info["pivots"]:
                t.append(table(["기준", "관절", "중심 차이 mm", "상한 mm", "판정"],
                               [[v["id"], v["bone"], round(v["error_mm"], 5), v["limit_mm"],
                                 "충족" if v["passed"] else "보류"] for v in info["pivots"]]))
            if info["regions"]:
                t.append("<h2>동작별 실제 이동</h2>" + table(
                    ["영역", "부품", "표본", "최대 mm", "중앙값 mm", "상하 mm", "전후 mm", "판정"],
                    [[r["id"], r["part"], v["shot"], *[round(v[k], 4)
                      for k in ("max_mm", "median_mm", "up_mm", "forward_mm")], "충족" if v["passed"] else "보류"]
                     for r in info["regions"] for v in r["samples"]]))
        if form["reason"]:
            t.append("<h2>소체 확인 범위</h2><p>" + esc(form["reason"]) + "</p>")
        if form["closures"]:
            t.append("<h2>입술 접촉과 개구</h2>")
            t.append(table(["검사", "표정", "가운데 높이차 mm", "양끝 거리 mm", "최대 거리 mm", "판정"],
                           [[r["id"], r["pose"], round(r["center_mm"], 4),
                             [round(v, 4) for v in r["ends_mm"]], round(r["max_mm"], 4),
                             "충족" if r["passed"] else "보류"] for r in form["closures"]]))
        if form["keys"]:
            t.append(table(["부품", "소체 키", "가중치", "최대 이동 mm"],
                           [[r["part"], r["key"], r["weight"], round(r["max_mm"], 4)] for r in form["keys"]]))
        if form["protected"]:
            t.append(table(["상태", "보호 구역", "원래 점", "최대 이동 mm", "상한 mm", "확인할 점"],
                           [[r["state"], r["id"], r["count"], round(r["max_mm"], 5), r["limit_mm"], r["worst"]]
                            for r in form["protected"]]))
        if form["support"]:
            t.append("<p>최저 지지를 기준면에 맞출 때의 높이 보정량 "
                     + esc(round(form["support"]["lift_mm"], 4)) + " mm · GLB의 좌표와 카메라는 유지했습니다.</p>")
            t.append(table(["소체 부품", "높이 보정 후 지지 간격 mm"],
                           [[k, round(v, 4)] for k, v in form["support"]["gaps_mm"].items()]))
        if form["bands"]:
            t.append("<h2>손·앞발·몸통의 국소 단면</h2>")
            t.append(table(["구역", "상태", "고리", "폭 mm", "깊이 mm", "대각 + mm", "대각 − mm", "축 방향 높이 mm"],
                           [[k, label, i + 1, *[round(x, 4) for x in (*v["widths_mm"], *v["diagonal_mm"], v["axial_span_mm"])]]
                            for k, band in form["bands"].items() for label, rows in band.items() for i, v in enumerate(rows)]))
    labels = {
        "single": "단독",
        "paired": "소체·착장",
        "hidden": "가림 해제·착장 (실제 소체 미확인)",
        "three": "소체 전환·착장·가림 해제",
        "sampled": "표본 측정",
        "not_requested": "선택하지 않음",
        "absent": "클립 없음",
        "proof_required": "직접 재생 근거 별도 확인",
        "not_designated": "미지정",
    }
    titles = {
        "wardrobe": "촬영 상태",
        "grounding": "접지",
        "material_intent": "재질 의도",
        "manual_poses": "복합 자세",
        "contacts": "영역별 접촉",
        "boundaries": "이음",
        "cross_sections": "몸통 단면",
        "facial_depth": "얼굴 앞면",
        "clips": "실제 클립",
        "target_viewer": "지정 뷰어",
    }
    t.append(
        "<section><h2>검증 범위</h2>"
        + table(["항목", "관찰 범위"], [[titles[k], labels[v]] for k, v in summary["scope"].items()])
        + "</section>"
    )
    normals = read(out, "normals.json")
    t.append(
        "<section><h2>저장 배열과의 법선 차이</h2><p>각도는 진단값입니다. 재수입 표정의 차이를 내보내기 결함으로 바로 판정하지 않습니다.</p>"
    )
    t.append(
        table(
            ["비교", "부품", "표정", "중앙값 °", "95백분위 °", "최대 °", "위치 mm", "연속 분할 최대 °"],
            [
                [
                    ("편집본" if mode == "native" else "재수입"),
                    name,
                    k,
                    *[round(row[f], 5) for f in ("median_deg", "p95_deg", "max_deg", "position_max_mm")],
                    round(row["discontinuity"]["max_deg"], 5)
                    if row["discontinuity"]["max_deg"] is not None
                    else "—",
                ]
                for mode, part in normals.items()
                for name, rows in part.items()
                for k, row in rows.items()
            ],
        )
    )
    t.append("</section><section><h2>검사 자료</h2>")
    for name in (
        "asset",
        "environment",
        "views",
        "validator",
        "placement",
        "motion",
        "sections",
        "split",
        "seams",
        "normals",
        "timing",
        "result",
    ):
        t.append(f'<p><a href="{name}.json">{name}.json</a></p>')
    t.append("</section></main></body></html>")
    write(out / "report.html", "\n".join(t))
