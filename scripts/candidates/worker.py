"""후보 조형과 채택을 위한 독립 Blender 프로세스."""

import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy
from scripts.blender import worker as w
from scripts.blender.assembly import Assembly
from scripts.base import need, read, safe, write, digest
from scripts.plan import parts, ordered
from scripts.candidates.registry import binding, selection
from scripts.candidates.surface import adopt, verify_finish


def compose(stop, preview):
    w.reset_scene()
    w.cameras()
    w.frozen()
    ctx = Assembly(w.PLAN, stop)
    if w.PLAN.get("form", {}).get("version") == 2:
        # 추정치를 메시나 핀에 강제로 대입하지 않는다. 초안·마감에서 같은 판독 기록을 사용한다.
        lock = read(w.BASE, "review_lock.json")
        ctx.form_reference = read(w.BASE, lock["reference"] + "/form.json")
    mods = []
    ids = ordered(w.PLAN)
    before = ids.index(stop) - int(preview)
    choices = selection(w.BASE, w.PLAN, ids[before]) if before >= 0 else {}
    from scripts.stage_inputs import observe
    begin = observe(w.BASE,w.PLAN)
    cfg = read(w.BASE, "appearance.json")
    checks = []
    for stage in w.PLAN["stages"]:
        sid = stage["id"]
        begin(sid)
        path = safe(w.BASE, "source/" + sid + ".py", file=True)
        spec = importlib.util.spec_from_file_location("part_" + sid, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        mods.append(mod)
        ctx.stage = stage
        mod.build(ctx)
        bpy.context.view_layer.update()
        if preview and sid == stop:
            break
        checks += adopt(ctx, choices, cfg)
        if hasattr(mod, "finish"):
            mod.finish(ctx)
            bpy.context.view_layer.update()
        need(set(ctx.objects) == set(parts(w.PLAN, sid)), sid + "에 선언한 부품과 생성한 부품이 다릅니다.")
        if sid == stop:
            break
    verify_finish(ctx, checks)
    w.frozen()
    return ctx, mods, binding(choices), cfg, checks


def stage():
    sid = w.OPTIONS[0]
    ctx, mods, receipt, _, checks = compose(sid, False)
    scene = bpy.context.scene
    scene["d3d_points"] = json.dumps(ctx.pins)
    scene["d3d_plan"] = digest(w.PLAN)
    scene["d3d_candidates"] = digest(receipt)
    final = sid == "assembly"
    inventory = w.inspect(ctx, final)
    w.viewport(ctx)
    w.save(w.OUT / "candidate.blend")
    state = w.Poses(ctx, mods)
    w.snapshots(ctx, state, w.OUT, ctx.stage)
    measured = w.observations(ctx, state, w.OUT, final)
    if "form" in w.PLAN:
        from scripts.form.finish import native_evidence
        measured["form"] = native_evidence(w, ctx, checks)
    w.frozen()
    write(w.OUT / "measurements.json", dict(measured, inventory=inventory, rest=state.home, candidates=receipt))


def preview():
    from scripts.candidates.preview import shoot

    request = read(w.OUT, "request.json")
    ctx, mods, receipt, cfg, _ = compose(request["stage"], True)
    need(receipt == request["prior"], "상위 단계의 선발이 변경됐습니다.")
    shoot(w, ctx, request, cfg)
    w.frozen()


if __name__ == "__main__":
    {"stage": stage, "candidates": preview}[w.TASK]()
