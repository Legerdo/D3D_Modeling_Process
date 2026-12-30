"""실제 검토판의 교환본을 중립 표정으로 한 바퀴 촬영한다. 중간 프레임은 남기지 않는다."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from scripts.base import ROOT, need, read, safe, sha
from . import assets, film, movement


def angle(frame):
    """24 fps, 15초. 양 사선을 0.5도씩 찍고 뒷면으로 부드럽게 가속한다."""
    if not isinstance(frame,int) or not 0<=frame<360:
        raise ValueError("얼굴 회전 범위는 0~359입니다.")
    if frame>180:
        return -angle(360-frame)
    guide=((0,0,1.),(18,18,1.),(30,27,.5),(102,63,.5),(126,90,5/3),(180,180,5/3))
    for (a,lo,v0),(b,hi,v1) in zip(guide,guide[1:]):
        if a<=frame<=b:
            t=(frame-a)/(b-a)
            return round(lo+(hi-lo)*(3-2*t)*t*t+(b-a)*t*(1-t)*((1-t)*v0-t*v1),6)
    raise ValueError("얼굴 회전 구간 누락")


def render(folder,glb,report,work,frames=None):
    config=read(folder,"appearance.json")
    region=config["face"]
    x,y,z=region["center_m"]
    recipe=dict(hash=report["asset"],rows=[dict(yaw=angle(i))for i in range(360)],
                turn=dict(center=[x,z+.032*region["span_m"],-y],span=.865*region["span_m"]),
                title=read(folder,"source/optics.json")["title"])
    return film.record(folder,glb,report,work,recipe,frames)


def export(key):
    """검증된 GLB와 이동 검토판을 같은 지문으로 묶어 한 개의 무음 영상만 제공한다."""
    job,_,_,glb=assets.delivery(key)
    report=read(job,"Review/report/motion.json")
    need(report["asset"]==sha(glb) and report["conform"],"검토한 GLB가 아닙니다.")
    ffprobe=shutil.which("ffprobe")
    need(ffprobe,"동영상 확인에는 ffprobe가 필요합니다.")
    temp=safe(ROOT,"runtime/transient")
    temp.mkdir(parents=True,exist_ok=True)
    directory=safe(ROOT,"projects/_checks/comparisons")
    directory.mkdir(parents=True,exist_ok=True)
    dest=safe(directory,job.parent.name+"-Face-"+report["asset"][:10]+".mp4")
    need(not dest.exists(),"같은 파일명으로 저장된 얼굴 영상이 있습니다.")
    with tempfile.TemporaryDirectory(dir=temp,prefix="orbit-")as d:
        work=Path(d)
        receipt=render(job,glb,report,work)
        src=work/"Motion.mp4"
        scan=subprocess.run([ffprobe,"-v","error","-count_frames","-show_streams","-of","json",str(src)],
                            check=True,capture_output=True,timeout=180)
        stream,=json.loads(scan.stdout)["streams"]
        need(stream["codec_name"]=="h264" and stream["pix_fmt"]=="yuv420p" and stream["width"]==1920
             and stream["height"]==1080 and int(stream["nb_read_frames"])==360
             and stream["r_frame_rate"]=="24/1" and abs(float(stream["duration"])-15.)<.001,
             "얼굴 회전 해상도·시간·프레임 불일치")
        need(receipt["hash"]==report["asset"]==sha(glb),"촬영 중 교환본 변경")
        digest=sha(src)
        # 같은 이름의 외부 결과물은 덮어쓰지 않는다.
        with dest.open("xb")as out, src.open("rb")as source:
            shutil.copyfileobj(source,out)
        need(sha(dest)==digest,"촬영 결과 지문 불일치")
    return dict(**receipt,job=job.name,seconds=15,video=digest,file=dest.relative_to(ROOT).as_posix())
