"""가동 근거를 각 형식에서 수집하고 공통 표본을 검증한다."""
import json
import os
import subprocess

from ..base import ROOT, need, safe, sha, digest, read, finite, write, hashes, next_folder
from ..environment import blender
from .contract import FILE, MODES, defaults, validate, scenarios, context


def tools():
    files = [ROOT / "scripts/deform" / file for file in
             ("contract.py", "run.py", "metrics.py", "probe.py", "report.py", "report.html")]
    return hashes(ROOT, files)


def run_blender(module, args, log, blend=None):
    exe = blender()
    need(exe, "별도 Blender가 필요합니다.")
    cmd = [exe, "-b", "--factory-startup", "--disable-autoexec"]
    if blend:
        cmd.append(str(blend))
    cmd.extend(["--python-exit-code", "1", "-P", str(safe(ROOT, "scripts/" + module, file=True)), "--", *args])
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")}
    with safe(ROOT, log.relative_to(ROOT)).open("xb") as stream:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if proc.returncode:
        raise ValueError(str(log) + "\n" + "\n".join(log.read_text("utf8", errors="replace").splitlines()[-15:]))


def assets(folder, plan, stage=None):
    if stage is not None:
        return {"native": safe(stage, "candidate.blend", file=True),
                "glb": safe(stage, "exchange/asset.glb", file=True)}
    return {mode: safe(folder, plan["name"] + ext, file=True)
            for mode, ext in zip(MODES, (".blend", ".glb"))}


def configuration(folder, plan):
    profile = read(folder, "joints.json")
    config = read(folder, FILE) if plan.get("deformation") else defaults()
    return validate(config, profile), profile


def measure(folder, plan, out, stage=None):
    from .report import generate
    config, profile = configuration(folder, plan)
    write(out / "settings.json", config)
    files = assets(folder, plan, stage)
    joint = safe(folder, "joints.json", file=True)
    for mode, asset in files.items():
        print("변형 검사", mode, flush=True)
        run_blender("deform/probe.py", [mode, *(p.relative_to(ROOT).as_posix() for p in (joint, out, asset))],
                    out / (mode + ".log"), asset if mode == "native" else None)
    summary = assess(folder, plan, out, stage)
    write(out / "summary.json", summary)
    generate(out, summary)
    return summary


def expected_regions(task, profile):
    result = {}
    for name in task["regions"]:
        kind, k = name.split("/", 1)
        result[name] = {k} if kind == "layer" else {d["mesh"] for d in profile["bands"][k]["sections"]}
    return result


def summarize(report, mode, config, profile, schedule):
    need(report["mode"] == mode and report["rules"] == digest(config), "검사 대상·규칙 변경")
    rows = report["samples"]
    need([r["trial"] for r in rows] == schedule, mode + " 관절 또는 클립 표본 누락")
    seen, counts = set(), {}
    side_mm = 0.
    stats = dict(rows=0, alerts=0, collapsed=0, side_checks=0, side_failed=0,
                 peak_ratio=0., peak_p99=0., max_change_mm=0.)
    for trial in rows:
        task = trial["trial"]
        expected = expected_regions(task, profile)
        need(set(trial["values"]) == expected.keys(), "검사 영역 누락")
        for name, values in trial["values"].items():
            need(set(values) == expected[name], "영역별 부품 불일치")
            seen.add(name)
            for mesh, v in values.items():
                size = v["edges"], v["triangles"]
                need(mesh == v["mesh"] and min(size) > 0 and counts.setdefault((name, mesh), size) == size,
                     "부품 또는 표면 표본 수 변경")
                for key in ("length", "area"):
                    q = v[key]
                    need(len(q) == 4 and all(finite(x) and x >= 0 for x in q) and sorted(q) == q,
                         "국소 변형 수치 오류")
                stats["rows"] += 1
                stats["alerts"] += int(bool(v["stretch"] or v["compression"] or v["area_alerts"]))
                stats["collapsed"] += int(v["collapsed"])
                stats["peak_ratio"] = max(stats["peak_ratio"], v["length"][3])
                stats["peak_p99"] = max(stats["peak_p99"], v["length"][2])
                stats["max_change_mm"] = max(stats["max_change_mm"], v["max_change_mm"])
        opposite = trial["opposite"]
        need(set(opposite) == set(task["fixed"]), "분리 대상 누락")
        for side, bands in opposite.items():
            need(set(bands) == set(profile["joints"][side]["bands"]), "분리 단면 누락")
            for band, items in bands.items():
                need([v["mesh"] for v in items] == [p["mesh"] for p in profile["bands"][band]["sections"]],
                     "분리 부품 누락")
                for v in items:
                    need(finite(v["mm"]) and v["mm"] >= 0 and v["vertices"] > 0, "분리 검사 값 오류")
                    stats["side_checks"] += 1
                    need(finite(v["weight"]) and 0 <= v["weight"] <= 1, "직접 가중치 측정 오류")
                    failed = v["mm"] > config["side_tolerance_mm"] or v["weight"] > config["side_weight_max"]
                    need(v["passed"] is (not failed), "좌우 분리 판정이 측정과 다릅니다.")
                    stats["side_failed"] += int(failed)
                    side_mm = max(side_mm, v["mm"])
    need(seen == set(report["pictures"]), "변형 그림 누락")
    for region, picture in report["pictures"].items():
        ix = picture["index"]
        need(0 <= ix < len(rows) and picture["mesh"] in rows[ix]["values"][region], "변형 그림과 표본 불일치")
    tolerance = profile.get("match_m", .0001) * 1000
    need(all(finite(report[k]) and report[k] >= 0 for k in ("mapping_mm", "split_mm")), "표면 대응 값 오류")
    stats.update(samples=len(rows), regions=len(seen), side_mm=side_mm, mapping_mm=report["mapping_mm"],
                 split_mm=report["split_mm"], applicable=bool(rows))
    stats["passed"] = not stats["collapsed"] and not stats["side_failed"] and max(
        stats["split_mm"], stats["mapping_mm"]) <= tolerance
    return stats


