"""가동 전신의 실제 저장 클립·재생·영상과 표정 및 손 시험의 출처를 인계 직전에 대조한다."""
import re

from .base import need, read, safe, sha
from .handoff import active, durations, FPS, OPTICS

REQUIRED = {"Start.html","Showroom.html","report/motion.json","report/film.json","Motion.mp4"}
BASIC_TESTS = {"duration","floor","knees","flex","settled","bands","shape_tracks","inside",
               "folds","skin","width"}


def index(root):
    from .presentation import _allowed
    paths = {}
    for line in safe(root, "checksums.sha256", file=True).read_text("utf-8-sig").splitlines():
        digest, sep, key = line.partition("  ")
        need(sep and re.fullmatch(r"[a-f0-9]{64}",digest) and _allowed(key)
             and key.lower() not in {k.lower() for k in paths}, "전신 검토 목록 오류 "+key)
        need(sha(safe(root,key,file=True)) == digest, "인계할 검토 자료 변경 "+key)
        paths[key] = digest
    need(REQUIRED <= paths.keys(), "전신 검토판·영상 미완료 · "+", ".join(sorted(REQUIRED-paths.keys())))
    return paths


def motion_checks(report, scope, native, asset, hello, *, split=False):
    from .active_proof import compare
    need(report.get("asset")==asset and report.get("native")==native and report.get("fps")==FPS and
         report.get("conform") is True and report.get("quick") is False, "같은 인계본의 전신 정밀 검사가 필요합니다.")
    stored = report.get("stored", {})
    required = compare(stored.get("native",{}), stored.get("glb",{}), hello)
    need(stored.get("schedule")==required and required==scope, "인계할 일곱 저장 동작의 주기가 다릅니다.")
    player = report["playback"]
    need(player["asset"] == asset, "재생한 GLB가 다릅니다.")
    for label, count in required.items():
        row = report["movements"].get(label,{})
        samples = row.get("frames",[])
        need(len(samples)==count and all(r["frame"]==i+1 for i,r in enumerate(samples)),
             label+" 동작 자세·순서 누락")
        status = row["tests"]
        need(BASIC_TESTS<=status.keys() and all(x is True for x in status.values()) and
             row["comparison"]=="vertices" and 0 <= row["max_joint_mm"] < .12 and
             0 <= row["max_mesh_mm"] < .3 and row["shape_tracks"]["frames"]==count and
             row["shape_tracks"]["passed"] is True and
             sum(bool(r["sample"]) for r in samples)==row["checkpoints"]>=3,
             label+" 편집본과 실제 교환본의 관절·스킨·변형 검사가 필요합니다.")
        if split:
            need(status.get("neck_join") and row["neck_join"]["passed"], label+" 목 접합 확인이 필요합니다.")
        if label in (hello,"Yoga"):
            perf = row["performance"]
            need(status["performance"] and perf["passed"], label+" 가동 목표 누락")
            samples = perf["hops"] if label==hello else list(perf["stretch"].values())
            need(len(samples)==(3 if label==hello else 2) and all(v["passed"]for v in samples),
                 label+" 도약·좌우 신전 누락")
        rendered = player["samples"].get(label,{})
        need(rendered.get("frames") == count and 1 <= rendered.get("frame",0) <= count
             and rendered.get("delta",0)>1.e-5, label+" 실제 검토판의 동작 확인 누락")
    return required


def film_checks(meta, asset, digest, size):
    from tools.review.film import check_sequence, ACTIVE
    need(meta.get("hash")==meta.get("asset")==asset and meta.get("video")==digest and
         meta.get("size")==size and size>0, "인계할 GLB와 검토 영상 지문이 다릅니다.")
    need(meta.get("count")==sum(v[2]for v in ACTIVE) and meta["fps"]==FPS and
         meta["duration"]==meta["count"]/FPS and meta.get("audio") is False,
         "40초 전신 영상의 시간·프레임·무음 확인이 필요합니다.")
    check_sequence(meta["chapters"],meta["count"])


