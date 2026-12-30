"""검토용 조립 차수 및 읽기 전용 인계본 분석. 이미 저장한 결과는 재촬영하지 않는다."""

from pathlib import Path
import json
import os
import subprocess
from time import perf_counter

from ..base import ROOT, need, safe, read, sha, write, hashes, verify_hashes, next_folder, digest, load
from ..environment import blender
from ..plan import validate as validate_plan, parts
from . import contract, motion, sections, views
from .glb import GLB

KEYS = (
    "environment.json",
    "asset.json",
    "views.json",
    "validator.json",
    "probe.json",
    "placement.json",
    "normals.json",
    "split.json",
    "seams.json",
    "mapping.npz",
    "sections.json",
    "motion.json",
    "timing.json",
    "result.json",
    "report.html",
)


def settings(folder, plan, native, glb, cfg, diagnostic=False):
    joint = read(folder, "joints.json") if plan["rig"] else {}
    cloth = read(folder, "clothing.json") if plan["wardrobe"] else {}
    contract.validate(cfg, plan, joint)
    contract.contact_poses(cfg, cloth)
    if contract.shape.active(cfg):
        from ..bases.library import SELECTED

        key = read(folder, SELECTED)["part"]
        extras = glb.nodes[glb.parts[key][0].node].get("extras", {})
        need(
            extras.get("d3d_shape") == extras.get("d3d_fitted") == digest([cfg["style"], cfg["fit"]]),
            "잠근 체형 미적용 · shape.attach를 사용하세요.",
        )
    need(set(glb.parts) == set(parts(plan)), "GLB 실제 표시 부품 ID 불일치")
    area = contract.selection(plan, cfg)[1]
    anatomical = [k for k, v in parts(plan).items() if v["group"] == "Anatomy"]

    def size(k):
        return sum(len(x.xyz) for x in glb.parts[k])

    # 표면 주체는 명시한 대상, 소체 그룹, 머리의 최대 메시 순으로 고른다.
    principal = sorted(area or glb.parts, key=lambda name: (size(name), name), reverse=True)[:1]
    normal = cfg["face_parts"] or anatomical or principal
    extra = {}
    if "form" in plan:
        from ..form.states import face_guard
        from ..form.attachments import actions
        extra["form"] = plan["form"]
        guard = face_guard(folder, plan)
        if guard:
            extra["auto_face"] = guard
        normal = sorted(set(normal) | {name for name, items in glb.parts.items()
                                       if actions(plan, name, items[0].targets)})
    tracked = set(normal)
    if "form" in plan:
        form = plan["form"]
        if "refinement" in form:
            from ..form.movement import head_sites
            tracked.update(r["part"] for r in form["refinement"]["regions"])
            if not diagnostic:
                extra["head_sites"] = head_sites(folder, plan)
                if extra["head_sites"]:
                    tracked.add(extra["head_sites"]["part"])
        tracked.update(r["part"] for r in form["protected"] + form["bands"])
        tracked.update(r[end]["part"] for r in form["closures"] for end in ("upper", "lower"))
        tracked.update(form["body"]["weights"])
        if "auto_face" in extra:
            tracked.add(extra["auto_face"]["part"])
        tracked.update(name for mapping in form["expressions"].values() for name in mapping)
        if not diagnostic:
            tracked.update(read(native.parent, "measurements.json")["form"].values())
    from ..gaze.contract import active, required
    if active(plan):
        from tools.review import gaze_cross
        extra["gaze"] = plan["gaze"]
        extra["gaze_cross"] = gaze_cross.settings(glb, plan, contract.selection(plan, cfg)[0])
        tracked.update(required(plan["gaze"]))
        face_controls = extra["gaze_cross"]["face"]
        if face_controls:
            tracked.update(v["part"] for v in face_controls["brows"].values())
        normal = sorted(set(normal) | set(plan["gaze"]["lids"]))
    for seam in cfg["seams"]:
        tracked.update([seam["a"]["part"], seam["b"]["part"]])
    for contact in cfg["contacts"]:
        tracked.update(contact["parts"])
    tracked.update(s["mesh"] for s in cloth.get("seams", []))
    for pose in [*cfg["poses"], *cloth.get("poses", [])]:
        for item in pose.get("morphs", []):
            tracked.add(item.get("mesh", item.get("part")))
        for r in pose.get("rotations", []):
            tracked.update(joint.get("joints", {}).get(r["bone"], {}).get("witness", []))
    allowed = {tuple(sorted([a["a"], a["b"]])) for a in cloth.get("allowed_contacts", [])}
    limited = allowed - {tuple(sorted(c["parts"])) for c in cfg["contacts"]}
    need(diagnostic or not limited, "허용 접촉 부품쌍에 외관 검사 영역이 없습니다.")
    return dict(
        native=sha(native),
        asset=glb.sha,
        config=cfg,
        cloth=cloth,
        joints=joint,
        normal_parts=normal,
        tracked=sorted(tracked),
        unbounded_exceptions=sorted([list(p) for p in limited]),
        **extra,
    )


