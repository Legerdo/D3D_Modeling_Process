"""전신 인계 범위는 첫 등록부터 고정한다. 조형 구조와 인계할 동작은 별개다."""
from pathlib import Path

from .base import finite, need, nonempty, read, safe, token

VERSION = 1
MODES = ("active", "preview", "study")
FPS = 24
OPTICS = "source/optics.json"


def activity():
    """공용 리그의 출발점. 체형별 목표는 준비하기 전에 기록한다."""
    return dict(hands=["middle_03_l", "middle_03_r"], hops=3, min_air_frames=5, lean_deg=25.,
                knee_deg=45., extended_deg=10., stance_mm=1.6, balance_sample_span=2,
                cushion_deg=32., lift_mm=70.)


def requested(args):
    mode = getattr(args, "handoff", None)
    reason = getattr(args, "handoff_reason", "") or ""
    if args.kind != "character" or args.rig is False:
        need(mode is None and not reason, "가동 사람형에만 --handoff를 지정하세요.")
        return None
    mode = mode or "active"
    need(mode in MODES, "인계 범위 확인")
    if mode != "active":
        nonempty(reason, "시범이나 연구로 인계하는 이유 (--handoff-reason)")
    return dict(version=VERSION, mode=mode, reason=reason.strip())


def active(plan):
    return plan.get("handoff", {}).get("mode") == "active"


def registration(manifest, plan):
    if "handoff" not in manifest and "handoff" not in plan:
        return
    initial = manifest.get("handoff")
    actual = plan.get("handoff")
    need(manifest.get("kind") == "character" and manifest.get("rig") is True and
         isinstance(initial, dict) and set(initial) == {"version", "mode", "reason"} and
         type(initial["version"]) is int and initial["version"] == VERSION and
         initial["mode"] in MODES and isinstance(initial["reason"], str) and
         isinstance(actual, dict) and set(actual) <= set(initial) | {"activity"} and
         type(actual.get("version")) is int and all(actual.get(k) == v for k, v in initial.items()),
         "최초 등록과 인계 범위가 다릅니다. 새 작업 ID에서 범위를 정하세요.")
    if not active(plan):
        nonempty(actual["reason"], "시범·연구 인계 범위의 근거")
        need("activity" not in actual, "시범·연구에 가동 전신 목표를 중복 등록했습니다.")


def durations(hello):
    from tools.geometry.strides import LENGTHS
    from tools.geometry.dynamic_pose import LAST
    token(hello, "인사 동작 이름")
    need(hello.casefold() not in {name.casefold() for name in LENGTHS}, "인사와 시험 동작의 이름 중복")
    return {k: n+1 for k, n in {hello: LAST, **LENGTHS}.items()}


def register(drive, hello):
    """이미 본과 단면이 있는 공용 리그에 등록할 일곱 클립을 만든다. 전달받은 표는 보존한다."""
    from copy import deepcopy
    from tools.geometry.strides import register as register_body
    need(not drive.get("clips"), "기존 동작표는 유지하고 역할을 직접 대조하세요.")
    table=deepcopy(drive)
    table.setdefault("fps", FPS)
    schedule=durations(hello)
    register_body(table)
    bands=next(v["bands"] for v in table["clips"] if v["name"]=="Yoga")
    table["clips"].insert(0,dict(id="Greeting",name=hello,samples=schedule[hello],
                                cycle=True,bands=bands.copy()))
    check_schedule(table,hello)
    return table


def check_activity(cfg, joints):
    need(isinstance(cfg, dict) and set(activity()) <= cfg.keys(), "전신 가동 목표 누락")
    hands = cfg["hands"]
    need(isinstance(hands, list) and len(hands) == 2 and all(isinstance(n, str) and n in joints for n in hands)
         and len(set(hands)) == 2, "실제 좌우 손끝 본이 필요합니다.")
    need(all(type(cfg[k]) is int and cfg[k] > 0 for k in ("hops", "min_air_frames", "balance_sample_span"))
         and cfg["hops"] == 3 and all(finite(cfg[k]) for k in set(activity()) - {"hands"}) and
         0 < cfg["extended_deg"] < cfg["knee_deg"] <= 150 and 0 < cfg["lean_deg"] < 90 and
         0 < cfg["stance_mm"] < cfg["lift_mm"] and 0 < cfg["cushion_deg"] < 140,
         "도약 횟수·착지·기울기·무릎·발 지지 목표를 확인하세요.")