def assess(folder, plan, out, stage=None):
    config, profile = configuration(folder, plan)
    need(read(out, "settings.json") == config, "변형 설정 변경")
    manifest = read(folder, "reference_manifest.json")
    joint = sha(safe(folder, "joints.json", file=True))
    summary = {"job": folder.name, "profile": joint, "context": context(plan, manifest, config, profile),
               "rules": config, "assets": {}, "tools": tools()}
    frozen = read(folder, "review_lock.json")
    summary["context"]["masks"] = digest({k.rsplit("/",1)[-1]:v for k,v in frozen["inputs"].items()
                                         if k.endswith("_mask.png")})
    if stage is None:
        delivery = read(folder, "delivery.json")
        measurement = safe(folder, delivery["exchange"]).parent / "measured.json"
        relative = measurement.relative_to(folder).as_posix()
        if relative in delivery["files"]:
            need(sha(safe(folder, relative, file=True)) == delivery["files"][relative], "원화 대조 기록 변경")
            summary["views"] = {k: {m: v[m] for m in ("iou","dice")} for k,v in read(folder, relative)["views"].items()}
    schedule = list(scenarios(config, profile))
    for mode, asset in assets(folder, plan, stage).items():
        report = read(out, mode + ".json")
        need(summary["context"].setdefault("wire", report["wire"]) == report["wire"], "원래 모서리 연결 변경")
        summary["assets"][mode] = sha(asset)
        need(report["source"] == summary["assets"][mode] and report["profile"] == joint,
             mode + " 변형 검사 입력이 바뀌었습니다.")
        summary[mode] = summarize(report, mode, config, profile, schedule)
    summary["passed"] = all(summary[m]["passed"] for m in MODES)
    return summary


def diagnostic(folder, other=None):
    from .report import compare
    root = next_folder(safe(ROOT, ".work/deformation"), "run-")
    print("진단 위치", root.relative_to(ROOT).as_posix(), flush=True)
    for key, target in (("current", folder), ("baseline", other)):
        if target is None:
            continue
        plan = read(target, "plan.json")
        need(plan["rig"], "리그가 있는 인계본만 진단할 수 있습니다.")
        from ..workflow import locked
        locked(target)
        delivery = read(target, "delivery.json")
        for asset in assets(target, plan).values():
            need(delivery["files"].get(asset.name) == sha(asset), "인계 이후 변경된 파일 " + asset.name)
        out = root / key
        result = measure(target, plan, out)
        print(target.name, json.dumps({m: result[m] for m in MODES}, ensure_ascii=False))
        if key == "current":
            passed = result["passed"]
    if other is not None:
        compare(root)
    print("비교" if other else "진단", root.relative_to(ROOT).as_posix())
    return 0 if passed else 1