def probe(native, glb, out, params):
    write(out / "probe.json", params)
    exe = blender()
    need(exe, "접합 확인용 Blender가 필요합니다.")
    argv = [
        exe,
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "6",
        "--python-exit-code",
        "2",
        "-P",
        str(safe(ROOT, "scripts/appearance/probe.py", file=True)),
        "--",
        str(native),
        str(glb.path),
        str(out),
    ]
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP")}
    with (out / "probe.log").open("xb") as stream:
        rc = subprocess.run(argv, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, env=env, timeout=900)
    need(
        rc.returncode == 0,
        "표면·접합 검사 실패 "
        + str(out / "probe.log")
        + "\n"
        + (out / "probe.log").read_text("utf8", "replace")[-1150:],
    )


def result(out, asset, params, view, validation, glb=None):
    mapping = read(out, "split.json")
    normals = read(out, "normals.json")
    checks = read(out, "seams.json")
    world = read(out, "placement.json")
    targets = params["tracked"]
    flags = []

    def mark(topic, state, reason):
        flags.append(dict(topic=topic, status=state, reason=reason))

    need(set(mapping) == set(normals) == set(checks) == {"native", "glb"}, "편집본 또는 GLB 기록 누락")
    extra = {}
    if "form" in params:
        from ..form.states import evaluate
        form = evaluate(out, glb, params, view)
        extra["form"] = form
        if form["mode"] == "hidden":
            mark("body", "review", "착장 상태에서 가림만 해제했습니다. 독립 소체는 미확인입니다.")
        for entry in form["keys"]:
            if not entry["effective"]:
                mark(entry["part"] + "/" + entry["key"], "review", "전환 키가 이 부품의 좌표에 영향을 주지 않습니다.")
        if not form["passed"]:
            msg = "입술 접촉·개구, 소체 보호점 또는 지지점 불일치"
            if "refinement" in form and not form["refinement"]["passed"]:
                msg = "기준 피벗 또는 동작별 영역 이동이 등록 범위를 벗어났습니다."
            mark("form", "fail", msg)
    if "gaze" in params:
        from ..gaze.evidence import summarize
        gaze = summarize(out, asset["sha256"], params["gaze"], view)
        from tools.review import gaze_cross, gaze_shots
        combined = read(out, "gaze.json")["combined"]
        gaze_cross.validate(combined, asset["sha256"], params["gaze"], params["gaze_cross"])
        count = gaze_shots.validate(out, glb, params["gaze"], params["gaze_cross"], view)
        gaze["combined"] = dict(samples=len(combined["rows"]), worn_photos=count,
                                nearby=combined["nearby"], missing=combined["missing"],
                                blink_steps=combined["blink_steps"], passed=combined["passed"],
                                lip_pairs=combined["lip_pairs"], limited_presets=combined["limited_presets"])
        if combined["oral"] is not None:
            surface = combined["oral"]
            gaze["combined"]["oral"] = dict(samples=len(surface["rows"]),cuts=surface["cuts"],
                                            manual=surface["manual"],passed=surface["passed"])
        extra["gaze"] = gaze
        for category, messages in [("fail", gaze["failures"] + combined["failures"]),
                                   ("review", gaze["review"] + combined["review"])]:
            for message in messages:
                mark("gaze", category, message)
    if not asset["passed"]:
        mark("intent", "fail", "접지·재질 의도 불일치")
    if validation["issues"]["numErrors"]:
        mark("validator", "fail", "형식 오류")
    if validation["issues"]["numWarnings"]:
        mark("validator", "review", "경고 내용과 사용처 영향 확인")
    for warning in asset["warnings"] + view["warnings"]:
        mark("renderer", "review", warning)
    for part in params["unbounded_exceptions"]:
        mark("contact", "unverified", " / ".join(part) + " 기존 접촉 제외 범위")
    for shot in view["shots"]:
        if shot["empty"]:
            mark(shot["id"], "fail", "단색 또는 빈 화면")
        elif shot["category"] == "orbit" and shot["edge"]:
            mark(shot["id"], "review", "화면 가장자리 확인")
    for label, state in read(out, "motion.json").items():
        if not state["matched"]:
            mark(label, "unverified", "렌더러의 재생과 GLB 표본 차이 확인")
        if state.get("crop"):
            mark(label, "fail" if view.get("framing", {}) and view["framing"].get("samples") else "review",
                 "촬영 범위 이탈 " + ", ".join(state["crop"]))
    conf = params["config"]
    frame_plan = contract.pose_frames(conf)
    for mode in ("native", "glb"):
        need(set(world[mode]) == set(asset["parts"]), "위치 검사 부품 누락")
        for part, info in world[mode].items():
            if info["max_error_mm"] > 0.05:
                mark(
                    mode + "/" + part,
                    "fail",
                    f"기준 자세 위치·배율 차이 {info['axis']}축 {info['max_error_mm']:.4g} mm",
                )
        need(sorted(mapping[mode]) == targets, "정점 대응 목록 누락")
        need(set(normals[mode]) == set(params["normal_parts"]), "법선 구역 누락")
        samples = checks[mode]["samples"]
        need(samples and samples[0]["id"] == "rest", "중립 접합 결과 누락")
        expected = ["rest"] + [
            "clothing/" + p["id"]
            for p in params["cloth"].get("poses", [])
            if p.get("rotations") or p.get("morphs")
        ]
        expected.extend(p["id"] + "/" + str(i) for p in conf["poses"] for i in range(len(p["samples"])))
        need([s["id"] for s in samples] == expected, "접합 자세 순서나 범위가 다릅니다.")
        need({s["id"] for s in samples if "photo" in s} == set(frame_plan), "복합 자세 촬영 누락")
        need(
            len(checks[mode]["rings"]) == len(params["cloth"].get("seams", [])) + 2 * len(conf["seams"]),
            "연결부 검사 수 불일치",
        )
        for s in checks[mode]["rings"]:
            if not s["passed"] or not s["edges"] or s["missing"]:
                mark(mode + "/" + s["id"], "fail", "연결 변 누락")
        for pose in conf["poses"]:
            subset = [s for s in samples if s["id"].startswith(pose["id"] + "/")]
            need([s["mix"] for s in subset] == pose["samples"], "중간·복귀 표본 누락")
            if max(s["motion_mm"] for s in subset) < 1.0e-4:
                mark(mode + "/" + pose["id"], "fail", "동작 표면 변위 없음")
        for idx, s in enumerate(samples):
            if "photo" in s:
                photo = s["photo"]
                path = safe(out, "poses/" + photo["file"], file=True)
                need(
                    photo["file"] == mode + "_" + s["id"].replace("/", "_") + ".png"
                    and sha(path) == photo["sha256"],
                    "동작 사진 불일치",
                )
                if mode == "glb":
                    ref = checks["native"]["samples"][idx]["photo"]
                    need(
                        all(photo[field] == ref[field] for field in ("camera", "parts")),
                        "두 형식의 가동 구도 불일치",
                    )
                if views.check_pixels(path, 512)["empty"]:
                    mark(mode + "/" + s["id"], "fail", "복합 자세 빈 화면")
            if mode == "glb" and s["paired_mm"] > 0.05:
                mark(
                    s["id"],
                    "review",
                    "두 형식의 동작 표본점 편차 확인 " + str(round(s["paired_mm"], 5)) + " mm",
                )
            need(len(s["checks"]) == 2 * len(conf["seams"]) + len(conf["contacts"]), "접합 검사 쌍 누락")
            if "form" in params:
                for rule in conf["contacts"]:
                    actual = [c for c in s["checks"] if c["id"] == rule["id"]]
                    expected_touch = [r for r in rule.get("reach", []) if s["id"] in r["at"]]
                    need(len(actual) == 1 and len(actual[0].get("reach", [])) == len(expected_touch),
                         "접촉 거리 기록 누락")
                    for target, record in zip(expected_touch, actual[0].get("reach", []), strict=True):
                        need(record["id"] == target["id"] and len(record["gaps_mm"]) == len(target["points"]),
                             "접촉 표본 변경")
                        if "purpose" in target:
                            need(record.get("purpose") == target["purpose"]
                                 and len(record.get("nearest_mm", ())) == len(target["points"])
                                 and all(0 <= lo <= hi for lo, hi in zip(record["nearest_mm"], record["gaps_mm"], strict=True)),
                                 "접촉 의미 또는 분할점의 최소 이격 불일치")
                            if min(record["nearest_mm"]) < target["min_mm"] - 1.e-5:
                                mark(mode + "/" + s["id"] + "/" + target["id"], "fail", "최소 이격 부족")
                        if not all(target["min_mm"] - 1e-5 <= gap <= target["max_mm"] + 1e-5
                                   for gap in record["gaps_mm"]):
                            mark(mode + "/" + s["id"] + "/" + target["id"], "fail", "접촉·이탈 거리 이탈")
            if "refinement" in params.get("form", {}):
                from ..form.movement import verify_rings
                verify_rings(s.get("shape"), params["form"]["bands"])
            if not s["passed"] or s["split_mm"] > 0.05:
                mark(mode + "/" + s["id"], "fail", "접촉·벌어짐·복귀 또는 분할본 위치 이탈")
        for part, rows in normals[mode].items():
            need("neutral" in rows, "중립 법선 누락")
            for key, row in rows.items():
                if row["position_max_mm"] > 0.05 or row["split_mm"] > 0.05:
                    mark(mode + "/" + part + "/" + key, "fail", "표정 전달 위치 불일치")
                if mode == "native" and (row["discontinuity"]["max_deg"] or 0) > 0.001:
                    mark(
                        part + "/" + key,
                        "review",
                        "기준 자세에서 이어진 분할 정점의 방향 변화. 화면과 원본 대조",
                    )
    sec = read(out, "sections.json")
    for name, r in [*sec["slices"].items(), ("cheek", sec["face"])]:
        if r.get("unavailable"):
            mark(name, "unverified", r["unavailable"])
    if conf["target_viewer"]:
        mark("user_viewer", "review", "지정 뷰어의 실제 재생 증거 확인")

    def scope(tested):
        return "sampled" if tested else "not_requested"

    coverage = dict(
        wardrobe=({"morph": "three", "same": "paired", "hidden": "hidden", "single": "single"}[
            extra["form"]["mode"]] if "form" in extra else "paired" if len(view["states"]) == 2 else "single"),
        grounding=scope(conf["grounding"]),
        material_intent=scope(conf["materials"]),
        manual_poses=scope(conf["poses"]),
        contacts=scope(conf["contacts"]),
        boundaries=scope(conf["seams"] or params["cloth"].get("seams")),
        cross_sections=scope(conf["slices"]),
        facial_depth=scope(conf["cheek"]),
        clips="sampled" if any(q["category"] == "motion" for q in view["shots"]) else "absent",
        target_viewer="proof_required" if conf["target_viewer"] else "not_designated",
    )
    return dict(
        version=1,
        asset=asset["sha256"],
        environment=view["environment"],
        scope=coverage,
        status="hold" if any(x["status"] in ("fail", "unverified") for x in flags) else "observed",
        passed=not any(x["status"] in ("fail", "unverified") for x in flags),
        flags=flags,
        orbit=sum(s["category"] == "orbit" for s in view["shots"]),
        face=any(s["category"] == "face" for s in view["shots"]),
        expressions=any(s["category"] == "expression" for s in view["shots"]),
        shots=len(view["shots"]),
        normal_parts=params["normal_parts"],
        tracked=len(targets),
        coverage="기록된 표본 한정 · 외관은 직접 확인",
        target_viewer=conf["target_viewer"],
        **extra,
    )


