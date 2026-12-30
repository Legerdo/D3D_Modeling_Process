"""착장·표정 교차 장면을 점수 없는 시선 화면과 조립 근거에 함께 둔다."""

import base64
import math

import numpy as np

from scripts.appearance import motion, runtime, views
from scripts.base import need, read, safe, sha, write
from scripts.gaze.states import frame, inspect

from .gaze_cross import combined, phases
from . import oral

INDEX = "worn_gaze.json"


def shots(glb, g, spec):
    # 원래 20장과 다른 상태만 선택한다. 미등록 표정이 있는 것처럼 촬영하지 않는다.
    samples = {s["id"]: s for s in phases(g, spec)}
    choices = (
        ("wear_up", 0, "위 응시"),
        ("wear_down", 45, "아래 응시"),
        ("wear_b125", -45, "위 응시 · 감기 12.5%"),
        ("wear_b1000", 60, "위 응시 · 완전 감기"),
        ("smile_up", 45, "미소 · 위 응시"),
        ("smile_shut", 0, "미소 · 완전 감기"),
        ("open_down", -45, "개구 · 아래 응시"),
        ("open_ne", -60, "개구 · 오른쪽 위 응시 · 완전 감기"),
        ("mixed_half", 0, "미소와 개구 · 감기 50%"),
        ("pose_glare", 0, "상방 주시와 미간 하강"),
        ("pose_doubt", 45, "비대칭 반응"),
        ("pose_laugh", -45, "눈웃음과 입꼬리"),
    )
    rig = inspect(glb, g)
    center, span = frame(glb, g, rig)
    distance, width = span * 9., span * 2.8
    ids = sorted(p[0].node for p in glb.parts.values())
    rows = []
    for code, angle, label in choices:
        if code not in samples:
            continue
        sample = samples[code]
        rows.append(dict(id="worn_"+code, title=label, category="gaze_cross", state="worn",
                         center=center, span_m=width, distance_m=distance, near_m=distance*.01,
                         vfov=math.degrees(2*math.atan2(width/2, distance)), channel="pbr",
                         yaw=angle, elevation=0, ibl_rotation=90-angle, track=True, nodes=ids,
                         **combined(glb, g, spec, sample, rig)))
    mouth = spec.get("oral")
    if mouth and {"open","thrust","corner"} <= mouth["targets"].keys():
        points = np.vstack([glb.sample(p,normals=False)[0] for n in mouth["oral"]["inside"]
                            for p in glb.parts[n]])
        anchor = np.median(points,axis=0).tolist()
        view_width = max(float(np.ptp(points[:,0]))*3.5,span*1.1)
        for code,angle,weight in (("half",-45,.5),("max",0,1.),("side",90,1.)):
            values = dict(open=1.,thrust=1.,corner=weight)
            rows.append(dict(id="oral_cross_"+code, title=f"개구와 턱 전진 · 당김 {int(weight*100)}%",
                             category="gaze_cross",state="worn",nodes=ids,center=anchor,span_m=view_width,
                             distance_m=distance,near_m=distance*.01,yaw=angle,elevation=0,
                             vfov=math.degrees(2*math.atan2(view_width/2,distance)),channel="pbr",
                             ibl_rotation=90-angle,track=True,weights=oral.weights(glb,mouth,values)))
    return rows


def capture(out, glb, g, spec, meta, reference):
    poses = shots(glb, g, spec)
    data = dict(asset=glb.sha, frames=[], size=reference["size"], environment=reference["environment"])
    if poses:
        dest = safe(out, "worn_gaze")
        dest.mkdir()
        # 기존 렌더러 종료 뒤 실행한다. 대형 파일을 두 브라우저로 동시에 열지 않는다.
        got = runtime.invoke(dict(action="capture",asset=str(glb.path),hash=glb.sha,
                                  verify_accessors=list(meta["decoded"]),dest=str(dest),
                                  shots=poses,size=data["size"]),timeout=480)
        need(got["environment_id"] == data["environment"] and got["decoded"] == meta["decoded"]
             and not got["validation"]["issues"]["numErrors"], "표정 교차 렌더러·GLB 불일치")
        data["frames"] = got["frames"]
    write(out/INDEX, data)
    validate(out, glb, g, spec, reference)


def validate(out, glb, g, spec, reference):
    data = read(out, INDEX)
    expected = shots(glb, g, spec)
    need(data["asset"] == glb.sha == reference["asset"] and data["environment"] == reference["environment"]
         and data["size"] == reference["size"] and len(data["frames"]) == len(expected),
         "착장 표정 촬영 조건 또는 표본 수 불일치")
    for sample, actual in zip(expected, data["frames"], strict=True):
        file = safe(out, "worn_gaze/"+sample["id"]+".png",file=True)
        need(actual["id"] == sample["id"] and actual["visible"] == sample["nodes"]
             and actual["ibl_rotation"] == sample["ibl_rotation"] and sha(file) == actual["sha256"]
             and not views.check_pixels(file,data["size"])["empty"], "착장 교차 사진 누락·교체")
        expected_pose = motion.sample(glb, sample | {k:actual[k] for k in ("actual_matrices","actual_weights")})
        need(expected_pose["matched"], "착장 표정·시선 본 재생 불일치")
        m = np.reshape(actual["view"],(4,4)).T
        a = math.radians(sample["yaw"])
        from scripts.reference.projection import matrix
        matrix(actual["projection"], sample["distance_m"],sample["span_m"],sample["vfov"])
        focus = 1/math.tan(math.radians(sample["vfov"])*.5)
        need(np.allclose(m[2,:3],[math.sin(a),0.,math.cos(a)],atol=2.e-5)
             and np.allclose(m @ [*sample["center"],1],[0,0,-sample["distance_m"],1],atol=2.e-5)
             and np.allclose([actual["projection"][0],actual["projection"][5]],focus,rtol=1.e-5),
             "착장 시선 카메라 재생 불일치")
    return len(expected)


def files(out):
    return [safe(out,INDEX,file=True)] + [safe(out,"worn_gaze/"+s["id"]+".png",file=True)
                                         for s in read(out,INDEX)["frames"]]


def append_gallery(out, glb, g, spec):
    poses = shots(glb, g, spec)
    if not poses:
        return
    page = safe(out, "gaze.html", file=True)
    content = page.read_text("utf8")
    need("</main>" in content, "시선 열람 화면의 본문이 없습니다.")
    cards = []
    for shot in poses:
        raw = safe(out,"worn_gaze/"+shot["id"]+".png",file=True).read_bytes()
        image = base64.b64encode(raw).decode("ascii")
        title = f'원근 보조 · {shot["yaw"]}° · {shot["title"]} · {shot["distance_m"]:.3f} m · 세로 {shot["vfov"]:.1f}°'
        cards.append(f'<figure style="margin:0"><img alt="{title}" loading="lazy" '
                     f'style="width:100%;border-radius:10px" src="data:image/png;base64,{image}">'
                     f'<figcaption>{title}</figcaption></figure>')
    gallery = ('<section style="padding:20px 0"><h2>전체 표시 · 시선과 표정 교차</h2>'
               '<p>실제 GLB의 고정 원근 사진입니다. 위의 실시간 조작과 별도로 눈가의 가림과 입술 경계를 관찰하세요.</p>'
               '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr));'
               'gap:14px;margin-top:14px">'+''.join(cards)+'</div></section>')
    write(page,content.replace("</main>","</main>"+gallery,1),replace=True)
