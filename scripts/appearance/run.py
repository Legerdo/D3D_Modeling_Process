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
    tracked = set(normal)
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


def result(out, asset, params, view, validation):
    mapping = read(out, "split.json")
    normals = read(out, "normals.json")
    checks = read(out, "seams.json")
    world = read(out, "placement.json")
    targets = params["tracked"]
    flags = []

    def mark(topic, state, reason):
        flags.append(dict(topic=topic, status=state, reason=reason))

    need(set(mapping) == set(normals) == set(checks) == {"native", "glb"}, "편집본 또는 GLB 기록 누락")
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
            mark(label, "review", "촬영 범위 이탈 " + ", ".join(state["crop"]))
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
        wardrobe="paired" if len(view["states"]) == 2 else "single",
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
    view = views.capture(out, plan, cfg, meta, glb, framing)
    t3 = perf_counter()
    views.validate(out, plan, cfg, meta, glb, read(out, "environment.json"), view, framing)
    write(out / "motion.json", motion.measure(glb, meta, view))
    need(sha(native) == params["native"] and sha(asset) == params["asset"], "검토 중 입력 변경")
    r = result(out, meta, params, view, read(out, "validator.json"))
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
    need(params == read(out, "probe.json"), "외관 설정·원본 불일치")
    meta = glb.report(cfg)
    need(meta == read(out, "asset.json"), "GLB 데이터 재판정 불일치")
    env = read(out, "environment.json")
    seen = read(out, "views.json")
    views.validate(out, plan, cfg, meta, glb, env, seen)
    need(motion.measure(glb, meta, seen) == read(out, "motion.json"), "재생 기록 변경")
    need(sections.measure(glb, cfg) == read(out, "sections.json"), "얼굴·전신 단면 재판정 불일치")
    r = result(out, meta, params, seen, read(out, "validator.json"))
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
