"""기존 동작 검토판의 GLB 재생기와 카메라, 시선 셰이더를 공유하는 표준 동작 화면."""
import base64
import gzip
import html
import json
from pathlib import Path

from scripts.appearance.contract import selection
from scripts.appearance.glb import GLB
from scripts.base import need
from .movement import _shared

HERE=Path(__file__).parent
RIG=["Root","pelvis","head","spine_01","spine_02","spine_03","neck_01"]+[
    name+"_"+side for name in ("thigh","calf","foot","ball","clavicle","upperarm","lowerarm","hand")
    for side in ("l","r")]


def describe(asset,plan,cfg,*,projected=None):
    g=projected if projected is not None else GLB(asset)
    need(g.path==Path(asset),"손 시험에 다른 교환 파일을 지정했습니다.")
    nodes={n.get("name"):i for i,n in enumerate(g.nodes)}
    if len(g.doc.get("skins",[]))!=1 or not set(RIG)<=nodes.keys():
        return None
    states,_=selection(plan,cfg)
    visible={str(rows[0].node):part for part,rows in g.parts.items()}
    if any(g.nodes[int(n)].get("skin")!=0 for n in visible):
        return None
    names=[a.get("name") for a in g.doc.get("animations",[])]
    need(len(names)==len(set(names)) and all(names),"재생할 GLB의 동작 이름이 없거나 중복됩니다.")
    fingers={f"{digit}_0{i}_{s}" for digit in ("thumb","index","middle","ring","pinky")
             for s in ("l","r") for i in (1,2,3)}
    supports_hands=any(p.skin and fingers.issubset(p.skin[2]) for ps in g.parts.values() for p in ps)
    return dict(asset=g.sha,size=asset.stat().st_size,nodes=visible,native=names,supports_hands=supports_hands,
                bones={k:nodes[k] for k in RIG},worn=states["worn"],base=states.get("base",states["worn"]),
                height=max(float(g.surface(k)[0][:,1].max()) for k in states["worn"]),
                face=(cfg.get("face") or {}).get("center_m",[0,0,1.6]),name=plan["name"],seat=.45)


def hand_shader(shader, *, standard=False):
    """손을 볼 때만 근처 피부를 그린다. 원래 전신 조명과 카메라는 유지한다."""
    original="(.845+.17*smoothstep(-.46,.72,l))"
    full="(.57+.47*smoothstep(-.55,.82,l))" if standard else original
    shader=shader.replace("out vec3 normal;","out vec3 normal,relative;uniform vec3 handAnchor;")
    shader=shader.replace("vec3 q=camera*", "relative=pos-handAnchor;vec3 q=camera*")
    shader=shader.replace("in vec3 normal;", "in vec3 normal,relative;uniform float handRadius;")
    shader=shader.replace("vec4 c=rgba*", "if(handRadius>0.&&length(relative)>handRadius)discard;vec4 c=rgba*")
    shader=shader.replace('"cutoff","clay"', '"cutoff","clay","handRadius","handAnchor"')
    need(original in shader and "relative=pos-handAnchor" in shader and '"handRadius"' in shader,
         "공용 손 셰이더의 위치·조명 연결을 확인하세요.")
    return shader.replace(original,"(handRadius>0.?(.30+.79*max(0.,l)):"+full+")")


def renderer():
    src=(HERE/"movement.js").read_text("utf8")
    def part(a,b):
        i=src.index(a)
        return src[i:src.index(b,i+len(a))]
    prefix=src[:src.index("// @shared")]
    util=part("function multiply(","function singleAxis(")
    pose=part("function pose(","function joint(")
    pose=pose.replace("if(state.axis>=0)singleAxis(nodes);","if(!rest&&demo)applyDemo(nodes);")
    need("applyDemo(nodes)" in pose,"동작판의 리그 인터페이스 변경")
    view=part("function joint(","function repaint(")
    need("if(!showPiece(p,view))continue;" in view,"손 확대와 전신 부품 구분 확인")
    need("drawProp(" in view and "oppositeHand(" in view and "u.handAnchor" in view,"파지 화면 연결 실패")
    need(all(s in view for s in ["handPixels(", "handCamera(", "handCenter(", "fingerBones", "syncSkin();"]),
         "손 확대 화면 연결을 확인하세요.")
    boot=part("async function init(){",'    if(location.pathname.includes(')
    shader=hand_shader(_shared(),standard=True)
    return "\n".join([prefix,shader,util,pose,view,boot,"await startPlayer();}",
                       (HERE/"grasp_view.js").read_text("utf8"),
                       (HERE/"hand_view.js").read_text("utf8"),
                       (HERE/"preview_player.js").read_text("utf8")])


def packed(raw):
    return base64.b64encode(gzip.compress(raw,compresslevel=4,mtime=0)).decode("ascii")


def build(room,asset,info,poses,hands=None):
    page=(HERE/"preview_player.html").read_text("utf8")
    data=dict(info,hello="Hello",lens=.74)
    x,y,z=data["face"]
    data["face"]=[x,z,-y]
    payload=json.dumps(data,ensure_ascii=True).replace("<",r"\u003c")
    page=page.replace("@CODE@",renderer()).replace("@CONFIG@",payload)
    page=page.replace("@SOURCE@",packed(asset.read_bytes())).replace("@POSES@",packed(poses.read_bytes()) if poses else "")
    page=page.replace("@HANDS@",packed(hands.read_bytes()) if hands else "")
    page=page.replace("@TITLE@",html.escape(info["name"].replace("_"," ")))
    room.write_text(page,encoding="utf8")