def verify(folder, *, review=None, trial=False):
    """촬영과 평가가 끝난 자료만 읽는다. 임시 시험은 현재 모델 포인터가 없어도 가능하다."""
    from .appearance.glb import GLB
    from .active_proof import exchange
    from tools.review.hand_port import POSES, GRIPS
    from tools.review.turns import FOCUS, plan as turn_plan
    from tools.review.standard_motion import describe

    p = read(folder, "plan.json")
    split = "integration" in p
    need(active(p) or trial and p.get("integration",{}).get("motion")=="active",
         "가동 전신의 인계 범위가 아닙니다.")
    review = safe(folder,"Review") if review is None else review
    files = index(review)
    delivery = read(folder,"delivery.json")
    source = safe(folder, delivery["exchange"])
    clip = read(folder,OPTICS)["clip"]
    native = safe(folder,p["name"]+".blend",file=True)
    asset = safe(folder,p["name"]+".glb",file=True)
    a,b = delivery["files"][asset.name],delivery["files"][native.name]
    need(a==sha(asset)==sha(safe(source,"asset.glb",file=True)) and b==sha(native)==
         sha(safe(source.parent,"candidate.blend",file=True)), "인계한 편집본·교환본이 승인 시료와 다릅니다.")
    g = GLB(asset)
    actual = exchange(g,clip)
    report = read(review,"report/motion.json")
    schedule = durations(clip)
    motion_checks(report,schedule,b,a,clip,split=split)
    need(actual==report["stored"]["glb"], "실제 교환본의 본 채널이 동작 검증과 다릅니다.")
    if active(p):
        sealed = read(source,"exchange.json").get("stored",{})
        origin = read(source,"reopen.json")
        need(sealed.get("asset")==a and sealed.get("native")==b==origin.get("native") and
             sealed.get("actions")==actual and sealed.get("schedule")==schedule and
             origin.get("actions")==report["stored"]["native"], "조립 승인 당시 저장 동작 근거 불일치")
    played = report["playback"]
    need(played["room"]==files["Showroom.html"], "전신을 재생한 화면과 인계 화면이 다릅니다.")
    programs = report.get("morph_programs",{})
    count = sum(bool(parts[0].targets) for parts in g.parts.values())
    need(programs.get("asset")==a and programs.get("passed") and
         programs["seen"]==programs["parts"]==count and not programs["missing"] and not programs["errors"],
         "실제 그리기 모프 검사 누락")
    face=report.get("face_sweep",{})
    need(face.get("asset")==a and face.get("yaw_count")==361 and face.get("step")==.5 and
         {"neutral","open","smile"}<=face.get("poses",{}).keys(), "정지 표정의 얼굴 회전 검사 누락")
    need(report["greeting_eyes"]["clip"]==clip and report["greeting_eyes"]["asset"]==a and
         all(len(report["greeting_eyes"]["eyes"][s]["samples"])==schedule[clip]for s in ("L","R")),
         "인사 중 시선 검사 누락")
    turns = {k:len(v)*8 for k,v in turn_plan(report).items()}
    need(all(report["turns"].get(k)==v and "images/"+k+".webp" in files for k,v in turns.items())
         and report["turns"].get("focus")==sum(map(len,FOCUS)) and "images/focus.webp" in files,
         "전신 회전표·확대판 누락")
    if split:
        need({"report/footwear.html","report/surface.html"}<=files.keys() and
             report["wardrobe"]["asset"]==report["surface_field"]["asset"]==a and
             all(report["wardrobe"]["results"][k]["passed"] for k in schedule),
             "분리형의 접지·착장·표면 검사 누락")
    hands = report["hands"]
    info = describe(asset,p,read(folder,"appearance.json"),projected=g)
    need(hands["asset"]==a and info, "손과 전신의 발행 파일이 다릅니다.")
    if info["supports_hands"]:
        keys={s+"_"+k for k in (*POSES,*GRIPS) for s in "lr"}
        need(hands["mode"]=="preview" and played["tabs"]==["handTab","gripTab"] and
             not hands["held"] and set(hands["poses"])==keys and hands["samples"]==25*len(keys)
             and all(v["samples"]==25 for v in hands["poses"].values()), "양손과 파지 시범 누락 또는 보류")
    else:
        need(hands["mode"]=="unavailable" and hands["reason"],"손을 측정하지 않은 이유 누락")
    film_checks(read(review,"report/film.json"),a,files["Motion.mp4"],(review/"Motion.mp4").stat().st_size)
    return dict(job=folder.name,asset=a,native=b,clips=schedule,frames=sum(schedule.values()),
                hands=hands.get("samples"),tabs=played["tabs"],morph_parts=count,
                angle_count=face["yaw_count"],film=files["Motion.mp4"],room=played["room"])
