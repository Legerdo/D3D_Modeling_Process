"""후보·원화·부속·표정·소체를 대조할 독립 계측기. 관찰과 승인을 작성하지 않는다."""

import json
import sys

sys.dont_write_bytecode = True
from base_smoke import setup, command
from candidate_smoke import engine
from scripts.base import ROOT, read, write
from PIL import Image, ImageDraw


HEAD = """def build(ctx):
    shell = ctx.loft("Shell", [(1.1 + .04*j, 0, 0, .35, .29) for j in range(21)], "#468c8a", n=40)
    def strip(name, height, color):
        contour = [(-.081,-.311),(0,-.311),(.081,-.311),(.081,-.297),(0,-.297),(-.081,-.297)]
        vertices = [(x,y,z) for z in (height,height+.01575) for x,y in contour]
        faces = [(0,5,4,1),(1,4,3,2),(6,7,10,11),(7,8,9,10)]
        faces += [(i,(i+1)%6,(i+1)%6+6,i+6) for i in range(6)]
        return ctx.mesh(name, vertices, faces, color, smooth=False)
    marker = strip("Gauge", 1.36025, "#eb9b33")
    lower = strip("Scale", 1.344, "#f2bd64")
    for ob, opening, distance in [(shell, "Hinge", .011), (marker, "DialOpen", .003), (lower, "Split", .021)]:
        ob.shape_key_add(name="Basis", from_mix=False)
        smile = ob.shape_key_add(name="Sweep", from_mix=False)
        key = ob.shape_key_add(name=opening, from_mix=False)
        key.value = smile.value = 0.
        for v in ob.data.vertices:
            x, y, z = v.co
            weight = max(0., 1 - abs(z-1.36)/.22) if y < -.1 else 0
            key.data[v.index].co.z -= distance*weight
            smile.data[v.index].co.x += .01*weight
        assert ob.data.shape_keys.use_relative
        assert all(k.value == 0 for k in ob.data.shape_keys.key_blocks[1:])
        assert all(v.co == p.co for v,p in zip(ob.data.vertices,ob.data.shape_keys.key_blocks[0].data))
    ctx.pin("Origin", "Shell", 0)

def finish(ctx):
    # 같은 국소 차이를 남긴 채 끝단의 매우 작은 정돈을 분리해 측정한다.
    m = ctx.objects["Shell"].data
    for arr in [m.vertices, *[b.data for b in m.shape_keys.key_blocks]]:
        arr[280].co.y -= .00025
    m.update()
"""
BODY = """def build(ctx):
    post = ctx.loft("Post", [(.04,0,0,.2,.15),(.3,0,0,.18,.14),(1,0,0,.2,.15)], "#49647f", n=24)
    post.shape_key_add(name="Basis", from_mix=False)
    key = post.shape_key_add(name="SetDown", from_mix=False)
    key.value = 0.
    for v in post.data.vertices:
        if v.co.z < .1:
            key.data[v.index].co.z = 0.
    stop = ctx.box("Stop",[0,0,1.05],[.52,.38,.08],"#835281")
    stop.shape_key_add(name="Basis", from_mix=False)
    key = stop.shape_key_add(name="Lift", from_mix=False)
    key.value = 0.
    for v in key.data:
        v.co.z += .02
"""
LAYER = """def build(ctx):
    ctx.box("Cover",[0,-.215,.51],[.6,.06,.56],"#ce875b")
    ctx.box("Pad",[0,0,.015],[.57,.43,.03],"#b46451")
"""


