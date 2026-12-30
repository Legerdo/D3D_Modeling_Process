"""원화 등록, Blender 카메라, 뷰어의 서로 다른 투영을 구분해 검증한다."""
from collections import defaultdict
import math

from ..base import need, read

ORTHO = "orthographic"
PERSP = "perspective"


def registration(plan):
    """실제 촬영 정보를 알 수 없는 그림은 가정임을 남긴다. 임의 보정은 하지 않는다."""
    groups = defaultdict(list)
    rows = {}
    notes = []
    for view in plan["views"]:
        name, cam = view["id"], view["camera"]
        distance = cam["distance_m"]
        mode = ORTHO if distance is None else PERSP
        declared = cam.get("projection")
        need(declared is None or declared == mode, name + " 투영과 등록 거리의 충돌")
        basis = cam.get("basis", "")
        need(isinstance(basis, str), name + "의 원화 투영 근거를 글로 적으세요.")
        if declared is not None:
            need(basis.strip(), name + "의 명시한 투영에 대한 근거가 필요합니다.")
        span = cam["span_m"]
        # 실제 카메라와 같은 축. 원근 배율은 목표가 있는 한 평면에만 적용한다.
        dist = 6. * span if distance is None else distance
        height = cam["target_m"][2] + dist * math.sin(math.radians(cam["elevation"]))
        rows[name] = dict(mode=mode, basis=basis.strip() or "추정", span_m=span, distance_m=dist,
                          height_m=height, density=max(view["crop"][2:]) / span,
                          pitch=cam["elevation"], yaw=cam["yaw"])
        if cam["elevation"] == 0:
            group = (view["image"], view.get("level","look"), view.get("pose","rest"))
            groups[group].append(name)
    limit = plan["limits"]["front_size"]
    checks = []
    for key, ids in groups.items():
        points = [rows[i] for i in ids]
        modes = sorted({r["mode"] for r in points})
        values = [r["density"] for r in points]
        heights = [r["height_m"] for r in points]
        spread = max(values) / min(values) - 1.
        deviation = max(heights) - min(heights)
        fraction = deviation / min(r["span_m"] for r in points)
        conflict = len(modes) != 1 or max(spread, fraction) > limit + 1.e-9
        checks.append(dict(source=key[0], level=key[1], pose=key[2], views=ids, modes=modes,
                           spread=spread, height_range_m=deviation, conflict=conflict))
        if conflict:
            notes.append(" / ".join(ids))
    reason = plan.get("projection_note", "")
    need(isinstance(reason,str), "투영 차이의 근거가 잘못되었습니다.")
    return dict(version=1, primary=plan["primary"], views=rows, horizontal=checks,
                conflicts=notes, limit=limit, reason=reason.strip())


def close(a, b):
    return math.isfinite(a) and math.isclose(a, b, rel_tol=2.e-6, abs_tol=2.e-6)


def validate_lock(plan, cameras, reg):
    need(reg == registration(plan), "등록 투영과 대조 기준이 다릅니다.")
    need(not reg["conflicts"] or reg["reason"], "투영·배율·높이 차이의 원인과 채택 구도를 projection_note에 기록하세요.")
    need(set(cameras["views"]) == set(reg["views"]), "투영 대장과 등록 구도가 다릅니다.")
    for v in plan["views"]:
        name, cam = v["id"], v["camera"]
        shot = cameras["views"][name]
        entry = reg["views"][name]
        ortho = entry["mode"] == ORTHO
        need(shot["projection"] == ("ORTHO" if ortho else "PERSP"), name + " 카메라 투영이 다릅니다.")
        need(shot["sensor"] == [36., 36., "AUTO"] and shot["shift"] == [0., 0.] and shot["locked"]
             and shot["pixel_aspect"] == [1., 1.] and shot["factor"] == 100 and not shot["border"]
             and shot["resolution"] == list(v["crop"][2:]), name + " 센서·화면비·촬영 범위·잠금 불일치")
        need(close(shot["span"], entry["span_m"]), name + " 긴 변 배율이 다릅니다.")
        if not ortho:
            need(close(shot["lens"], 36. * entry["distance_m"] / entry["span_m"]), name + " 원근 렌즈 오류")
        # 각 열은 카메라의 오른쪽, 위, 뒤 축이다. 거리와 방위가 같아도 롤이 다를 수 있다.
        a, b = math.radians(entry["yaw"]), math.radians(entry["pitch"])
        sa, ca, sb, cb = math.sin(a), math.cos(a), math.sin(b), math.cos(b)
        axes = ((ca, -sa*sb, sa*cb), (sa, ca*sb, -ca*cb), (0., cb, sb))
        matrix = shot["matrix"]
        need(len(matrix) == 4 and all(len(row) == 4 for row in matrix)
             and matrix[3] == [0.,0.,0.,1.], name+" 카메라 행렬 형식 오류")
        for j, row in enumerate(axes):
            expected = cam["target_m"][j] + entry["distance_m"] * row[2]
            need(all(close(matrix[j][i], row[i]) for i in range(3)) and close(matrix[j][3], expected),
                 name + " 카메라 중심·높이·방향·회전이 다릅니다.")


