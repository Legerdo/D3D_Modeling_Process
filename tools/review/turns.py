"""자세별 전신 회전표. 같은 교환본, 같은 채널, 여덟 구도를 검증한다."""
import json
import shutil
import subprocess
from pathlib import Path

from scripts.base import need, sha
from scripts.appearance import runtime
from tools.geometry.strides import LENGTHS
from tools.geometry.yoga import marks


def plan(report):
    old=next(n for n in report["movements"] if n not in LENGTHS)
    actions={}
    def post(group,name,frame,label,body="worn",portrait=False):
        actions.setdefault(group,[]).append(dict(action=name,frame=frame,title=label,mode=body,portrait=portrait))
    hops=report["movements"][old].get("performance",{}).get("hops")
    event=hops[0]["peak"] if hops else round(len(report["movements"][old]["frames"])*.45)
    for name,frame,label in ((old,event,"점프 인사" if hops else "인사"),
            ("Walk",1,"걷기"),("Walk",8,"지지"),("Run",6,"달리기"),("Run",14,"무릎 회수"),
            ("SitStand",19,"앉기"),("SitStand",42,"착석"),("SitStand",55,"기립 전환")):
        post("walking",name,frame,label)
    for name,frame,label in (("Jump",10,"도약 준비"),("Jump",20,"두 발 점프"),("Jump",29,"착지"),
                         ("Shuffle",7,"러닝맨"),("Shuffle",19,"발 교대"),("Shuffle",43,"셔플 전환"),
                         ("Shuffle",55,"T스텝"),("Shuffle",79,"반대편")):
        post("jump_shuffle",name,frame,label)
    for i,p in enumerate(marks()):
        post(["neck","twist","balance"][i//7],"Yoga",p["frame"],p["label"],portrait=False)
    for key,fr,label in ((old,20,"인사"),("SitStand",55,"기립"),("Run",14,"달리기"),
                         ("Shuffle",19,"셔플"),("Jump",29,"착지"),("Yoga",327,"손바닥"),
                         ("Yoga",589,"의자"),("Yoga",785,"균형")):
        post("base",key,fr,label,"base")
    return actions


FOCUS = ((225,241,256), (225,241,256), (306,316,327), (306,316,327))


def capture(html,out,report,*,engine=None,browser=None):
    node=shutil.which("node")
    need(node,"회전표 작성에는 Node.js가 필요합니다.")
    if not engine:
        engine=runtime.selected()[0]
    out.mkdir(exist_ok=True,parents=True)
    detail=dict(frames=FOCUS,title=report.get("title","요가 테스트"))
    request=dict(detail=detail,sha=report["asset"],engine=str(engine),browser=browser or runtime.browser(),
                 file=str(html.resolve()),out=str(out.resolve()),plans=plan(report))
    process=subprocess.run([node,str(Path(__file__).with_suffix(".mjs"))],capture_output=True,
            input=json.dumps(request).encode(),timeout=1440,env=runtime.clean_env())
    need(process.returncode==0,"회전표 작성 오류 "+process.stderr.decode("utf8","replace")[-880:])
    proof=json.loads(process.stdout)
    need(proof["loaded"]["hash"]==report["asset"],"회전표의 GLB 지문이 다릅니다.")
    actual=proof["movementCheck"]
    need({k:v["frames"] for k,v in actual["samples"].items()}==
         {k:len(v["frames"])for k,v in report["movements"].items()},"동작판의 클립 또는 프레임 누락")
    report["playback"]=dict(actual,asset=report["asset"],room=sha(html))
    for result in proof["results"]:
        need(result["rows"]==request["plans"][result["code"]],"선택한 회전 자세 누락")
        for meta,actual in zip(result["rows"],result["frames"],strict=True):
            index=meta["frame"]-1
            xyz=report["movements"][meta["action"]]["frames"][index]["hip_mm"]
            need(len(actual)==8 and all(p[0]==meta["action"] and p[1]==index+1 and
                 max(abs(a*1000.-b) for a,b in zip(p[2:],xyz,strict=True))<.1 for p in actual),
                 "측정과 회전표의 관절 위치가 다릅니다.")
    need(len(proof["results"])==len(request["plans"]),"누락된 회전표")
    for index,p in zip((frame for row in detail["frames"] for frame in row),proof["detail"],strict=True):
        hip=report["movements"]["Yoga"]["frames"][index-1]["hip_mm"]
        need(p[:2]==["Yoga",index] and max(abs(a*1000-b)for a,b in zip(p[2:],hip,strict=True))<.1,
             "응시·손 확대판의 관절 위치 불일치")
    return {**{k:len(v)*8 for k,v in request["plans"].items()},"focus":len(proof["detail"])}
