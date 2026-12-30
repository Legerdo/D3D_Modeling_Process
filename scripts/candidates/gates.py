"""선발 변경은 해당 단계부터 효력을 잃는다. 이전 촬영본과 승인 파일은 손대지 않는다."""

import json

from ..base import need, read, safe
from ..plan import ordered
from .. import workflow
from .registry import selection, binding, matching_binding, epoch


def check(folder, plan, stop, *, history=False):
    chosen = selection(folder, plan, stop, verify_history=history)
    # Blender의 선발 재현에는 호스트의 Pillow 등 판독용 의존성을 가져오지 않는다.
    if "handoff" in plan:
        from ..stage_inputs import selection_key
        stamps = {}
        for name, row in chosen.items():
            req = row["request"]
            source_stage = req["stage"]
            if source_stage not in stamps:
                stamps[source_stage] = selection_key(workflow.source_key(folder, plan, source_stage))
            need(req.get("stage_source") == stamps[source_stage],
                 name+"의 선발 근거가 바뀌었습니다. 조형·표정·법선 조건을 확인하고 generate --restart 하세요.")
    phases = ordered(plan)
    expected = binding(chosen)
    for i, sid in enumerate(phases[: phases.index(stop) + 1]):
        d = workflow.newest(folder, sid)
        if not d or not safe(d, "capture.json").is_file():
            return sid
        active = {
            k: v for k, v in expected["selections"].items() if chosen[k]["request"]["stage"] in phases[: i + 1]
        }
        actual = read(d, "measurements.json").get("candidates")
        if not matching_binding(actual, dict(expected, selections=active), epoch(plan)):
            return sid
    return None


def prior(folder, plan, lock, sid):
    sequence = ordered(plan)
    workflow.before(folder, plan, lock, sid)
    if sid != sequence[0]:
        pending = check(folder, plan, sequence[sequence.index(sid) - 1])
        need(not pending, f"{pending}의 후보가 바뀌었습니다. 해당 단계부터 다시 제작하세요.")


def dispatch(folder, args):
    cmd = args.action
    if cmd in ("status", "verify") and not safe(folder, "review_lock.json").exists():
        return workflow.status(folder, final=cmd == "verify")
    if cmd not in ("status", "verify"):
        need(
            not safe(folder, "delivery.json").exists(),
            "인계본은 보존하세요. 수정은 새 작업 번호에서 진행하세요.",
        )
    plan, lock = workflow.locked(folder)
    sequence = ordered(plan)
    if cmd == "build":
        specified = args.stage
        if specified:
            need(specified in sequence, "단계 ID 오류")
            target = specified
        else:
            stage, _ = workflow.before(folder, plan, lock, None)
            target = stage["id"] if stage else sequence[-1]
        for sid in sequence[: sequence.index(target) + 1]:
            pending = check(folder, plan, sid)
            if pending:
                need(not specified or pending == specified, f"{pending}부터 새 선발본으로 다시 제작하세요.")
                target = pending
                break
        else:
            pending = None
        # 선발이 바뀐 경우에만 자동 재촬영한다. 미검토 사진을 건너뛰지 않는다.
        d = workflow.newest(folder, target)
        reselected = pending and d and safe(d, "capture.json").is_file()
        rc = workflow.build(folder, target if specified or reselected else None)
        need(check(folder, plan, target) is None, "촬영 중 후보 선택이 변경됐습니다.")
        return rc
    stop = args.stage if cmd == "review" and args.stage else sequence[-1]
    need(stop in sequence, "단계 ID 오류")
    if cmd == "review" and not args.stage:
        stage, _ = workflow.before(folder, plan, lock, None)
        if stage:
            stop = stage["id"]
    try:
        pending = check(folder, plan, stop, history=cmd in ("verify", "publish"))
        if pending and (cmd not in ("status", "verify") or workflow.newest(folder, pending)):
            raise ValueError(f"{pending}부터 선발본의 새 촬영·검토가 필요합니다.")
    except ValueError as exc:
        if cmd not in ("status", "verify"):
            raise
        print(json.dumps(dict(passed=False, detail=str(exc), candidates=True), ensure_ascii=False))
        return 1
    if cmd in ("status", "verify"):
        return workflow.status(folder, final=cmd == "verify")
    if cmd == "review":
        return workflow.review(folder, args.stage)
    if cmd == "audit":
        return workflow.audit(folder)
    need(cmd == "publish", "지원하지 않는 공정 명령")
    return workflow.publish(folder, args.video)
