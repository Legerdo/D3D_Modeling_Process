"""신규 공정을 재현하는 독립 기하 시험. 실제 모델 제작 코드에서는 읽지 않는다.

평행 투영의 기준 사각형은 Pillow로, 움직이는 시험 부품은 Blender로 각각 만든다.
관찰 판정은 생성하지 않는다. 빈 models 폴더에 자동 삽입하지 않는다.
"""
import sys
from pathlib import Path
import argparse
from types import SimpleNamespace

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import environment
from scripts.base import next_folder, safe, write, read, MODELS
environment.use_library()
from PIL import Image,ImageDraw
from scripts.reference import inputs

# 부품 ID, 단계, 그룹, 바깥 치수 x0,y0,z0,x1,y1,z1(cm), 색.
DATA=[
    ("frame","head","Upper",(-38,-34,184,38,34,260),"#306272"),
    ("badge","head","Upper",(8,-38,204,26,-34,230),"#f3bc42"),
    ("column","body","Base",(-15,-14,46,15,14,184),"#718893"),
    ("stand","body","Base",(-52,-40,18,52,40,46),"#234b5c"),
    ("railA","hair","Rails",(-38,-22,260,-24,22,286),"#c15c38"),
    ("railB","hair","Rails",(24,-22,260,38,22,286),"#c15c38"),
    ("panel","clothes","Cover",(-84,-30,97,84,-14,125),"#c35644"),
    ("pin","clothes","Cover",(-7,-33,103,7,-30,119),"#ffe071"),
]
GROUPS={"head":{"Upper"},"doll":{"Base","Upper"},"look":{"Base","Upper","Rails","Cover"}}
FACES=("front","side","back","top")
SIZE=320

def camera(level,direction):
    zoom=2 if level=="head" else 1
    z=222 if level=="head" else 160
    return dict(yaw={"front":0,"side":-90,"back":180,"top":0}[direction],
                elevation=90 if direction=="top" else 0,
                target_m=[0.,0.,z/100],span_m=SIZE/(zoom*100),distance_m=None)

