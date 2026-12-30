"""검증된 모델로 일반·확대 동작과 표정 동시 재생 영상을 만든다."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np

from scripts.appearance import runtime
from scripts.appearance.glb import GLB
from scripts.base import need, read, sha, safe, ROOT
from scripts.gaze.states import inspect
from tools.geometry import expressions
from tools.geometry.strides import LENGTHS
from . import assets, gaze_cross, movement

TOTAL=600
FPS=24
HERE=Path(__file__).resolve().parent

# 첫 프레임은 0부터 센다. 경계가 같은 보행의 마지막 표본을 겹쳐 넣지 않는다.
SEQUENCE=(
    ("Orbit","한 바퀴",144,0.,360.),
    ("Walk","걷기",84,19.,66.),
    ("SitStand","앉았다 일어나기",85,54.,96.),
    ("Run","달리기",72,-70.,-28.),
    ("Jump","두 발 점프",43,11.,38.),
    ("Shuffle","셔플",97,-18.,24.),
    ("Hello","인사",75,-13.,4.),
)

# 검사한 프리셋을 안구 각도와 표정 제어값으로 풀어 구간 사이에서 부드럽게 잇는다.
ACTING=(
    (0,"neutral"),(11,"joy"),(24,"joy"),(35,"curious"),(46,"curious"),
    (57,"doubt"),(70,"doubt"),(81,"talkO"),(87,"talkO"),(96,"joy"),
    (108,"joy"),(116,"wink"),(124,"wink"),(134,"joy"),(143,"joy"),
    (154,"talkI"),(164,"talkI"),(179,"curious"),(192,"curious"),(205,"joy"),
    (217,"joy"),(228,"neutral"),(240,"worry"),(249,"worry"),(258,"talkU"),
    (266,"talkU"),(276,"smile"),(287,"smile"),(299,"focus"),(306,"focus"),
    (318,"joy"),(325,"joy"),(337,"tense"),(345,"tense"),(357,"focus"),
    (364,"focus"),(376,"joy"),(384,"joy"),(393,"focus"),(398,"surprise"),
    (405,"surprise"),(411,"laugh"),(418,"laugh"),(428,"joy"),(438,"joy"),
    (447,"wink"),(454,"wink"),(463,"talkI"),(470,"talkI"),(478,"curious"),
    (486,"curious"),(494,"laugh"),(501,"laugh"),(510,"joy"),(518,"joy"),
    (525,"smile"),(535,"smile"),(542,"talkA"),(546,"talkI"),(552,"wink"),
    (558,"wink"),(567,"joy"),(574,"laugh"),(581,"laugh"),(590,"smile"),(599,"smile"))
BLINKS=(29,90,146,202,267,300,351,434,511,532,586)


# 첫 인사는 원래 시선·표정 트랙과 이륙 전환을 전부 보여준다. 신전과 균형은 좌우 한 쌍이다.
ACTIVE=(
    ("Hello","점프 인사",97,-8.,8.),
    ("Orbit","한 바퀴",144,0.,360.),
    ("Walk","걷기",84,19.,66.),
    ("Run","달리기",36,-62.,-23.),
    ("Jump","두 발 점프",43,9.,40.),
    ("SitStand","앉기와 기립",85,48.,86.),
    ("Shuffle","셔플",97,-17.,21.),
    ("Sides","옆구리 신전",81,0.,0.),
    ("Fold","의자와 숙이기",93,22.,75.),
    ("Warrior","좌우 런지",104,-25.,26.),
    ("Balance","한 발 균형",96,15.,-15.),
)
YOGA_START={"Sides":"side_l","Fold":"chair","Warrior":"warrior_l","Balance":"balance_l"}


def check_sequence(steps,count):
    for options in (SEQUENCE,ACTIVE):
        start=0
        if len(options)!=len(steps):continue
        for (name,_,n,*_),row in zip(options,steps,strict=True):
            need(name==row['name'] and start==row['start'] and n==row['count'],"동작 영상 구간 순서·길이 불일치")
            start+=n
        need(start==count,"영상 구간과 실제 길이 불일치")
        return
    raise ValueError("알 수 없는 동작 영상 구간")


def highlights(tracks,hello):
    from tools.geometry.yoga import marks
    locations={v['id']:v['start']-1 for v in marks()}
    steps=[];rows=[]
    for key,label,n,left,right in ACTIVE:
        name=hello if key=="Hello" else "Walk" if key=="Orbit" else "Yoga" if key in YOGA_START else key
        series=tracks[name]['frames']
        if key=="Hello":
            need(len(series)==n and tracks[name]['performance']['passed'],"인사 촬영의 제자리 복귀 또는 도약 미확인")
        if name in LENGTHS:need(len(series)==LENGTHS[name]+1,"전신 영상의 원래 동작 길이가 다릅니다.")
        start=locations[YOGA_START[key]] if key in YOGA_START else 0
        steps.append(dict(name=key,label=label,start=len(rows),count=n))
        for i in range(n):
            t=i/(n-1)
            yaw=left+(right-left)*(t if key=='Orbit'else t*t*(3.-2.*t))
            frame=0 if key=="Orbit" else i%(len(series)-1) if key in ("Walk","Run") else start+i
            need(0<=frame<len(series),"지정 시연이 실제 동작을 벗어납니다.")
            rows.append(dict(chapter=len(steps)-1,clip=name,rest=key=="Orbit",frame=frame,
                             yaw=round(yaw,4),expected=None if key=="Orbit"else series[frame]["hip_mm"],
                             live=key=="Hello"))
    check_sequence(steps,len(rows))
    return steps,rows


def timing(report):
    tracks=report["movements"]
    hello,=[k for k in tracks if k not in LENGTHS]
    if tracks[hello].get("performance",{}).get("hops"):
        return highlights(tracks,hello)
    chapters=[]
    rows=[]
    for key,label,n,a,b in SEQUENCE:
        name=hello if key=="Hello" else "Walk" if key=="Orbit" else key
        length=len(tracks[name]["frames"])
        need((name not in LENGTHS and 2<=length<=n) or
             (name in LENGTHS and length==LENGTHS[name]+1),name+" 영상용 표본 오류")
        chapters.append(dict(name=key,label=label,start=len(rows),count=n))
        for i in range(n):
            t=i/(n-1)
            yaw=a+(b-a)*(t if key=="Orbit" else t*t*(3.-2.*t))
            frame=0 if key=="Orbit" else i%(length-1) if key in {"Walk","Run"} else min(i,length-1)
            expected=None if key=="Orbit" else tracks[name]["frames"][frame]["hip_mm"]
            rows.append(dict(chapter=len(chapters)-1,clip=name,rest=key=="Orbit",frame=frame,
                             yaw=round(yaw,4),expected=expected))
    need(len(rows)==TOTAL and not any(x["clip"]=="Yoga"for x in rows),"영상 구간 오류")
    return chapters,rows


def face_values(pack, frame):
    """모프를 더해서 한도를 넘지 않도록 표정 계수 공간에서 먼저 보간한다."""
    need(0<=frame<TOTAL,"영상 프레임 오류")
    def expression(name):
        if name=="smile":
            v=np.asarray(pack["presets"]["joy"]["v"],float).copy()
            v[:4]=[0,0,0,0]
            v[8:]*=.78
            v[8+pack["order"].index("open")]=.035
            return v
        return np.asarray(pack["presets"][name]["v"],float)
    for (a,left),(b,right) in zip(ACTING,ACTING[1:]):
        if a<=frame<=b:
            u=(frame-a)/(b-a)
            u=u*u*(3.-2.*u)
            x=expression(left)*(1-u)+expression(right)*u
            x[8:]=np.clip(x[8:],0.,1.)
            gap=min(abs(c-frame)for c in BLINKS)
            if gap<3:
                x[2:4]=np.maximum(x[2:4],(1.,.72,.18)[gap])
            return x.tolist()
    raise ValueError("보간 구간 누락")


def add_face(asset,plan,rows):
    gaze=plan["gaze"]
    model=expressions.bind(asset,plan)
    if not model and plan.get("handoff",{}).get("mode")=="active":
        # 눈썹을 고정한 일반형도 등록된 눈·입의 실제 키만 사용한다.
        roles={k:plan["form"]["expressions"][k] for k in expressions.MOUTH if plan["form"]["expressions"].get(k)}
        model=dict(brows={},roles=roles,order=list(roles),folds={},presets={
            k:expressions.resolve(v,gaze["limits_deg"],list(roles)) for k,v in expressions.catalog().items()})
    need(model and {"smile","open"}<=set(model["order"]),"시선과 미소·개구 키가 필요합니다.")
    rig=inspect(asset,gaze)
    signatures={}
    for index,row in enumerate(rows):
        if row.get("live"):
            row["face"]=None
            continue
        # 원래 25초 표정 연기는 유지하고 확장 영상에서만 시연 길이에 맞춰 배치한다.
        frame=index if len(rows)==TOTAL else round((index-ACTIVE[0][2])*(TOTAL-1)/(len(rows)-ACTIVE[0][2]-1))
        values=face_values(model,frame)
        token=tuple(values)
        if token not in signatures:
            delta=gaze_cross.combined(asset,gaze,dict(face=model),
                dict(role="pose",input=values[:3],values=values),rig)
            # 안구·표정 이외의 모프와 동작에서 구운 옷자락 변위는 그대로 둔다.
            _,_,parts=expressions.command(gaze,model,values)
            changes={}
            for part,members in parts.items():
                p=asset.parts[part][0]
                target=delta["weights"][str(p.node)]
                changes[str(p.node)]=[[i,target[i]]for i,k in enumerate(p.targets) if k in members]
            delta["weights"]=changes
            signatures[token]=delta
        row["face"]=signatures[token]
    return dict(eyes=rig[1],presets=sorted({k for _,k in ACTING}),states=len(signatures))


def recipe(folder,glb,report):
    asset=GLB(glb)
    need(report["asset"]==asset.sha and report["conform"] and report["fps"]==FPS,"검증된 24fps 동작이 필요합니다.")
    plan=read(folder,"plan.json")
    optics=read(folder,"source/optics.json")
    chapters,rows=timing(report)
    facial=add_face(asset,plan,rows)
    return dict(hash=asset.sha,chapters=chapters,rows=rows,face=facial,
                title=optics["title"],en=plan["name"].replace("_"," ").upper(),
                tint="#"+optics["palette"][2],fps=FPS)


def record(folder,glb,report,directory,config,frames=None):
    """같은 오프라인 3D 검토 화면과 무음 인코더를 사용한다."""
    config=dict(config)
    html=directory/"motion.html"
    html.write_text(movement.view(folder,glb,report,review=False),encoding="utf8",newline="\n")
    engine=runtime.selected()[0]
    exe=shutil.which("node")
    ffmpeg=shutil.which("ffmpeg")
    need(exe and ffmpeg,"영상 제작에 Node.js와 FFmpeg가 필요합니다.")
    config.update(file=str(html),directory=str(directory),browser=runtime.browser(),frames=frames,
                  ffmpeg=ffmpeg,engine=str(engine))
    process=subprocess.run([exe,str(HERE/"film.mjs")],capture_output=True,
            input=json.dumps(config,allow_nan=False,separators=(",",":")).encode(),timeout=2400,
            env=runtime.clean_env())
    need(process.returncode==0,"동작 영상 제작 오류 "+process.stderr.decode("utf8","replace")[-1390:])
    meta=json.loads(process.stdout)
    need(meta["hash"]==report["asset"] and meta["count"]==(len(frames)if frames else len(config['rows'])),
         "동작 영상의 장면·프레임이 다릅니다.")
    return meta


def _render(folder,glb,report,directory,frames=None):
    config=recipe(folder,glb,report)
    meta=record(folder,glb,report,directory,config,frames)
    return dict(**meta,asset=report["asset"],fps=FPS,chapters=config["chapters"],
                duration=len(config["rows"])/FPS,expressions=config["face"],audio=False)


def encode(folder,glb,report,directory):
    temp=safe(ROOT,"runtime/transient")
    temp.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp,prefix="film-")as p:
        receipt=_render(folder,glb,report,Path(p))
        mp4=Path(p)/"Motion.mp4"
        ffprobe=shutil.which("ffprobe")
        need(ffprobe is not None and mp4.is_file(),"동작 영상 확인 도구 또는 영상 누락")
        result=subprocess.run([ffprobe,"-v","error","-count_frames","-show_streams","-of","json",str(mp4)],
                              check=True,capture_output=True,timeout=180)
        video,=json.loads(result.stdout)["streams"]
        need(video["codec_name"]=="h264" and video["pix_fmt"]=="yuv420p" and
             video["width"]==1920 and video["height"]==1080 and
             int(video["nb_read_frames"])==receipt["count"] and video["r_frame_rate"]==f"{FPS}/1",
             "동작 영상 형식·전체 프레임 불일치")
        need(sha(glb)==report["asset"],"렌더 도중 교환본 변경")
        receipt["video"]=sha(mp4)
        receipt["size"]=mp4.stat().st_size
        os.replace(mp4,directory/"Motion.mp4")
    return receipt

def section(receipt):
    check_sequence(receipt["chapters"],receipt["count"])
    note=("첫 도약 인사는 GLB에 저장한 눈과 입의 동작을 그대로 씁니다. 나머지 구간에는 시연용 표정을 함께 적용했습니다."
          if receipt["count"]!=TOTAL else "표정은 영상을 위해 추가했습니다. 요가는 전신 동작 화면에서 따로 재생합니다.")
    actions="".join(f'<button type="button" data-t="{(item["start"]+.4)/FPS:.5f}">{item["label"]}</button>'
                    for item in receipt["chapters"])
    return f"""<section id="film"><small>전신과 표정 · {receipt["count"]/FPS:g}초</small>
