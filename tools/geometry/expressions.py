"""눈 주변과 입의 조합 예. 입력은 모델별 실제 부품·모프 대응표다."""
import math
import re

from scripts.base import ROOT, need, read
from scripts.gaze.contract import SIDES, drive

from . import brows

MOUTH = ("open","smile","press","corner","pucker","thrust","cheek")
TRACK = re.compile(r"^Brow_In(Rest|Up[1-4]|Down[1-4])_Tail(Rest|Up[1-4]|Down[1-4])_([LR])$")


CYCLE = ("neutral","surprise","worry","glare","closed","doubt","wink","joy","laugh",
         "talkA","talkI","talkU","talkO","talkEnd","neutral")


def mapping(glb):
    """안쪽·꼬리 조형 도구로 만든 키 이름에서 실제 부품과 좌우를 찾는다."""
    def value(name):
        return 0 if name=="Rest" else int(name[-1]) * (1 if name.startswith("Up") else -1)
    result = {}
    for part, pieces in glb.parts.items():
        for key in pieces[0].targets:
            m = TRACK.fullmatch(key)
            if not m:
                continue
            a,b,side = m.groups()
            row = result.setdefault(side,dict(part=part,mapping=[]))
            need(row["part"] == part, "같은 쪽 눈썹의 제어 부품이 둘 이상입니다.")
            row["mapping"].append([key,value(a),value(b)])
    need(len({row["part"] for row in result.values()}) == len(result), "좌우 눈썹은 별도 부품이 필요합니다.")
    for row in result.values():
        keys = row["mapping"]
        n = max(max(abs(a),abs(b)) for _,a,b in keys)
        need(n and {(a,b) for _,a,b in keys} ==
             {(i,j) for i in range(-n,n+1) for j in range(-n,n+1) if i or j}, "눈썹 중간 키 누락")
        row["steps"] = n
        row["mapping"] = [[k,a/n,b/n] for k,a,b in keys]
    return result


def catalog():
    data = read(ROOT,"references/face_poses.json")
    need(data["version"]==1 and data["order"]=="L,R", "표정 예제의 형식 또는 방향 오류")
    return data["presets"]


def resolve(preset, limits, roles):
    """각 모델의 허용 각도와 실제 지원 표정에 맞춰 비율을 바꾼다."""
    x,y = preset["look"]
    left,right = preset["blink"]
    a,b = preset["brows"]
    need(all(math.isfinite(v) and -1 <= v <= 1 for v in (x,y,*a,*b))
         and len(a)==len(b)==2 and 0 <= left <= 1 and 0 <= right <= 1, "표정의 상대 범위 오류")
    need(all(k in MOUTH and 0 <= v <= 1 for k,v in preset["mouth"].items()),"입 제어 범위 오류")
    return dict(label=preset["label"], comment=preset["note"],
                v=[x*limits["right" if x>=0 else "left"],y*limits["up" if y>=0 else "down"],
                   left,right,*a,*b,*[preset["mouth"].get(k,0.) for k in roles]],
                missing=sorted(set(preset["mouth"])-set(roles)))


def channels(g, brow_table, mouth_table, values):
    """좌우 눈을 따로 감고 각 표정의 대상을 함께 움직인다. 등록하지 않은 부품은 건드리지 않는다."""
    x,y,l,r,li,lo,ri,ro,*amounts = values
    result = {}

    def put(part, data):
        target = result.setdefault(part,{})
        need(not set(data)&set(target), "눈썹·눈꺼풀·입 용도의 키가 중복되었습니다. "+part)
        target.update(data)

    for side,b,i,o in zip(SIDES,(l,r),(li,ri),(lo,ro),strict=True):
        x,y,parts = drive(g,x,y,b)
        for part, routes in g["lids"].items():
            if side in routes:
                row = routes[side]
                use = row["blink"]+[v for k,v in row.items() if k!="blink"]
                put(part,{key:parts[part][key] for key in use})
        if side in brow_table:
            data=brow_table[side]
            put(data["part"],brows.weights(data["mapping"],i,o,data["steps"]))
    for (role,entries),amount in zip(mouth_table.items(),amounts,strict=True):
        need(role in MOUTH and 0 <= amount <= 1, "입 제어값 오류")
        for part,keys in entries.items():
            put(part,{name:float(amount) for name in keys})
    return x,y,result


