"""기존 인물 자산 없이 양쪽 개구, 눈꺼풀, 강체 구를 만드는 최소 리그."""
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.base import read
from scripts.blender.assembly import Assembly
from scripts.gaze import blender as gaze
from tools.geometry.eyes import lid_surface

home = Path(sys.argv[-1])
plan = read(home, "plan.json")
bpy.ops.wm.read_factory_settings(use_empty=True)
ctx = Assembly(plan, "assembly")
ctx.skeleton([("Pivot", (0.,0.,-.1), (0.,0.,-.05), None),
              ("Star", (.035,0.,0.), (.035,-.01,0.), "Pivot"),
              ("Port", (-.035,0.,0.), (-.035,-.01,0.), "Pivot")])
# 각자 별도인 토폴로지와 좌우가 바뀐 테스트 이름으로 설정 의존성을 확인한다.
angle = np.arange(80) * (2*np.pi/80)
u, v = np.cos(angle), np.sin(angle)


def skin(side, blink, follow=0.):
    x = .035 if side == "L" else -.035
    outer = np.stack([x+.032*u, np.full_like(u, -.033), .028*v], axis=1)
    open_line = np.stack([x+.016*u, .009*v+follow*.001*v*v], axis=1)
    closed = np.stack([x+.016*u, .001*v*v], axis=1)
    rows, quads = lid_surface([x,0,0], .022, outer, open_line, closed, blink,
                             clearance_m=.00065, thickness_m=.0014)
    # 뒤와 옆에서 안구가 새지 않도록 눈꺼풀의 바깥 고리를 뒤로 잇는다.
    back = outer.copy()
    back[:,1] = .03
    n = rows.size//3
    last = np.arange(n-len(v),n)
    i = last+len(v)
    nxt = np.roll(i,-1)
    walls = np.stack([last,i,nxt,np.roll(last,-1)],axis=1)
    return np.vstack([rows.reshape(-1,3),back]), np.vstack([quads,walls])


def color(uv, points):
    d = np.linalg.norm(uv, axis=1)
    c = np.full_like(points,.95)
    c[d <= 1.] = [.1,.37,.32]
    c[d < .4] = [.007,.02,.01]
    return c


for side in ("L", "R"):
    globe, _ = gaze.attach(ctx, side, .022, [.007,.008], color, segments=64, rings=16)
    name = "Mask" + side
    xyz, faces = skin(side, 0.)
    ob = ctx.mesh(name, xyz, faces, "#ebc68c")
    keys = plan["gaze"]["lids"][name][side]
    moves = [(key, (i+1)/len(keys["blink"]), 0.) for i,key in enumerate(keys["blink"])]
    moves += [(keys["up"], 0., 1.), (keys["down"], 0., -1.)]
    gaze.add_lids(ctx, name, {key:skin(side, amount, follow)[0] for key,amount,follow in moves})
    for key,shift in (("Warm",.00010),("Part",-.00010)):
        shape = ob.shape_key_add(name=key,from_mix=False)
        data = xyz.copy()
        data[:,2] += shift
        shape.data.foreach_set("co", data.astype("f4").ravel())
        shape.value=0.
    ctx.bind(name, "Pivot")
# 중립에서는 떨어져 있고 위를 보는 순간 눈꺼풀 끝에 닿는 짧은 장식이다.
ctx.box("Fringe",(.035,-.0207,.010),(.002,.00030,.00036),"#244746")
ctx.bind("Fringe","Pivot")
if any(p["id"]=="Panel" for p in plan["stages"][0]["parts"]):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import face_fixture
    face_fixture.build(ctx)
bpy.context.view_layer.update()
gaze.check(ctx)
for x,y,b in [(7,-6,0.),(0,0,.5),(0,0,1.),(0,0,0.)]:
    gaze.apply(ctx,x,y,b)
    bpy.context.view_layer.update()
    assert abs(ctx.objects["MaskL"].data.shape_keys.key_blocks["Close"].value - (b==1.)) < 1.e-5
bpy.ops.wm.save_as_mainfile(filepath=str(home/"candidate.blend"))
bpy.ops.export_scene.gltf(filepath=str(home/"asset.glb"),export_format="GLB",export_animations=False,
                          export_morph=True, export_morph_normal=True, export_extras=True, export_skins=True)

# 저장된 정상 시편은 그대로 둔다. 별도 메모리에서 앞쪽 일부가 볼록한 비구면을 대조한다.
from copy import deepcopy
from scripts.appearance.glb import GLB
from scripts.gaze.probe import measure

fixture = GLB(home/"asset.glb")
bad = deepcopy(plan["gaze"])
bad["eyes"]["L"]["shape"] = "profile"
piece = fixture.parts["BallL"][0]
piece.xyz = piece.xyz.copy()
p = piece.xyz
bump = np.maximum(0., 1.-((p[:,0]-.035)**2+(p[:,1]-.0027)**2)/.0016**2)**2
p[:,2] += .00165*bump*(p[:,2]>.02)
fault = measure(fixture, bad)
crossings = {tuple(row["input"]): row["eyes"]["L"]["crosses"] for row in fault["rows"]}
assert not crossings[0,0,1] and not crossings[0,0,0], "중립 전후 대조 조건 오류"
assert crossings[0,-7,1] and crossings[-16,-7,1] and crossings[0,0,.875], "끝각·중간 폐안 관통을 놓쳤습니다."
assert not fault["passed"] and any("교차" in text for text in fault["failures"])
if "Fill" in fixture.parts:
    face_fixture.verify_interference(GLB(home/"asset.glb"),plan)
