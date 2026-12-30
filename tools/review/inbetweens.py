"""두 부품이 잠깐 스치는 클립의 원래 프레임과 사이 시점을 두 형식에서 각각 재생한다."""
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.base import need, read, sha


def schedule(tests, steps, durations, available):
    """인물별 인사 이름을 유지하고 중복한 시점·부품 쌍을 한 번만 측정한다."""
    need(tests and type(steps) is int and steps in (2, 4, 8), "구간과 프레임 분할 수를 확인하세요.")
    todo = {}
    for clip, begin, end, a, b in tests:
        need(clip in durations, "등록되지 않은 동작입니다. " + clip)
        need(a != b and a in available and b in available, "서로 다른 두 부품이 양쪽에 있어야 합니다.")
        need(all(isinstance(i, str) and i.isascii() and i.isdecimal() for i in (begin, end)),
             "구간의 양 끝은 1부터 시작하는 프레임 번호입니다.")
        start, stop = int(begin), int(end)
        need(1 <= start < stop <= durations[clip], "동작을 벗어나거나 비어 있는 구간입니다. " + clip)
        lane = todo.setdefault(clip, {})
        pair = tuple(sorted([a, b]))
        for tick in range(start * steps, stop * steps + 1):
            lane.setdefault(tick, set()).add(pair)
    return todo