def check_schedule(drive, hello):
    required = durations(hello)
    clips = drive.get("clips", [])
    need(isinstance(clips, list) and all(isinstance(c, dict) and isinstance(c.get("name"), str)
         for c in clips), "joints.json의 동작 목록 오류")
    by_name = {c["name"]: c for c in clips}
    need(drive.get("fps") == FPS and len(by_name) == len(clips), "24 fps와 중복 없는 저장 동작이 필요합니다.")
    for name, samples in required.items():
        row = by_name.get(name, {})
        need(row.get("samples") == samples and type(row["samples"]) is int and row.get("bands") and
             all(row.get(k, name) == name for k in ("native", "glb")),
             f"가동 전신의 {name} 저장 동작과 관절 단면 {samples}프레임이 필요합니다.")
        need(row.get("id") == name if name != hello else bool(row.get("id")), name+" 동작 ID를 확인하세요.")
    need(set(by_name["Yoga"]["bands"]) <= set(by_name[hello]["bands"]), "인사의 관절 단면 누락")
    return required


def preflight(folder, plan, locked=None):
    """일반형과 이식형 모두 실제 역할과 동작 일정을 잠근다."""
    if not active(plan):
        return []
    slot = safe(folder, OPTICS, file=True)
    if locked is not None:
        need(OPTICS in locked, "가동 전신의 광학·동작 역할을 prepare에서 잠그세요.")
    route = read(folder, OPTICS)
    nonempty(route.get("title"), "전신 검토판 제목")
    need(finite(route.get("r")) and route["r"] > 0 and len(route.get("iris", [])) == 2 and
         all(finite(x) and x > 0 for x in route["iris"]), "안구와 홍채 반경(mm)을 등록하세요.")
    need(len(route.get("palette", [])) >= 3 and isinstance(route["palette"][2], str),
         "검토 영상의 색상표를 확인하세요.")
    drive = read(folder, "joints.json")
    check_schedule(drive, route.get("clip"))
    from tools.review.movement_check import inspect_registration
    inspect_registration(drive)
    for key in ("head","neck_01"):
        axes = drive.get("joints",{}).get(key,{}).get("axes",[])
        for axis in range(3):
            need(any(len(v.get("vector",[]))==3 and abs(v["vector"][axis])>=.96
                     and len(v.get("limit",[]))==2 and v["limit"][0]<0<v["limit"][1] for v in axes),
                 f"{key}의 굽힘·기울기·좌우 회전축과 양방향 한계를 등록하세요.")
    if "integration" in plan:
        role = plan["integration"]
        need(role.get("motion") == "active" and "activity" not in plan["handoff"],
             "독립 두상은 integration에만 active와 activity를 등록하세요.")
    else:
        role = plan["handoff"]
    check_activity(role.get("activity", activity()), drive["joints"])
    gaze = plan.get("gaze", {})
    need(gaze.get("mode") == "rigid", "가동 전신은 얼굴 가동과 실제 홍채 방향을 등록하세요.")
    for side in ("L", "R"):
        name = route.get("lids", {}).get(side) if "lids" in route else (route.get("rim") or "") + side
        lid = gaze["lids"].get(name, {}).get(side, {})
        need(lid.get("blink") and lid.get("up") and lid.get("down"), side+" 눈꺼풀의 감기·상하 추종 누락")
    need(all(plan["form"]["expressions"].get(k) for k in ("smile", "open")), "미소·개구 역할 누락")
    if not route.get("brow"):
        need("integration" not in plan,"분리 두상에서 기존 눈썹 추종 역할을 유지하세요.")
        nonempty(route.get("fixed_brow_reason"), "고정 눈썹을 쓰는 이유")
    return [slot]


def modules(stage):
    files = [Path(__file__), Path(__file__).with_name("stage_inputs.py")]
    if stage == "assembly":
        from .base import ROOT
        files.append(ROOT / "scripts/active_proof.py")
        files.append(ROOT / "scripts/orbit.py")
        files.append(ROOT / "tools/review/gaze_cross.py")
        files.extend(ROOT / "tools/geometry" / (n+".py") for n in
                     ("locomotion", "dynamic_pose", "strides", "articulation", "yoga", "yoga_rig"))
    return files
