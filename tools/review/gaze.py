"""승인 이전의 GLB 또는 인계본에서 조립과 같은 안구 검사를 독립 재생한다."""

from pathlib import Path

from scripts.appearance import contract
from scripts.appearance.glb import GLB
from scripts.base import ROOT, load, need, next_folder, read, safe, sha, write
from scripts.gaze import states, viewer
from scripts.gaze.contract import required
from . import assets, runner, gaze_cross


def check(asset, settings=None):
    pair_map = None
    if Path(asset).suffix.lower() == ".glb" and Path(asset).is_file():
        path = assets.asset_file(asset)
        need(settings, "단독 GLB는 --settings 계획 또는 시선 JSON을 지정하세요.")
        raw = load(Path(settings))
        g = raw.get("gaze", raw)
        require = {p["id"] for stage in raw.get("stages",[]) if stage["id"] in ("hair","clothes")
                   for p in stage["parts"]}
        model = GLB(path)
        plan = dict(name=path.stem, rig=True, wardrobe=False, kind="custom", views=[],
                    stages=[dict(id="head", parts=[dict(id=k, group="Head") for k in model.parts]),
                            dict(id="assembly", parts=[])],
                    gaze=g, form=dict(body={"weights": {}}, expressions=raw.get("form", {}).get("expressions", {}),
                              closures=raw.get("form", {}).get("closures", []),
                              refinement=raw.get("form",{}).get("refinement",{})))
        need(require <= set(model.parts), "계획의 모발·착장 부품이 GLB에 없습니다.")
        cfg = contract.defaults()
        if require:
            plan["wardrobe"] = True
            cfg["base_parts"] = sorted(set(model.parts)-require)
            need(required(g) <= set(cfg["base_parts"]), "가림 해제 시 안구와 눈꺼풀이 필요합니다.")
        # 머리 구도는 작업값이 없는 단독 파일에서만 좌우 홍채 간격으로 초기화한다.
        rig = states.inspect(model, g)
        center, width = states.frame(model, g, rig)
        cfg["face"] = dict(center_m=[center[0], -center[2], center[1]], span_m=4*width)
    else:
        need(not settings, "인계 작업은 잠근 시선 계획만 사용합니다.")
        folder, plan, stage, path = assets.delivery(asset)
        g = plan.get("gaze", {})
        need(g.get("mode") == "rigid", "가동 안구를 등록한 작업이 아닙니다.")
        cfg = read(folder, contract.FILE)
        need(read(folder, "review_lock.json")["inputs"][contract.FILE] == sha(folder / contract.FILE),
             "인계 구도 변경")
        model = GLB(path)
        states.inspect(model, g)
        if plan.get("form",{}).get("closures"):
            file = safe(stage,"appearance/mapping.npz",file=True)
            key = file.relative_to(folder).as_posix()
            expected = read(folder,"delivery.json")["files"].get(key)
            need(sha(file)==expected,"인계 입술 대응표 변경 또는 누락")
            pair_map = dict(path=str(file),sha256=expected)
    visible = contract.selection(plan,cfg)[0]
    spec = gaze_cross.settings(model,plan,visible)
    data = runner.invoke(command="gaze", glb=str(path), gaze=g, cross=spec, pair_map=pair_map)
    extra = data["combined"]
    gaze_cross.validate(extra,model.sha,g,spec,paired=pair_map is not None)
    need(data["asset"] == model.sha == sha(path), "진단 중 GLB 변경")
    out = next_folder(safe(ROOT, "projects/_checks/gaze"), "run-")
    write(out / "gaze.json", data)
    viewer.generate(model, plan, cfg, out / "Gaze.html", mapping=pair_map["path"] if pair_map else None)
    return dict(diagnostic_only=True, folder=out.relative_to(ROOT).as_posix(), asset=model.sha,
                samples=len(data["rows"]), combined_samples=len(extra["rows"]),
                passed=data["passed"] and extra["passed"], failures=data["failures"]+extra["failures"],
                review=data["review"]+extra["review"], nearby=extra["nearby"], missing=extra["missing"],
                blink_steps=extra["blink_steps"], lip_pairs=extra["lip_pairs"],
                limited_presets=extra["limited_presets"],
                oral_samples=len(extra["oral"]["rows"]) if extra["oral"] else None,
                oral_cuts=extra["oral"]["cuts"] if extra["oral"] else None)


def batch(file):
    """모델은 순서대로 한 개씩 연다. 실패한 항목은 기록한 뒤 독립적인 다음 모델을 검사한다."""
    import gc
    import subprocess

    src = Path(file).resolve(strict=True)
    rows = load(src)
    need(isinstance(rows, list) and rows, "검사할 작업 ID 또는 GLB 항목이 필요합니다.")
    results = []
    for row in rows:
        need(isinstance(row, dict) and set(row) in ({"job"}, {"asset","settings"})
             and all(isinstance(v,str) and v.strip() for v in row.values()), "검사 대장 항목 오류")
    for row in rows:
        try:
            if "job" in row:
                outcome = check(row["job"])
            else:
                outcome = check(str(src.parent/row["asset"]),str(src.parent/row["settings"]))
        except (ValueError, KeyError, TypeError, OSError, IndexError, subprocess.SubprocessError) as error:
            outcome = dict(passed=False, detail=str(error))
        results.append(dict(source=row, result=outcome))
        gc.collect()
    return dict(diagnostic_only=True, passed=all(row["result"]["passed"] for row in results), results=results)
