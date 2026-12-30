"""완성품 없이 비대칭 눈썹·곡면·입술·장식의 전환을 재현하는 작은 시험 부품."""
from scripts.base import need


def register(skin, g, parts, cfg):
    g["skin"].append("Panel")
    for key in ("Panel","ArcA","ArcB","Slot","Support","Fill"):
        parts.append(dict(id=key, group="Portrait", role="표정 조합 회귀 시험"))
        cfg["face_parts"].append(key)
    for role,name in (("smile","Arc"),("open","Drop"),("corner","Wide"),("thrust","Slide")):
        skin["expressions"].setdefault(role,{}).update({"Slot":[name],"Fill":[name]})
    skin["refinement"]["oral"] = dict(skin="Support",rim=["Slot"],inside=["Fill"])
    skin["closures"] = [dict(id="Middle", upper=dict(part="Slot",vertices=[6,7,8]),
                             lower=dict(part="Slot",vertices=[3,4,5]),
                             max_closed_mm=.1, min_open_mm=4., up=[0.,0.,1.])]


def build(ctx):
    import numpy as np
    from tools.geometry import brows, expressions

    # 머리 원점에 기대지 않는다. 서로 다른 폭과 표본 수로 둥근 표면을 움직인다.
    def depth(x,z):
        return -.037+1.6*x*x+6.*(z-.037)**2

    support = ctx.patch("Panel", [[(x,depth(x,z),z) for x in np.linspace(-.064,.064,33)]
                                for z in np.linspace(.028,.062,13)], "#ebc68c", wrap=False)
    ctx.bind("Panel","Pivot")
    table = {}
    for side,part,left,right,n in (("L","ArcA",.019,.052,2),("R","ArcB",-.046,-.021,1)):
        x = np.linspace(left,right,13)
        z = .042+.002*np.sin(np.linspace(0.,np.pi,len(x)))
        arc = ctx.patch(part,[np.stack([x,depth(x,h)-.0012,h],axis=1) for h in (z,z+.0018)],
                        "#431804",wrap=False)
        along=np.linspace(0.,1.,len(x))
        if side=="R":
            along=along[::-1]
        table[side] = brows.attach(arc,support,side,steps=n,along=np.tile(along,2),falling=.86)
        ctx.bind(part,"Pivot")
    # 중립 접촉 0.08 mm, 가운데 최대 개구 5.08 mm. 명시한 역할 이외의 이름은 추측할 수 없다.
    pts = np.array([(x,-.027,h-.042) for h in (-.002,-.00004,.00004,.002) for x in (-.011,0.,.011)])
    ctx.patch("Support",[[(x,-.025,z) for x in (-.024,.024)] for z in (-.06,-.03)],
              "#ebc68c",wrap=False)
    ctx.bind("Support","Pivot")
    for part,select,faces,color in (("Slot",slice(None),(0,1,6,7),"#682836"),
                                    ("Fill",slice(3,9),(0,1),"#360d26")):
        ob = ctx.mesh(part,pts[select],[(i,i+1,i+4,i+3) for i in faces], color)
        ctx.bind(part,"Pivot")
        ob.shape_key_add(name="Basis",from_mix=False)
        for key in ("Drop","Arc","Wide","Slide"):
            target = pts.copy()
            if key=="Drop":
                target[:6,2] -= np.tile([.001,.005,.001],2)
            elif key=="Arc":
                target[:,2] += np.tile([.002,0.,.002],4)
            elif key=="Wide":
                target[:,0] *= 1.25
            else:
                target[:,1] -= .0002
            block = ob.shape_key_add(name=key,from_mix=False)
            block.data.foreach_set("co",target[select].astype("f4").ravel())
    pack = expressions.prepare(ctx.plan,table)
    need(expressions.apply(ctx,pack,"talkU")==["pucker"],"미지원 입 모프 미표시")
    need(not expressions.apply(ctx,pack,"laugh"),"지원 표정 누락")
    need(abs(ob.data.shape_keys.key_blocks["Drop"].value-.98)<1.e-5,"개구 키 적용 실패")
    need(not expressions.apply(ctx,pack,"neutral"),"중립 복귀 실패")
    for name in ("ArcA","ArcB","Slot","Fill"):
        need(not any(k.value for k in ctx.objects[name].data.shape_keys.key_blocks[1:]),"중립에 변위가 남음")



def verify_interference(model, plan):
    """원래 파일을 유지하고 세 키를 같이 쓸 때만 생기는 입 가림을 메모리에서 재현한다."""
    import numpy as np
    from scripts.form.states import expressions
    from tools.review import oral

    spec = oral.settings(plan,expressions(model,plan))
    fill = model.parts["Fill"][0]
    for key in ("Drop","Wide","Slide"):
        access = fill.targets[key]["POSITION"]
        delta = model.array(access).copy()
        mask = np.abs(fill.xyz[:,0]) < .001
        delta[mask,2] = -.0008
        model.cache[access] = delta
    data = oral.measure(model,spec)
    oral.validate(data,spec)
    failed = [data["rows"][i]["input"] for i,_ in data["cuts"]]
    need(failed and not data["passed"] and all(
        q["open"] and q["thrust"] and q["corner"] for q in failed
    ),"단일·두 키에서는 정상인 입 가림의 결합 조건을 놓쳤습니다.")
    need(any(q["corner"] == 1. and not q["smile"] for q in failed),"완전 당김 교차 누락")
