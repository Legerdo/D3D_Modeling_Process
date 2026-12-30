"""판독 시 등록 표본과 외부 렌더러의 가동, 각도별 실패 근거를 다시 대조한다."""

from ..base import digest, finite, need, read, sha, safe
from .contract import SIDES, sweep


def summarize(out, asset_hash, config, views):
    result = read(out, "gaze.json")
    need(result["asset"] == asset_hash == views["asset"] and result["contract"] == digest(config),
         "시선 근거가 다른 자산 또는 계획에 속합니다.")
    rows = result["rows"]
    need([r["input"] for r in rows] == [list(x) for x in sweep(config)], "시선·감기 표본 누락 또는 변경")
    failures = result["failures"].copy()
    need(result["passed"] == (not failures), "시선 결함 집계가 다릅니다.")
    report = {}
    for k in SIDES:
        eye = result["geometry"][k]
        need(eye["shape"] == config["eyes"][k]["shape"], k + " 안구 종류 불일치")
        follow = {}
        for row in rows:
            x, y, b = row["input"]
            obs = row["eyes"][k]
            photos = obs["views"]
            need(set(photos) == {"0", "45", "60", "90"} and all(
                type(q["visible"]) is int and 0 <= q["visible"] <= result["rays_per_view"] for q in photos.values()),
                "안구 가림 관찰 방향 또는 광선 수 오류")
            if not x and not b and y:
                amount = obs["follow_mm"]
                need(finite(amount), "눈꺼풀 추종 누락")
                follow["up_mm" if y > 0 else "down_mm"] = max(amount, follow.get("up_mm" if y > 0 else "down_mm", 0))
            if not result["failures"]:
                need(not obs["crosses"] and (b != 1 or not any(q["visible"] for q in photos.values()))
                     and (b or photos["0"]["marker"]), "시선 검사 판정과 실제 가림·교차가 다릅니다.")
        rims = [(q["eyes"][k]["rim"]["max_mm"], q["input"]) for q in rows
                if q["eyes"][k]["rim"]["max_mm"] is not None]
        worst = max(rims, default=(None, None))
        report[k] = dict(shape=eye["shape"], radius_mm=eye["radius_mm"],
                         rim_peak_mm=worst[0], rim_pose=worst[1], **follow)
    need(next(q for q in rows if not any(q["input"]))["eyes"] == rows[-1]["eyes"], "중립 복귀 기록 불일치")
    checks = read(out, "motion.json")
    shots = [s for s in views["shots"] if s["category"] == "gaze"]
    need(shots and all(checks[s["id"]]["matched"] and "matrix_error" in checks[s["id"]] for s in shots),
         "실제 렌더러의 시선·눈꺼풀 배치 불일치")
    return dict(samples=len(rows), shots=len(shots), eyes=report,
                failures=failures, review=result["review"], evidence=sha(safe(out, "gaze.json", file=True)))