def run(folder, plan, native, asset, stage, cfg, diagnostic=False, framing=None):
    from .display import report

    out = safe(stage, "appearance")
    out.mkdir()
    t0 = perf_counter()
    glb = GLB(asset)
    params = settings(folder, plan, native, glb, cfg, diagnostic)
    meta = glb.report(cfg)
    write(out / "asset.json", meta)
    write(out / "sections.json", sections.measure(glb, cfg))
    t1 = perf_counter()
    probe(native, glb, out, params)
    t2 = perf_counter()
    if framing is None:
        framing = motion.framing(plan,cfg,meta,glb)
    view = views.capture(out, plan, cfg, meta, glb, framing)
    t3 = perf_counter()
    views.validate(out, plan, cfg, meta, glb, read(out, "environment.json"), view, framing)
    write(out / "motion.json", motion.measure(glb, meta, view))
    if "gaze" in params:
        from tools.review import gaze_shots
        gaze_shots.capture(out, glb, params["gaze"], params["gaze_cross"], meta, view)
    need(sha(native) == params["native"] and sha(asset) == params["asset"], "검토 중 입력 변경")
    r = result(out, meta, params, view, read(out, "validator.json"), glb)
    if "gaze" in params:
        from ..gaze.viewer import generate
        generate(glb, plan, cfg, out / "gaze.html", mapping=out / "mapping.npz")
        gaze_shots.append_gallery(out, glb, params["gaze"], params["gaze_cross"])
    write(out / "result.json", r)
    t4 = perf_counter()
    write(
        out / "timing.json",
        dict(
            unit="seconds",
            data=t1 - t0,
            probe=t2 - t1,
            capture=t3 - t2,
            playback_and_check=t4 - t3,
            total=t4 - t0,
        ),
    )
    report(out, r)
    return r


