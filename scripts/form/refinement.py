"""선택한 부위와 상태만 검사한다. 그림의 신뢰도는 실측 판정이나 표식 자체를 바꾸지 않는다."""

from ..base import finite, names, need, nonempty, token, vector
from .contract import ACTIONS, EXTRA, defaults, indices, records


def validate(plan, views, parts):
    form = plan["form"]
    cfg = form["refinement"]
    need(isinstance(cfg, dict) and set(cfg) == set(defaults([])["refinement"]), "조형 보조 항목 확인")
    seen = set()
    need(isinstance(cfg["anchors"], list), "신뢰도 조정은 배열입니다.")
    for item in cfg["anchors"]:
        need(isinstance(item, dict) and set(item) == {"view", "point", "weight", "note"},
             "같은 물리점의 구도·이름·신뢰도·근거가 필요합니다.")
        view, point = item["view"], item["point"]
        need(view in views and point in {m["id"] for m in views[view]["landmarks"]}
             and (view, point) not in seen and finite(item["weight"]) and 0 <= item["weight"] <= 1,
             "기준점 가중치 0~1, 구도별 중복과 등록 확인")
        nonempty(item["note"], "가중치 근거")
        seen.add((view, point))
    for row in records(cfg["proposals"], "자동점 대조"):
        need(set(row) == {"id", "view", "source", "controls", "predicted", "repeat", "sigma_px", "limit_px"}
             and row["view"] in views, "검출기 출처, 대조점, 최초·재크롭 좌표, 불확실성과 한계 필요")
        nonempty(row["source"], "정지 사진 검출기와 검증 근거")
        controls = names(row["controls"], "자동점 대조용 좌우 순서", 2)
        need(set(controls) <= {m["id"] for m in views[row["view"]]["landmarks"]},
             "직접 확인한 대조점이 없습니다.")
        need(finite(row["limit_px"]) and row["limit_px"] > 0, "자동점 허용 거리 오류")
        for field in ("predicted", "repeat", "sigma_px"):
            values = row[field]
            need(isinstance(values, dict), "자동점 제안은 이름별 좌표 또는 불확실성입니다.")
            names(list(values), "제안 이름")
            for val in values.values():
                if field == "sigma_px":
                    need(finite(val) and val >= 0, "자동점 표준편차 오류")
                else:
                    vector(val, 2, "크롭으로 환산한 제안 좌표")

    uses = set(ACTIONS) | set(EXTRA)
    if form["body"]["mode"] == "morph":
        uses.add("body")
    for row in records(cfg["regions"], "동작별 관찰"):
        need(set(row) == {"id", "part", "vertices", "action", "min_mm", "max_mm"}
             and row["part"] in parts and row["action"] in uses, "영역·부품·동작과 최대 이동 범위 확인")
        indices(row["vertices"], "동작별 영역")
        if row["action"] in EXTRA:
            need(row["action"] in form["expressions"], "가동 영역에 연결할 실제 표정·손발 키를 등록하세요.")
        lo, hi = row["min_mm"], row["max_mm"]
        need(finite(lo) and lo >= 0 and (hi is None or (finite(hi) and hi >= lo)),
             "관찰 영역의 최대 변위 하한·상한 오류")
    for row in records(cfg["pivots"], "기준 골격"):
        need(plan["rig"] and set(row) == {"id", "bone", "origin_m", "max_mm"}
             and finite(row["max_mm"]) and row["max_mm"] >= 0, "리그와 기준 피벗 좌표·최대 편차 확인")
        nonempty(row["bone"], "GLB의 실제 관절 이름")
        vector(row["origin_m"], 3, "기준 골격 월드 좌표")
    oral = cfg["oral"]
    if oral is not None:
        need(isinstance(oral, dict) and set(oral) == {"skin", "rim", "inside"} and plan["candidates"]["face"],
             "입 주변 대조에는 얼굴 후보, 피부·받침·구강 부품이 필요합니다.")
        token(oral["skin"])
        names(oral["rim"], "입선·받침", 1)
        names(oral["inside"], "구강")
        group = names([oral["skin"], *oral["rim"], *oral["inside"]], "서로 다른 입 주변 부품")
        need(set(group) <= set(parts), "입 주변 부품 등록 누락")