def project(level,direction,p):
    k=2 if level=="head" else 1
    x,y,z=p
    z-=222 if level=="head" else 160
    u,v={"front":(x,z),"side":(-y,z),"back":(-x,z),"top":(x,y)}[direction]
    return [SIZE//2+k*u,SIZE//2-k*v]

def drawing(level,direction):
    groups=set(GROUPS[level])
    if direction=="top":
        groups.discard("Cover")
    def depth(row):
        a,b,c,d,e,f=row[3]
        return {"front":-(b+e),"side":-(a+d),"back":b+e,"top":c+f}[direction]
    img=Image.new("RGBA",(SIZE,SIZE))
    draw=ImageDraw.Draw(img)
    for name,_,group,box,color in sorted(DATA,key=depth):
        if group not in groups:
            continue
        a,b=project(level,direction,box[:3])
        c,d=project(level,direction,box[3:])
        draw.rectangle((min(a,c),min(b,d),max(a,c)-1,max(b,d)-1),fill=color)
    return img

def make_sheets(out):
    files=[]
    views=[]
    for number,rows in enumerate((("head","look"),("doll",)),1):
        page=Image.new("RGBA",(SIZE*4,SIZE*len(rows)))
        for row,level in enumerate(rows):
            for column,direction in enumerate(FACES if number==1 else ("front","back","top","side")):
                img=drawing(level,direction)
                x,y=SIZE*column,SIZE*row
                page.paste(img,(x,y))
                key=level+"_"+direction
                off=key=="look_top"
                marks=[]
                if direction=="front":
                    name={"look":"panel","doll":"stand","head":"frame"}[level]
                    elem=next(item for item in DATA if item[0]==name)
                    marks.append(dict(id=name+"Mark",xy=project(level,direction,elem[3][:3]),basis_px=152 if level=="head" else 268,stage=elem[1]))
                views.append(dict(id=key,level=level,direction=direction,crop=[x,y,SIZE,SIZE],image=number,
                                  mask={"mode":"alpha"},camera=camera(level,direction),pose="rest",
                                  show=[] if off else sorted(GROUPS[level]),hide=["Cover"] if off else [],restore=["Cover"] if off else [],
                                  note="위에서만 가림판을 분리한 그림" if off else "시험표의 해당 부품군만 표시",
                                  landmarks=marks))
        p=out/("입력 시험 %d.png"%number)
        page.save(p)
        files.append(str(p))
    return files,views

def quality_plan(p,views):
    # 두 시트의 같은 프레임을 두 길이로 비교한다. 시험용 도형에만 해당하는 치수다.
    for v in views:
        if v["id"] in ("head_front","look_front"):
            for name,x in (("badgeStart",8),("badgeEnd",26)):
                v["landmarks"].append(dict(id=name,xy=project(v["level"],"front",(x,-38,204)),
                                           basis_px=76 if v["level"]=="head" else 38,stage="head"))
    links=[]
    for key,view in (("zoom","head"),("base","doll")):
        segs=[]
        for feature,x in (("width",(38,-34,184)),("height",(-38,-34,260))):
            def ends(level):
                return [project(level,"front",pt) for pt in ((-38,-34,184),x)]
            segs.append(dict(id=feature,a=ends("look"),b=ends(view)))
        links.append(dict(id=key,views=["look_front",view+"_front"],segments=segs,
                          decision="프레임의 가로와 높이를 각각 원본 격자에서 대조했다."))
    details=[]
    for key,view,stage,box in (("alone","head_front","head",[164,132,60,76]),
                               ("installed","look_front","hair",[158,81,38,45])):
        details.append(dict(id=key,view=view,stage=stage,focus="금색 표식 폭과 가장자리, 다른 조각의 가림",
            box=box,spans=[dict(id="width",axis="x",offsets=[16,20,24],max_error_px=1,
                                rgb=[[210,150,20],[255,220,110]])],
            distances=[dict(id="spacing",points=["badgeStart","badgeEnd"],max_error_px=1)]))
    p["quality"].update(author="기하 시험 담당",audit_mode="recheck",audit_note="독립 인상 평가 대상이 없는 합성 기하 시험",
        sources=[dict(image=1,role="appearance",use="표식과 외장 배치",exclude="여백"),
                 dict(image=2,role="structure",use="기둥 연결부와 받침",exclude="외피 생략 상태")],
        alignment=links,details=details,
        surfaces=[dict(id="hinge",mode="segmented",parts=["column","frame"],bones=["tilting"],
                       why="서로 다른 강체가 피벗으로 이어진 경계를 확인한다.")],
        fits=[dict(id="frontCover",inside=["column"],shell=["pin"],bones=["base"],
                   why="전면판 위 단추와 기둥의 간격",path_note="전면 고정부이며 통과하는 축이 없다.")])


def make_job(name):
    path=next_folder(safe(ROOT,".work/fixtures"),"g")
    files,views=make_sheets(path)
    before=set(MODELS.iterdir()) if MODELS.exists() else set()
    inputs.initialize(SimpleNamespace(name=name,kind="character",rig=True,date=None,images=files))
    jobs=set(MODELS.iterdir())-before
    assert len(jobs)==1
    job=next(iter(jobs))
    p=read(job,"plan.json")
    p.update(scope="기하 시험용 조립체로 다섯 단계와 가동을 확인한다.",primary="look_front",
             scale_note="설계 단위 cm, Blender 좌표 m. 전신 1 cm/px, 상부 상세 0.5 cm/px.",
             sources_note="모델 렌더에 의존하지 않는 정수 격자의 정면·측면·후면·상면 두 시트.",
             probes=["tilt"],clearance=[["frame","panel"],["stand","panel"]],views=views)
    quality_plan(p,views)
    for s in p["stages"]:
        sid=s["id"]
        level={"head":"head","body":"doll"}.get(sid,"look")
        s["views"]=[v["id"] for v in views if sid=="assembly" or (v["level"]==level and (sid!="hair" or v["direction"]!="top"))]
        if sid=="hair":
            s["regions"]={k:[0,0,SIZE,134] for k in s["views"]}
        s["parts"]=[dict(id=key,group=group,role=key+" · 기하 시험 부품") for key,q,group,_,_ in DATA if q==sid]
        s["checks"]=["shape","relation"] if sid!="assembly" else ["shape","restore","turn","motion","garment","joints"]
        lines=['"""검사용 단면을 실제 독립 메시로 조립한다."""','def build(ctx):']
        for ident,tag,group,box,color in DATA:
            if tag!=sid:
                continue
            center=[(a+b)/200 for a,b in zip(box,box[3:])]
            size=[(b-a)/100 for a,b in zip(box,box[3:])]
            lines.append(f'    ctx.box("{ident}",{center},{size},"{color}")')
            if ident in ("panel","stand","frame"):
                lines.append(f'    ctx.pin("{ident}Mark","{ident}",0)')
        if sid=="head":
            lines.extend(['    ctx.pin("badgeStart","badge",0)','    ctx.pin("badgeEnd","badge",1)'])
        if sid=="assembly":
            lines.extend(['    ctx.skeleton([("base",(0,0,.18),(0,0,1.84),None),("tilting",(0,0,1.84),(0,0,2.86),"base")])',
                '    for key in ctx.objects:',
                '        ctx.bind(key,"tilting" if ctx.parts[key]["group"] in ("Upper","Rails") else "base")',
                '',
                'def pose(ctx,key):',
                '    if key=="tilt":',
                '        ctx.rotate("tilting",(0,16,0))'])
        write(job/"source"/(sid+".py"),"\n".join(lines))
    # 정지 기준, 동작과 표면 응답을 등록한다. 실제 캐릭터의 가동값이 아니다.
    gate=dict(version=1,fps=24,bands={"lower":dict(sections=[dict(mesh="column",rows=[0,1],count=4)])},
              exceptions={},joints={},clips=[])
    for name,ax,ob in (("base",[0,0,1],"column"),("tilting",[0,1,0],"frame")):
        gate["joints"][name]=dict(mode="rigid",reason="조립체의 단일 강체를 판별하는 시험용 축",
              axes=[dict(id=name+"Axis",vector=ax,limit=[-20,20],sample=[-16,0,8,16],images=[0,16])],
              bands=["lower"] if name=="base" else [],witness=[ob],
              view=dict(center=name,angle=[22,4],span=3.85,parts=[row[0] for row in DATA],offset=[0,0,1.2 if name=="base" else -.5]))
    write(job/"joints.json",gate)
    # 앞판이 덮고 있는 기둥은 실제로 가림 뒤에 완성돼 있어야 한다.
    wardrobe=dict(garment=["column"],occluders=["pin","panel"],forbidden=["stand","frame"],
        views=[dict(id="covered",yaw=0,elevation=0,target_m=[0,0,1.11],size=[256,256],span_m=1.,
                    region=[[101,105],[155,105],[155,151],[101,151]]),
               dict(id="oblique",yaw=18,elevation=5,target_m=[0,0,1.11],size=[256,256],span_m=1.,
                    region=[[111,110],[145,110],[145,149],[111,149]])],
        pairs=[["pin","column"]],rings=[dict(id="behind",parts=["column"],center_m=[0,0,1.11],radius_m=.4)],
        seams=[dict(id="closed",mesh="column",rows=[0,1],count=4)],
        poses=[dict(id="still"),dict(id="swivel",rotations=[dict(bone="base",axis=[0,0,1],degrees=-12)])])
    write(job/"clothing.json",wardrobe)
    write(job/"plan.json",p,replace=True)
    for file,body in (("PRODUCTION.md","합성 도면으로 가동부를 시험한다. 외부 형상은 사용하지 않았다."),
                      ("PARTS.md","\n".join("| "+ident+" | "+group+" | "+sid+" | 독립 부품 | 시험 치수(cm) "+str(box)+" | | "+color+" | | |" for ident,sid,group,box,color in DATA)),
                      ("reference/README.md","도면은 독립 계산한 단순 형상이다. 후면과 측면의 열 순서가 다르며 위에서 보이는 가림판만 생략했다.")):
        with (job/file).open("a",encoding="utf8") as fp:
            fp.write("\n"+body+"\n")
    inputs.prepare(job)
    print("검토 대기",job.name)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name")
    make_job(cli.parse_args().name)