def files(stage):
    out = safe(stage, "appearance")
    required = [safe(out, f, file=True) for f in KEYS]
    if "gaze" in read(out, "probe.json"):
        from tools.review import gaze_shots
        required.extend(safe(out, k, file=True) for k in ("gaze.json", "gaze.html"))
        required.extend(gaze_shots.files(out))
    shots = read(out, "views.json")["shots"]
    required.extend(safe(out, "images/" + s["id"] + ".png", file=True) for s in shots)
    for mode in read(out, "seams.json").values():
        required.extend(
            safe(out, "poses/" + s["photo"]["file"], file=True) for s in mode["samples"] if "photo" in s
        )
    return required


def assess(folder, plan, stage):
    out = safe(stage, "appearance")
    cfg = read(folder, contract.FILE)
    native = safe(stage, "candidate.blend", file=True)
    glb = GLB(safe(stage, "exchange/asset.glb", file=True))
    params = settings(folder, plan, native, glb, cfg)
    saved = read(out, "probe.json")
    if params != saved and "handoff" not in plan and "gaze_cross" in params:
        # 구형 검사 지문은 실제 원형 표본을 보존한 채, 검증한 인덱스 최적화 직전 버전만 읽는다.
        from ..form.provenance import previous_tools
        key = "tools/review/gaze_cross.py"
        cross = params["gaze_cross"]
        before = previous_tools({key:cross["tools"]["gaze_cross.py"]}, "delivery")
        if before is not None:
            params = dict(params,gaze_cross=dict(cross,tools={**cross["tools"],"gaze_cross.py":before[key]}))
    need(params == saved, "외관 설정·원본 불일치")
    meta = glb.report(cfg)
    need(meta == read(out, "asset.json"), "GLB 데이터 재판정 불일치")
    env = read(out, "environment.json")
    seen = read(out, "views.json")
    views.validate(out, plan, cfg, meta, glb, env, seen, motion.framing(plan,cfg,meta,glb))
    need(motion.measure(glb, meta, seen) == read(out, "motion.json"), "재생 기록 변경")
    need(sections.measure(glb, cfg) == read(out, "sections.json"), "얼굴·전신 단면 재판정 불일치")
    r = result(out, meta, params, seen, read(out, "validator.json"), glb)
    need(r == read(out, "result.json"), "외관 검사 종합 결과 변경")
    return r