def matrix(projection, distance, span, vfov):
    """열 우선 4×4 투영의 w 나눗셈, 중심과 종횡 배율을 검증한다."""
    ortho = distance is None
    need(len(projection) == 16 and all(math.isfinite(q) for q in projection), "투영 행렬 누락")
    need(all(abs(projection[i]) < 1.e-6 for i in (1,2,3,4,6,7,8,9,12,13)),
         "촬영면이 기울거나 중심이 이동했습니다.")
    need(close(projection[11], 0. if ortho else -1.) and close(projection[15], 1. if ortho else 0.),
         "실제 직교·원근 투영이 등록과 다릅니다.")
    need(span > 0 and (ortho or (distance > 0 and 0 < vfov < 180)), "거리·화각·크기 오류")
    focal = 2. / span if ortho else 1. / math.tan(math.radians(vfov) * .5)
    need(all(math.isclose(projection[i],focal,rel_tol=1.e-5) for i in (0,5)), "실제 투영 배율 변경")


def appearance(folder):
    """기본·보조 사진은 목적을 구분하고, 얼굴 표정 간 중심과 배율을 고정한다."""
    frames = read(folder, "views.json")["shots"]
    counts = dict(orthographic=0, perspective=0, worn_perspective=0)
    fixed = {}
    for f in frames:
        secondary = f["category"] == "gaze" or (f["category"] == "extra" and f["id"].startswith("persp_"))
        need((f["distance_m"] is not None) == secondary, f["id"] + " 조형과 원근 보조 촬영이 섞였습니다.")
        matrix(f["projection"],f["distance_m"],f["span_m"],f["vfov"])
        counts[PERSP if secondary else ORTHO] += 1
        if f["category"] in ("face", "oral", "orbit"):
            group = "orbit" if f["category"] == "orbit" else "face"
            current = [*f["center"], f["span_m"]]
            need(fixed.setdefault(group,current) == current, "같은 회전에서 배율·중심이 달라졌습니다.")
    path = folder / "worn_gaze.json"
    if path.is_file():
        for shot in read(folder, path.name)["frames"]:
            p = shot["projection"]
            need(len(p) == 16 and close(p[11],-1.) and close(p[15],0.), "착장 시선 보조 촬영이 원근이 아닙니다.")
            counts["worn_perspective"] += 1
    return counts


def workspace(plan, lock, stage):
    from ..base import sha
    record = read(stage, "measurements.json")["viewport"]
    name = lock["cameras"]["views"][plan["primary"]]["name"]
    mode = "ORTHO" if lock["projection"]["views"][plan["primary"]]["mode"] == ORTHO else "CAMERA"
    need(record["camera"] == name and record["mode"] == mode and record["screens"]
         and all(modes and set(modes) == {mode} for modes in record["screens"].values()),
         "작업 탭과 대표 카메라의 투영 기록 불일치")
    need(record["blend"] == sha(stage/"candidate.blend"), "편집 탭 검사 후 Blender 파일이 바뀌었습니다.")
    return record


def report(arg, details=False):
    from ..base import job, sha, safe, verify_hashes
    from ..workflow import locked, newest
    folder = job(arg)
    plan, lock = locked(folder)
    reg = registration(plan)
    validate_lock(plan,lock["cameras"],reg)
    found = newest(folder,"assembly")
    views = lock["cameras"]["views"]
    info = dict(passed=True, job=folder.name, primary=reg["primary"],
                reference=dict(orthographic=sum(v["projection"]=="ORTHO" for v in views.values()),
                               perspective=sum(v["projection"]=="PERSP" for v in views.values())),
                horizontal=reg["horizontal"], conflicts=reg["conflicts"], reason=reg["reason"])
    if details:
        info["views"] = {key: dict(row, sensor=views[key]["sensor"], lens_mm=views[key]["lens"],
                                  lens_active=row["mode"] == PERSP) for key,row in reg["views"].items()}
    info["viewport"] = "저장 탭 기록 없음"
    if found is not None:
        capture = read(found,"capture.json")
        need(capture["lock"] == sha(folder/"review_lock.json"),"현재 촬영과 잠금 불일치")
        verify_hashes(found,capture["files"])
        if lock.get("projection"):
            info["viewport"] = workspace(plan,lock,found)
        frames = safe(found,"appearance")
        if plan.get("appearance"):
            info["appearance"] = appearance(frames)
        if (folder/"delivery.json").is_file():
            meta = read(folder,"delivery.json")
            name = plan["name"]
            for file,origin in ((name+".blend",found/"candidate.blend"),(name+".glb",found/"exchange/asset.glb")):
                need(sha(safe(folder,file,file=True)) == meta["files"][file] == sha(origin),
                     "투영 검사를 거친 파일과 인계본이 다릅니다.")
            info["asset"] = meta["files"][name+".glb"]
    return info