def bind(glb, plan):
    """선택 적용. 격자 키가 없는 인물은 기존 시선 제어만 사용한다."""
    from scripts.form.attachments import actions

    table = mapping(glb)
    if not table:
        return None
    need(set(table)==set(SIDES), "안쪽·꼬리 제어를 쓰려면 양쪽 눈썹을 모두 등록하세요.")
    roles, folds = {}, {}
    for part,items in glb.parts.items():
        p = items[0]
        for key,role in actions(plan,part,p.targets).items():
            if role in MOUTH:
                roles.setdefault(role,{}).setdefault(part,[]).append(key)
        for side in SIDES:
            key="JoyFold_"+side
            if key in p.targets:
                folds.setdefault(side,{})[part]=key
    for part, routes in plan["gaze"]["lids"].items():
        for side,route in routes.items():
            if side in folds and part in folds[side]:
                need(folds[side][part] not in route["blink"], "눈웃음 보정과 감기 키 중복")
    for side, group in table.items():
        part = group["part"]
        need(part not in set(plan["gaze"]["skin"]) | set(plan["gaze"]["lids"]),
             "눈썹이 피부 또는 눈꺼풀과 같은 부품입니다.")
        p = glb.parts[part][0]
        base = dict(zip(p.targets, p.weights, strict=True))
        need(all(base[key] == 0 for key,_,_ in group["mapping"]), part+" 눈썹 중립값 오류")
    for side, bindings in folds.items():
        for part, key in bindings.items():
            p = glb.parts[part][0]
            need(p.weights[list(p.targets).index(key)] == 0 and side in plan["gaze"]["lids"].get(part,{}),
                 "눈웃음 키의 등록 부품 또는 중립값 오류 "+part)
    return prepare(plan, table, roles, folds)


def prepare(plan, table, roles=None, folds=None):
    """가져온 작업의 실제 키 또는 조형 중 등록한 키로 같은 프리셋을 만든다."""
    need(set(table) == set(SIDES), "양안의 눈썹 대응이 필요합니다.")
    if roles is None:
        roles = plan["form"]["expressions"]
    # JSON 정렬·내보내기 순서가 달라도 숫자의 의미를 바꾸지 않는다.
    roles = {k:roles[k] for k in MOUTH if roles.get(k)}
    poses = {k:resolve(p,plan["gaze"]["limits_deg"],list(roles)) for k,p in catalog().items()}
    need(set(CYCLE) <= poses.keys(), "표정 시연에 필요한 자세가 없습니다.")
    return dict(brows=table, roles=roles, order=list(roles), presets=poses, folds=folds or {},
                sequence=list(CYCLE))


def transitions(pack):
    """실시간 재생과 같은 제어 공간에서 중간을 먼저 섞고 격자 가중치는 나중에 계산한다."""
    steps = pack["sequence"]
    for a,b in zip(steps, steps[1:]):
        v,t = (pack["presets"][k]["v"] for k in (a,b))
        yield a+"_"+b, [(x+y)*.5 for x,y in zip(v,t,strict=True)]


def fold(g, pack, target, smile, blink):
    """완전 감기 표본의 실제 가중치와 미소의 곱만 눈웃음에 더한다."""
    if pack:
        for side, value in zip(SIDES,blink,strict=True):
            for part,key in pack["folds"].get(side,{}).items():
                need(side in g["lids"].get(part,{}), "등록된 눈꺼풀만 눈웃음을 적용할 수 있습니다.")
                n = len(g["lids"][part][side]["blink"])
                amount = smile*max(0.,n*value-(n-1))
                need(key not in target.setdefault(part,{}), "눈웃음 보정 키 중복")
                target[part][key] = amount
    return target


def command(g, pack, values):
    roles = {k:pack["roles"][k] for k in pack["order"]}
    x,y,result = channels(g,pack["brows"],roles,values)
    amounts = dict(zip(roles,values[8:],strict=True))
    return x,y,fold(g,pack,result,amounts.get("smile",0.),values[2:4])


def coupled_clearance(minimum, margin, columns):
    """표정별 피부 여유에서 부족한 양을 구한 뒤 한 세로열에 같은 깊이 보정을 배분한다.

    minimum은 (자세, 점) 순서의 부호 있는 피부 거리이고 columns는 작업자가
    대응시킨 윗입술·안쪽 면·아랫입술 점 묶음이다. 입 속으로 들어가는 구강에는 쓰지 않는다.
    """
    import numpy as np
    samples = np.asarray(minimum,dtype=float)
    need(samples.ndim==2 and samples.size and np.isfinite(samples).all()
         and math.isfinite(margin) and margin>=0, "입 주변 깊이 표본 오류")
    raised = np.maximum(0.,margin-samples.min(axis=0))
    marked = set()
    for column in columns:
        ids = list(column)
        need(len(ids)>=2 and all(type(i) is int and 0<=i<len(raised) for i in ids)
             and len(set(ids))==len(ids) and not set(ids)&marked, "입술 깊이 대응점의 중복·누락")
        raised[ids] = raised[ids].max()
        marked.update(ids)
    return raised


def apply(ctx, pack, preset):
    """조형자용 절대 표정. 미지원 역할 목록을 반환하며 필요한 키프레임은 작업자가 정한다."""
    from scripts.gaze.blender import apply as aim
    pose = pack["presets"][preset]
    x,y,layers = command(ctx.plan["gaze"],pack,pose["v"])
    aim(ctx,x,y,0.)
    for name,values in layers.items():
        keys = ctx.objects[name].data.shape_keys.key_blocks
        for key,value in values.items():
            keys[key].value = value
    return list(pose["missing"])
