"""완료한 서로 다른 작업을 읽기만 하면서 촬영 조건이 일치하는 화면을 나란히 둔다."""

import re

from ..base import ROOT, need, read, safe, sha, digest, verify_hashes, write, job
from . import display


def open_record(folder):
    rec = read(folder, "receipt.json")
    need(rec["diagnostic"] is True, "읽기 전용 외관 진단만 전후 비교에 사용합니다.")
    verify_hashes(folder, rec["files"])
    v = read(folder, "appearance/views.json")
    env = read(folder, "appearance/environment.json")
    result = read(folder, "appearance/result.json")
    need(
        rec["original"] == v["asset"] == result["asset"]
        and digest(env) == v["environment"] == result["environment"],
        "진단에 사용한 GLB 또는 환경이 다릅니다.",
    )
    required = {"appearance/" + q + ".json" for q in ("views", "environment", "result", "asset", "probe")}
    required.update("appearance/images/" + r["id"] + ".png" for r in v["shots"])
    need(required <= set(rec["files"]), "기준 진단 자료 누락")
    for row in v["shots"]:
        need(row["sha256"] == rec["files"]["appearance/images/" + row["id"] + ".png"], "기준 촬영 변경")
    return v


def reference(value):
    if re.fullmatch(r"inspect-[0-9]{4,}", value):
        out = safe(ROOT, ".work/appearance/" + value)
    else:
        from .run import inspect_delivery

        out, _ = inspect_delivery(job(value))
    v = open_record(out)
    framing = {}
    for row in v["shots"]:
        key = row["category"]
        if key in ("orbit", "face"):
            camera = [row["center"], row["span_m"]]
            need(framing.setdefault(key, camera) == camera, "기준 자료 내 확대율이 다릅니다.")
    need("orbit" in framing, "기준 전신 화면 누락")
    return out, v, framing


def compatible(old, new):
    if old["environment"] != new["environment"]:
        return "렌더러·브라우저·드라이버 또는 조명 환경이 달라 비교에서 분리했습니다."
    if old["size"] != new["size"]:
        return "촬영 해상도가 다릅니다."
    return ""


def match(old, new):
    prior = {q["id"]: q for q in old["shots"]}
    matches = []
    for b in new["shots"]:
        a = prior.get(b["id"])
        if not a or b["category"] not in ("orbit", "face", "materials"):
            continue
        fields = (
            "state",
            "category",
            "yaw",
            "channel",
            "view",
            "projection",
            "span_m",
            "center",
            "distance_m",
            "elevation",
            "vfov",
            "ibl_rotation",
            "visibility_only",
            "weights",
        )
        if all(a.get(k) == b.get(k) for k in fields) and not a["empty"] and not b["empty"]:
            matches.append(b["id"])
    return matches


def screen(previous, current):
    old, new = map(open_record, (previous, current))
    reason = compatible(old, new)
    ids = [] if reason else match(old, new)
    need(reason or ids, "같은 조건으로 촬영한 화면이 없습니다.")
    record = dict(
        before=previous.name,
        after=current.name,
        before_sha=sha(previous / "receipt.json"),
        after_sha=sha(current / "receipt.json"),
        same_environment=not reason,
        reason=reason,
        paired=ids,
        visible_set_changed=old["states"] != new["states"],
    )
    write(current / "comparison.json", record)
    h = [display.top("수정 전후 · 같은 구도 대조", "진단 자료　 /　 " + previous.name + " → " + current.name)]
    h.append(
        '<p><a href="' + display.link(current, previous / "inspection.html") + '">기준본 보기</a>　'
        '<a href="inspection.html">대조본 보기</a></p>'
    )
    h.append(
        display.table(
            ["구분", "GLB SHA-256 앞 12자리", "환경 앞 12자리", "한 변 (px)"],
            [
                [tag, v["asset"][:12], v["environment"][:12], v["size"]]
                for tag, v in [("기준", old), ("대조", new)]
            ],
        )
    )
    if reason:
        h.append("<p>" + display.esc(reason) + " 같은 환경의 기준본을 새로 촬영하세요.</p>")
    else:
        h.append(
            "<p>왼쪽은 기준본, 오른쪽은 대조본입니다. 각 사진을 누르면 원본을 엽니다. 중립 상태에서 카메라와 조명이 일치한 화면만 묶었습니다. 표정과 클립은 각 관찰 화면에서 확인하세요.</p>"
        )
        if record["visible_set_changed"]:
            h.append(
                "<p><strong>표시 부품 목록이 바뀌었습니다.</strong> 외형 차이를 판독할 때 부품의 추가·제거를 함께 확인하세요.</p>"
            )
        shots = {s["id"]: s for s in new["shots"]}
        for category, title in (("face", "얼굴과 목"), ("orbit", "전신"), ("materials", "재질과 법선")):
            keys = [key for key in ids if shots[key]["category"] == category]
            if not keys:
                continue
            h.append(
                "<details"
                + (" open" if category != "materials" else "")
                + "><summary>"
                + title
                + "</summary>"
            )
            for key in keys:
                shot = shots[key]
                label = display.caption(shot, len(new["states"]) >= 2)
                h.append('<div class="pairs">')
                for home, side in [(previous, "기준"), (current, "대조")]:
                    url = display.link(current, home / "appearance" / "images" / (key + ".png"))
                    h.append(display.figure(url, side + " · " + label))
                h.append("</div>")
            h.append("</details>")
    h.append("</main></body></html>")
    write(current / "comparison.html", "".join(h))
    return record