def sample(native, exchange, tests, steps):
    import bpy
    import numpy as np
    from scripts.appearance import motion, probe
    from mathutils.bvhtree import BVHTree
    from tools.review.movement_probe import _play
    from tools.review.pose_batch import Frame, ReviewAsset, bounds, disjoint

    before = sha(native)
    g = ReviewAsset(exchange)
    bpy.ops.wm.open_mainfile(filepath=str(native), load_ui=False, use_scripts=False)
    sc = bpy.context.scene
    need(abs(sc.render.fps / sc.render.fps_base - 24.) < 1.e-6, "24 fps 인계만 지원합니다.")
    rig, = [o for o in sc.objects if o.type == "ARMATURE"]
    meshes = [o for o in sc.objects if o.type == "MESH"]
    parts = {o.get("d3d_part", o.name): o for o in meshes}
    need(len(parts) == len(meshes), "편집본에 중복 부품명이 있습니다.")
    records = {}
    durations = {}
    for index, clip in enumerate(g.doc["animations"]):
        name = clip["name"]
        need(name not in records, "같은 이름의 교환 클립이 두 개입니다.")
        times = [g.array(s["input"]).ravel() for s in clip["samplers"]]
        low = min(float(t.min()) for t in times)
        high = max(float(t.max()) for t in times)
        records[name] = (index, low, high)
        durations[name] = 1 + round(24. * (high - low))

    todo = schedule(tests, steps, durations, set(parts) & set(g.parts))
    # GLB의 삼각형은 고정이다. 편집본은 휘어진 사각면의 대각선이 바뀔 수 있어
    # 매번 재평가하되 대량 읽기를 사용한다.
    names = {n for lane in todo.values() for pairs in lane.values() for pair in pairs for n in pair}
    # 피부를 요청한 중간 시점에서만 보정한 윤곽 패치를 더 확인한다.
    # 호출자가 지정한 원래 메시 쌍의 전체 검사는 그대로 둔다.
    contour = json.loads(rig.get("ContourWatch","null"))
    if contour is not None:
        need(isinstance(contour,dict) and set(contour)=={"ink","skin","count","vertices"}
             and {contour["skin"],contour["ink"]}<=set(parts) & set(g.parts),
             "중간 자세의 피부 윤곽 대조 부품이 누락됐습니다.")
        if contour["skin"] not in names:
            contour = None
        else:
            ink,skin=contour["ink"],contour["skin"]
            names.add(ink)
    indices = {k:g.surface(k)[1] for k in names}
    shells = json.loads(rig.get("ShellWatch","{}"))
    need(isinstance(shells,dict) and set(shells)<=set(parts) & set(g.parts),
         "중간 자세에 등록된 외곽면의 부품을 확인하세요.")
    chosen = {k:v for k,v in shells.items() if k in names}
    direction = None
    marked = set(chosen)
    if contour:
        marked.add(ink)
    if marked:
        from tools.review.shell_side import Monitor
        from tools.review.movement_probe import Native
        first,_ = _play(rig,parts,"Yoga")
        sc.frame_set(int(first))
        bpy.context.view_layer.update()
        maps = {}
        # 정식 검토와 같은 정점 대응표를 읽는다. 없을 때만 원본에서 대응을 다시 구한다.
        table = Path(exchange).parent.parent/"appearance/mapping.npz"
        if table.is_file():
            with np.load(table,allow_pickle=False) as data:
                maps = {n:data[n+"__vertex"] for n in marked if n+"__vertex" in data}
        for key in marked-maps.keys():
            packet = probe.combine(g,key)
            match,_,detail = probe.mapping(parts[key],packet,"native",{},g.doc["asset"].get("generator",""))
            need(detail["passed"],"중간 자세의 외곽면 대응 확인 "+key)
            maps[key] = match.origin
        if chosen:
            direction = Monitor(chosen,Native(parts),g,maps)
    contour_samples = {}
    if contour:
        from tools.geometry.outline_pair import combined
        from tools.geometry.posture_cloth import exposed
        end=contour["count"]
        after=exposed(indices[ink],end,maps[ink],after=True)
        patch=combined(indices[ink],maps[ink],after,end,contour["vertices"])
        mark=np.zeros(len(parts[ink].data.vertices),bool)
        mark[contour["vertices"]]=True
        mark[end:]=True
    orientations = {}

    def overlaps(table, a, b):
        if disjoint(table[a][2], table[b][2]):
            return 0
        for key in (a,b):
            values,faces,_,tree=table[key]
            if tree is None:
                table[key][3]=BVHTree.FromPolygons(values.tolist(),faces.tolist(),all_triangles=True)
        return len(table[a][3].overlap(table[b][3]))

    counts = {}
    events = []
    pairs = 0
    for name, lane in todo.items():
        index, low, high = records[name]
        start, end = _play(rig, parts, name)
        need(start.is_integer() and end - start == durations[name] - 1
             and abs(high - low - (end - start) / 24.) < .0001,
             "편집본과 교환본 동작 길이가 다릅니다. " + name)
        counts[name] = len(lane)
        if direction is not None:
            direction.start()
            samples = {}
        for tick, match in sorted(lane.items()):
            frame, fraction = divmod(tick, steps)
            sc.frame_set(int(start) + frame - 1, subframe=fraction / steps)
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            t = min(high, low + (tick / steps - 1.) / 24.)
            state = motion.state(g, dict(animation=index, seconds=t))
            batch = Frame(g,state)
            native_trees, glb_trees = {}, {}
            requested={k for item in match for k in item}
            check_contour=contour is not None and skin in requested
            if check_contour:
                requested.add(ink)
            for key in requested:
                ob = parts[key].evaluated_get(graph)
                mesh = ob.data
                mesh.calc_loop_triangles()
                triangles = np.empty((len(mesh.loop_triangles),3),"i4")
                mesh.loop_triangles.foreach_get("vertices",triangles.ravel())
                blend = probe.coords(parts[key], graph)
                glb = batch.surface(key)
                other = indices[key]
                need(len(triangles) and len(other) and np.isfinite(blend).all() and np.isfinite(glb).all(),
                     "검사할 부품에 정상적인 삼각형이 필요합니다. " + key)
                native_trees[key] = [blend, triangles, bounds(blend), None]
                glb_trees[key] = [glb, other, bounds(glb), None]
                if key in chosen:
                    direction.pair(key,tick/steps,probe.convert(blend),glb)
                    samples[key] = samples.get(key,0)+1
            for a, b in sorted(match):
                pairs += 1
                x = overlaps(native_trees,a,b)
                y = overlaps(glb_trees,a,b)
                if x or y:
                    events.append(dict(clip=name, frame=tick / steps, parts=[a, b], native=x, glb=y))
            if check_contour:
                # 같은 피부의 BVH를 다시 만들지 않고 윤곽 쪽 면만 구분한다.
                triangle=native_trees[ink][1]
                for table,source in ((native_trees,triangle[mark[triangle].all(1)]),(glb_trees,patch)):
                    table[ink][:]=[table[ink][0],source,table[ink][2],None]
                x=overlaps(native_trees,ink,skin)
                y=overlaps(glb_trees,ink,skin)
                contour_samples[name]=contour_samples.get(name,0)+1
                if x or y:
                    events.append(dict(clip=name,frame=tick/steps,parts=[ink,skin],native=x,glb=y,
                                       scope="registered_contour"))
        if direction is not None and samples:
            orientations[name]=direction.result(samples)
    return dict(passed=not events and all(r["passed"] for r in orientations.values()),
                asset=g.sha, native=before, steps=steps, tests=tests,
                samples=counts, pairs_per_format=pairs, hits=events, shell_orientation=orientations,
                contour_samples=contour_samples)


if __name__ == "__main__":
    _, native, exchange, target = [Path(p).resolve() for p in sys.argv[sys.argv.index("--") + 1:]]
    config = read(target.parent, "ranges.json")
    result = sample(native, exchange, config["tests"], config["steps"])
    target.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf8")