<h2>동작 하이라이트</h2>
<video id="motionFilm" controls playsinline preload="metadata" style="display:block;width:100%;aspect-ratio:16/9;border-radius:12px;background:#162c42" src="Motion.mp4"></video>
<div class="jump" id="seekFilm">{actions}</div>
<style>#seekFilm button{{padding:6px 12px;font:inherit;font-size:14px;font-weight:600;border:0;background:#e8f3f3;color:#124c55;border-radius:8px;cursor:pointer}}#seekFilm button:hover,#seekFilm button:focus-visible{{background:#d4ecee}}</style>
<p>원하는 구간부터 재생할 수 있습니다. 오른쪽은 같은 자세의 얼굴을 앞에서 본 모습입니다. {note} <a href="Motion.mp4">MP4 파일 열기</a></p>
<script>for(const b of document.querySelectorAll('#seekFilm button'))b.onclick=()=>{{
const movie=document.getElementById('motionFilm');
movie.currentTime=Number(b.dataset.t);movie.play().catch(()=>{{movie.controls=true}});
}}</script></section>"""


def with_film(home,receipt):
    need('<section id="film">' not in home and "</header>" in home,"영상 영역이 중복되거나 검토 홈이 없습니다.")
    return home.replace("</nav>",'<a href="Motion.mp4">동작 영상</a></nav>',1).replace(
           "</header>","</header>"+section(receipt),1)


def attach(key,*,trial=None):
    """검증한 인계의 검토판이 이미 있을 때 다른 사진을 재생성하지 않고 영상 하나를 더한다."""
    folder,_,_,glb=assets.delivery(key)
    target=safe(folder,"Review") if trial is None else trial
    if trial is not None:
        from .delivery_trial import validate_destination
        validate_destination(folder,trial)
    report=read(target,"report/motion.json")
    index=safe(target,"checksums.sha256",file=True)
    signature=sha(index)
    before=movement.read_index(target)
    need({"Start.html","Showroom.html","report/motion.json"}<=set(before),"먼저 전신 동작 검토판을 만드세요.")
    existing=("Motion.mp4","report/film.json")
    need(not any(safe(target,q).exists() for q in existing),"기존 영상이 있습니다. 다른 작업과 구분해 주세요.")
    def verify():
        need(sha(index)==signature and before=={n:sha(safe(target,n,file=True))for n in before},
             "검토판이나 동작 파일이 변경되었습니다.")
    verify()
    with tempfile.TemporaryDirectory(dir=ROOT/"runtime/transient",prefix="plate-")as d:
        work=Path(d)
        receipt=encode(folder,glb,report,work)
        (work/"report").mkdir()
        (work/"report/film.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding="utf8")
        body=with_film((target/"Start.html").read_text("utf8"),receipt)
        (work/"Start.html").write_text(body,encoding="utf8",newline="\n")
        values=before.copy()
        for name in (*existing,"Start.html"):
            values[name]=sha(work/name)
        record="".join(f"{values[n]}  {n}\n"for n in sorted(values))
        (work/index.name).write_text(record,encoding="utf8",newline="\n")
        verify()
        need(not any(safe(target,q).exists()for q in existing),"이름이 겹치는 별도 작업입니다.")
        original=(target/"Start.html").read_bytes()
        done=[]
        try:
            for name in (*existing,"Start.html",index.name):
                os.replace(work/name,safe(target,name))
                done.append(name)
        except OSError:
            if "Start.html"in done and sha(target/"Start.html")==values["Start.html"]:
                (target/"Start.html").write_bytes(original)
            for name in existing:
                if name in done and sha(target/name)==values[name]:
                    safe(target,name,file=True).unlink()
            raise
    return dict(job=folder.name,video=receipt["video"],duration=receipt["duration"],
                frames=receipt["count"],next="collect 뒤 모델 폴더를 검증하세요.")
