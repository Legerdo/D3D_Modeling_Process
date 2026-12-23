"""외부 원화 없이 별도 복사본에 한 쌍의 힌지 자료를 준비한다. 자동 승인 없음."""
from pathlib import Path
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True
from base_smoke import setup, command
from scripts.base import read, write
from PIL import Image, ImageDraw

SHAPE = """from math import tau, cos, sin

def build(ctx):
    ctx.skeleton([('mount', (0,0,.2), (0,0,1.), None),
                  ('calf_l', (.48,0,1.), (.48,0,.32), 'mount'),
                  ('calf_r', (-.48,0,1.), (-.48,0,.32), 'mount')])
    for suffix, mid, key in [('l',.48,'Left'),('r',-.48,'Right')]:
        loops = [[(mid+.23*cos(tau*i/24),.23*sin(tau*i/24),.32+.17*j)
                  for i in range(24)] for j in range(9)]
        obj = ctx.patch(key, loops, '#30758b', cap=True)
        def weight(pt, index):
            w=min(1,max(0,(1.34-pt.z)/.68))
            row={'mount':1-w,'calf_'+suffix:w}
            if suffix=='r' and index==102 and LEAK:
                row['calf_l']=.01
                row['mount']-=.01
            return {k:v for k,v in row.items() if v>0}
        ctx.bind(key, weight)
        obj.modifiers[0].use_deform_preserve_volume=False

def pose(ctx, key):
    if key=='flex':
        ctx.rotate('calf_l', (26,0,0))
"""


def prepare(root, label, image, leak=False):
    data = json.loads(command(root, "init", label, str(image), "--kind", "custom", "--rig"))
    folder = root / data["job"]
    p = read(folder,"plan.json")
    p.update(scope="가중치 누출과 모서리 변형을 검수하는 대칭 힌지 시험",
             primary="front", scale_note="1픽셀은 1cm", sources_note="독립 도면", probes=["flex"])
    p["views"] = [dict(id="front", image=1, crop=[0,0,256,256], level="look", direction="front",
                       pose="rest", mask={"mode":"alpha"}, show=[], hide=[], restore=[], landmarks=[], note="양쪽 모두 표시",
                       camera=dict(yaw=0,elevation=0,span_m=2.56,target_m=[0,0,1],distance_m=None))]
    stage = p["stages"][-1]
    stage.update(views=["front"], parts=[dict(id=k,group="Parts",role="연성 힌지") for k in ("Left","Right")])
    p["stages"] = [stage]
    p["quality"].update(author="Codex",audit_mode="recheck",audit_note="인공 도면의 기능 시험. 별도 검토자 없음",
        sources=[dict(image=1,role="structure",use="외곽과 막대 간격",exclude="재질과 광원")],
        alignment_note="한 방향 투영",fit_note="독립 힌지 두 개, 끼워진 부품은 없음",
        details=[dict(id="outer",stage="assembly",view="front",focus="우측 지지대 폭",
                      box=[40,38,80,180],spans=[dict(id="width",axis="x",offsets=[90,110],max_error_px=2)])],
        surfaces=[dict(id="arms",parts=["Left","Right"],mode="continuous",
                       bones=["calf_l","calf_r"],why="각 단면은 한 표면으로 이어진다.")])
    arms = {}
    bands = {}
    for k, key in (("l","Left"),("r","Right")):
        bone = "calf_"+k
        arms[bone] = dict(mode="skin", bands=[key], witness=[key],
            axes=[dict(id="tilt_"+k,vector=[1,0,0],limit=[0,26],sample=[0,13,26],images=[0,26])],
            view=dict(center=bone,offset=[0,0,0],angle=[67,5],span=1.6,parts=[key]))
        bands[key] = {"sections":[{"mesh":key,"count":24,"rows":[2,3,4,5,6]}]}
    arms["mount"] = dict(mode="rigid",reason="공통 바탕 회전",witness=["Left","Right"],
                          axes=[dict(id="base",vector=[0,0,1],limit=[-15,15],sample=[-15,0,15])])
    write(folder/"plan.json", p, replace=True)
    write(folder/"source/assembly.py", SHAPE.replace("LEAK", str(leak)))
    write(folder/"joints.json",dict(version=1,fps=24,joints=arms,exceptions={},bands=bands,clips=[]))
    for file in ["PRODUCTION.md","PARTS.md","VALIDATION.md","reference/README.md"]:
        with (folder/file).open("a",encoding="utf8") as entry:
            entry.write("\n동일 크기 두 지지대. 한쪽 회전 시 정지한 반대편이 밀리는지 양 형식에서 확인한다.\n")
    command(root, "prepare", folder.name)
    print(folder, flush=True)
    return folder


if __name__ == "__main__":
    root = setup(keep=True)
    source = root.parent/"hinge.png"
    tile = Image.new("RGBA",(256,256))
    draw = ImageDraw.Draw(tile)
    for x in [80,176]:
        draw.rectangle((x-23,60,x+22,195), fill="#30758b")
    tile.save(source)
    prepare(root, "Independent", source)
    prepare(root, "CrossInfluence", source, True)
