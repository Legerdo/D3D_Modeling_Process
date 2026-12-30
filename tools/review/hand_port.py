"""공용 손 시범을 실제 전신 검토판에 묶는다. 동작 파일에 구운 것으로 세지 않는다."""
from scripts.base import need, read, sha, ROOT
from scripts.motion_preview import hand_data

POSES = ("Open", "Fist", "Victory", "Thumb", "Pinch")
GRIPS = ("Ball", "Basket", "Cup", "Rod", "Card", "Pen", "Guard")


def summary(data, asset):
    need(data["asset"] == asset and set(data["sides"]) == {"l","r"}, "양손 측정의 출처 또는 좌우 누락")
    names = set(data["titles"])
    need(names <= set(POSES+GRIPS) and names.intersection(POSES) and
         set(data["objects"]) == names.intersection(GRIPS), "손동작과 물체가 대응하지 않습니다.")
    need(len(names) + len(data["held"]) == len(POSES+GRIPS), "시험하지 않은 손 자세를 확인하세요.")
    rows = {}
    for side, group in data["sides"].items():
        need(set(group["clips"]) == names and len(group["bones"]) == 15, "손 자세·마디 누락")
        for label, item in group["clips"].items():
            need(len(item["frames"]) == len(item["offsets"]) == 25 and not item["unresolved"] and
                 not item.get("conflict") and (label not in GRIPS or item.get("prop") == label),
                 "손·물체 시험 중간 자세 누락 또는 교차 "+side+"/"+label)
            rows[side+"_"+label] = dict(samples=25, correction_mm=item["mm"],
                                        min_area=item["area"][0], raw=item["raw"],
                                        nearest_mm=item.get("nearest"), gap_mm=item["gap"])
    return dict(asset=asset, mode="preview", poses=rows, held=data["held"],
                samples=sum(v["samples"] for v in rows.values()))


def prepare(folder, g, plan, report, scratch):
    from .standard_motion import describe
    info = describe(g.path, plan, read(folder, "appearance.json"), projected=g)
    if not info or not info["supports_hands"]:
        report["hands"] = dict(asset=g.sha, mode="unavailable", reason="공용 손목·양손 30마디 스킨 미지원")
        return None
    need(info["asset"] == report["asset"], "다른 전신의 손을 표시할 수 없습니다.")
    path, _ = hand_data(g.path, info, scratch)
    report["hands"] = summary(read(path.parent, path.name), g.sha)
    report["hands"]["data"] = sha(path)
    report["hands"]["tools"] = {p: sha(ROOT/p) for p in (
        "tools/geometry/hand_pose.py", "tools/geometry/finger_fit.py", "tools/geometry/grasp.py",
        "tools/review/hand_view.js", "tools/review/grasp_view.js", "tools/review/movement_hands.js")}
    return path