def delivery(folder, plan, stage, meta, lock):
    from ..bases.library import SELECTED
    from ..workflow import newest

    need(
        meta["exchange"] == (stage / "exchange").relative_to(folder).as_posix()
        and meta["scope"] == lock["coverage"],
        "다른 조립 차수 또는 검증 범위",
    )
    for delivered, source in ((".blend", "candidate.blend"), (".glb", "exchange/asset.glb")):
        need(
            sha(safe(folder, plan["name"] + delivered, file=True)) == sha(safe(stage, source, file=True)),
            "심사한 파일과 인계본이 다릅니다. " + delivered,
        )
    mandatory = files(stage) + [
        folder / contract.FILE,
        stage / "inspection.html",
        stage / "audit.json",
        stage / "audit.lock.json",
        stage / "capture.json",
        stage / "review.json",
        stage / "measured.json",
    ]
    proof = read(stage, "audit.json").get("target_proof", {})
    mandatory.extend(safe(stage, "target/" + k, file=True) for k in proof.get("images", {}))
    if SELECTED in lock["inputs"]:
        first = newest(folder, "head")
        mandatory.extend([first / "proportions.json", first / "proportions.html"])
    need(
        {item.relative_to(folder).as_posix() for item in mandatory} <= set(meta["files"]),
        "인계 외관 근거 누락",
    )