def configure(root, *, sculpt=False):
    # 1픽셀당 1cm. 외곽 불일치를 의도적으로 남긴 조형 참고 그림이다.
    path = root.parent / "시편.png"
    image = Image.new("RGBA", (256, 256))
    ImageDraw.Draw(image).rectangle((83, 38, 172, 209), fill="#468c8a")
    image.save(path)
    folder = root / json.loads(command(root, "init", "FormFixture", str(path), "--kind", "character", "--no-rig"))["job"]
    plan = read(folder, "plan.json")
    assert plan["form"]["sources"] == ["illustration"]
    plan.update(scope="단면과 가동·부착점만 확인하는 인공 시편", primary="front",
                scale_note="격자 1cm", sources_note="가로 폭이 다른 평면 참고",
                views=[dict(id="front", image=1, level="look", direction="front", crop=[0, 0, 256, 256],
                            mask=dict(mode="alpha"), pose="rest", show=[], hide=[], restore=[], note="정면 전체",
                            landmarks=[dict(id="Origin", xy=[124, 120], basis_px=90, stage="head")],
                            camera=dict(yaw=0, elevation=0, span_m=2.56, target_m=[0, 0, 1], distance_m=None))])
    groups = dict(head=["Shell", "Gauge", "Scale"], body=["Post", "Stop"], clothes=["Cover", "Pad"])
    if sculpt:
        groups["head"].append("Inset")
    for stage in plan["stages"]:
        stage.update(views=["front"], parts=[dict(id=k, group="AssemblyParts", role="형상 전환 " + k)
                                              for k in groups.get(stage["id"], [])])
    plan["quality"].update(author="기술 시편", audit_mode="recheck", audit_note="시편 기능 검증용 제작자 재검토",
                           sources=[dict(image=1, role="appearance", use="전체 방향과 밝기", exclude="임의로 그린 폭")],
                           alignment_note="한 장만 비교", surface_note="서로 다른 평면과 원통",
                           fit_note="조립 표식과의 근접은 접촉으로 점검",
                           details=[dict(id="Bar", stage="head", view="front", focus="원통과 표시 폭 대조",
                                         box=[58, 20, 140, 100],
                                         spans=[dict(id="width", axis="x", offsets=[32, 50], max_error_px=2)])])
    plan["form"].update(
        observations=[dict(id="arc", view="front", kind="turn", note="표식 양옆이 돌아가는 면", xy=[118, 94])],
        expressions=dict(open={"Gauge": ["DialOpen"], "Shell": ["Hinge"], "Scale": ["Split"]},
                         smile={"Gauge": ["Sweep"], "Shell": ["Sweep"], "Scale": ["Sweep"]}),
        closures=[dict(id="Strip", upper=dict(part="Gauge",vertices=[0,1,2]),
                       lower=dict(part="Scale",vertices=[6,7,8]), max_closed_mm=.65,
                       min_open_mm=15., up=[0,0,1])],
        body=dict(mode="morph", weights={"Post": {"SetDown": 1.}}, supports=["Post"], reason="받침 제거 후 하단 연장"),
        protected=[dict(id="anchor", part="Post", vertices=[48, 49, 50], max_mm=.001)],
        bands=[dict(id="Column", part="Post", axis=[0, 0, 1], front=[0,-1,0],
                    rings=[list(range(i,i+24)) for i in (0,24,48)])])
    if sculpt:
        plan["form"]["expressions"].update(press={"Gauge":["Settle"], "Scale":["Settle"]}, grip={"Stop":["Lift"]})
        plan["form"]["refinement"].update(
            oral=dict(skin="Shell", rim=["Gauge","Scale"], inside=["Inset"]),
            regions=[
                dict(id="Separate", part="Scale", vertices=[6,7,8], action="open", min_mm=10, max_mm=25),
                dict(id="Pressed", part="Gauge", vertices=[0,1,2], action="press", min_mm=1, max_mm=4),
                dict(id="Grip", part="Stop", vertices=[0,1], action="grip", min_mm=19, max_mm=21),
                dict(id="Constant", part="Shell", vertices=[0,1,2], action="body", min_mm=0, max_mm=0),
            ])
    write(folder / "plan.json", plan, replace=True)
    cfg = read(folder, "appearance.json")
    cfg.update(size=320, face=dict(center_m=[0,0,1.5], span_m=1.12),
               cheek=dict(part="Shell", eye_z_m=1.6, mouth_z_m=1.36, mid_x_m=0, iris_dx_m=.145),
               base_parts=["Shell","Gauge","Scale","Post","Stop"], face_parts=["Shell","Gauge","Scale"],
               grounding=dict(parts=["Pad"], plane_m=0., tolerance_mm=.01),
               contacts=[dict(id="Touch", parts=["Post","Stop"],
                              reach=[dict(id="Hold",points=[48,49],surface=[0,1,2,3],at=["rest","Raise/3"],min_mm=9,max_mm=11),
                                     dict(id="Drop",points=[48,49],surface=[0,1,2,3],at=["Raise/2"],min_mm=29,max_mm=31)])],
               poses=[dict(id="Raise", morphs=[dict(part="Stop",key="Lift",value=1.)],
                           samples=[0,.5,1.,0], shots=[1])])
    if sculpt:
        cfg["base_parts"].append("Inset")
        cfg["face_parts"].append("Inset")
        for spec in cfg["contacts"][0]["reach"]:
            spec["purpose"] = "clearance"
    write(folder / "appearance.json", cfg, replace=True)
    write(folder / "clothing.json", dict(static=True, garment=["Cover"], forbidden=["Post"], occluders=[],
          pairs=[["Cover","Post"]], poses=[dict(id="still")],
          views=[dict(id="center", yaw=0, elevation=0, target_m=[0,0,.51], size=[96,96], span_m=1.,
                      region=[[40,40],[56,40],[56,56],[40,56]])]))
    head = HEAD
    if sculpt:
        head = HEAD.replace('    ctx.pin("Origin"', '''    assert "unavailable" in ctx.form_reference["common"]["points"]["Origin"]
    ctx.box("Inset", [0,-.294,1.36],[.118,.004,.018],"#462539")
    for item in (marker, lower):
        shift = item.shape_key_add(name="Settle", from_mix=False)
        shift.value = 0.
        for pt in shift.data:
            pt.co.y += .002
    ctx.pin("Origin"''')
    for stage in plan["stages"]:
        write(folder / "source" / (stage["id"]+".py"),
              dict(head=head, body=BODY, clothes=LAYER).get(stage["id"], "def build(ctx):\n    pass\n"))
    common = dict(context=["Gauge","Scale"], fixed=[0,1,2], contact_line=[278,279,240,241,242],
                  attachments=[dict(part=k, role="공통 접촉선을 따라가는 표시판", mode="line", max_mm=60)
                               for k in ("Gauge", "Scale")])
    if sculpt:
        common["context"].append("Inset")
        common["attachments"].append(dict(part="Inset",role="받침 뒤의 표식",mode="line",max_mm=60))
    write(folder / "target.json", common)
    # 앞뒤·좌우·높이 차이가 작은 화면에서도 보이도록 독립적인 조합을 준비한다.
    options = [dict(intent=label, steps=[
        dict(axis="field", amount=1, field=dict(center_m=center, radius_m=radius, offset_mm=offset)),
        dict(axis=axis, amount=amount),
    ]) for label, center, radius, offset, axis, amount in [
        ("표식의 중앙 받침을 앞으로", [0,-.29,1.36], [.32,.26,.28], [0,-50,0], "lip_arc", .25),
        ("표식 아래의 오목면", [0,-.29,1.28], [.3,.29,.27], [0,42,0], "jaw_width", .32),
        ("표식 근처의 가로 이동", [-.06,-.285,1.36], [.31,.28,.28], [-50,-12,0], "cheek_roll", .25),
        ("높은 표식과 얕은 깊이", [0,-.29,1.36], [.35,.28,.3], [0,14,55], "oral_depth", .3),
    ]]
    write(folder / "options.json", options)
    write(folder / "combined.json", dict(common, options=options))
    command(root, "prepare", folder.name)
    return folder


def run():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sculpt", action="store_true", help="1.7 단면·분리·압박·잡기·영역 검사")
    args = parser.parse_args()
    root = setup(keep=True)
    engine(root)
    folder = configure(root, sculpt=args.sculpt)
    print("시험 작업", folder.relative_to(ROOT), flush=True)
    print("입력 확인 후 lock과 candidate generate에 --part head --object Shell --settings target.json을 사용하세요.")


if __name__ == "__main__":
    run()
