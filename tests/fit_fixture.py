"""한 장의 정적 사물. 숨은 막음판이 있어도 정면 윤곽과 접촉 수는 그대로인 시험."""
import argparse
import sys
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import environment
from scripts.base import next_folder,safe,write,read,MODELS
environment.use_library()
from scripts.reference import inputs
from PIL import Image,ImageDraw

SOURCE='''def build(ctx):
    from math import sin,cos,tau
    # 위아래 열린 고리의 벽과 띠 양 끝. 안쪽 중심에는 완전히 들어가는 짧은 축이 있다.
    ctx.box("shaft",(0,0,1.1),(.20,.20,.18),"#edc058")
    rings=[[(r*sin(tau*j/64),-r*cos(tau*j/64),z) for j in range(64)]
           for r,z in ((.45,.9),(.45,1.3),(.26,1.3),(.26,.9),(.45,.9))]
    ctx.patch("collar",rings,"#236475",smooth=False)
    ctx.pin("outerEdge","collar",16)
'''


def fixture(name,capped):
    target=next_folder(safe(ROOT,".work/fixtures"),"collar-")
    img=Image.new("RGBA",(256,256))
    ImageDraw.Draw(img).rectangle((83,108,172,147),fill="#236475")
    img.save(target/"ring.png")
    before=set(MODELS.iterdir()) if MODELS.is_dir() else set()
    inputs.initialize(SimpleNamespace(name=name,kind="prop",rig=False,date=None,images=[target/"ring.png"]))
    folder,=set(MODELS.iterdir())-before
    p=read(folder,"plan.json")
    p.update(scope="한 장의 정면도. 고리 외벽과 가려진 축 결합부 확인",primary="front",
             scale_note="1 px는 1 cm",sources_note="외형도에 안쪽 구멍은 보이지 않는다.")
    p["views"]=[dict(id="front",direction="front",level="look",image=1,crop=[0,0,256,256],
                     mask=dict(mode="alpha"),camera=dict(yaw=0,elevation=0,target_m=[0,0,1.1],
                     span_m=2.56,distance_m=None),pose="rest",note="정면에서 고리가 짧은 축을 가린다.",show=[],hide=[],restore=[],
                     landmarks=[dict(id="outerEdge",xy=[173,148],basis_px=90,stage="form")])]
    p["stages"]=[p["stages"][0],p["stages"][-1]]
    for s in p["stages"]:
        s["views"]=["front"]
    p["stages"][0]["parts"]=[dict(id=n,group="Tool",role=r) for n,r in
                                 [("shaft","금색 내부 축"),("collar","열린 안내 고리")]]
    if capped:
        p["stages"][0]["parts"].append(dict(id="cap",group="Tool",role="통로를 막는 결함"))
    p["quality"].update(author="기하 시험 담당",audit_mode="recheck",audit_note="격리된 정적 시험",
        sources=[dict(image=1,role="appearance",use="정면 폭·높이",exclude="보이지 않는 내부 축")],
        alignment_note="정면 하나라 다른 방향의 길이는 대조하지 않았다.",
        details=[dict(id="opening",stage="form",view="front",focus="안내 고리의 폭과 높이",
                      box=[70,95,116,66],spans=[dict(id="width",axis="x",offsets=[18,33,49],max_error_px=1),
                                                dict(id="height",axis="y",offsets=[24,63],max_error_px=1)])],
        surfaces=[dict(id="seat",parts=["collar","shaft"],mode="segmented",bones=[],why="금속 고리와 축을 분리한다.")],
        fits=[dict(id="guide",inside=["shaft"],shell=["collar"]+(["cap"] if capped else []),
                   bones=[],path_m=[[0,0,.7],[0,0,1.5]],why="고리 내부의 축 방향으로 양 끝이 열린다.")])
    source=SOURCE
    if capped:
        source+='    ctx.box("cap",(0,0,1.24),(.44,.44,.01),"#236475")\n'
    write(folder/"source/form.py",source)
    write(folder/"source/assembly.py","def build(ctx):\n    pass\n")
    write(folder/"plan.json",p,replace=True)
    for file,note in [("PARTS.md","외벽 반경 45 cm, 안쪽 26 cm. 금색 축은 중앙에 놓인다."),
                      ("PRODUCTION.md","구멍의 통로와 축 간섭을 구분하는 정적 시험이다."),
                      ("reference/README.md","단일 정면을 정수 격자에서 그렸다. 내부는 설계 치수에 따른다.")]:
        with (folder/file).open("a",encoding="utf8") as fp:
            fp.write("\n"+note+"\n")
    inputs.prepare(folder)
    print("검토 대기",folder.name)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--capped",action="store_true")
    args=parser.parse_args()
    fixture(args.name,args.capped)