def inspect_delivery(folder, settings_path=None, reference=None):
    from .display import board

    delivery = read(folder, "delivery.json")
    lock = read(folder, "review_lock.json")
    verify_hashes(folder, lock["inputs"])
    plan = validate_plan(read(folder, "reference_manifest.json"), read(folder, "plan.json"))
    base = plan["name"]
    names = [base + ".blend", base + ".glb"]
    verify_hashes(folder, {n: delivery["files"][n] for n in names})
    native, asset = [safe(folder, f, file=True) for f in names]
    shot = safe(folder, delivery["exchange"])
    need(
        sha(safe(shot, "asset.glb", file=True)) == sha(asset)
        and sha(safe(shot.parent, "candidate.blend", file=True)) == sha(native),
        "조립 심사본과 보관한 파일이 다릅니다.",
    )
    if plan.get("appearance"):
        contract.frozen(folder, plan, lock["inputs"])
        cfg = read(folder, contract.FILE)
    else:
        cfg = contract.defaults()
    if settings_path:
        need(not plan.get("appearance"), "신규 인계본은 잠근 외관 설정으로만 진단합니다.")
        supplied = load(Path(settings_path).resolve(strict=True))
        need(
            isinstance(supplied, dict)
            and set(supplied) <= set(cfg) - {"version", "style", "fit", "target_viewer"},
            "진단 설정에는 부위·구도·접지·접촉·표본만 등록합니다.",
        )
        cfg.update(supplied)
    framing = None
    if reference:
        _, v, framing = reference
        cfg["size"] = v["size"]
    out = next_folder(safe(ROOT, ".work/appearance"), "inspect-")
    print("기존 인계본 읽기 전용 진단", out, flush=True)
    r = run(folder, plan, native, asset, out, cfg, True, framing)
    board(out, None, plan)
    need(sha(asset) == r["asset"] == delivery["files"][names[1]], "기존 인계본이 진단 도중 바뀌었습니다.")
    write(
        out / "receipt.json",
        dict(
            diagnostic=True,
            original=r["asset"],
            job=folder.name,
            delivery=sha(folder / "delivery.json"),
            config=digest(cfg),
            files=hashes(out, files(out) + [out / "inspection.html"]),
        ),
    )
    return out, r


def diagnostic(folder, prior=None, settings_path=None):
    from . import compare

    reference = compare.reference(prior) if prior else None
    out, r = inspect_delivery(folder, settings_path, reference)
    response = dict(result=r, output=str(out / "inspection.html"))
    ok = r["passed"]
    if reference:
        comparison = compare.screen(reference[0], out)
        response.update(
            comparison=str(out / "comparison.html"),
            reason=comparison["reason"],
            paired=len(comparison["paired"]),
        )
        ok &= bool(comparison["paired"])
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if ok else 1
