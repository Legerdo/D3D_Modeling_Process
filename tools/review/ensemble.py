"""검증한 전신 40초 영상을 자르고 같은 시각의 전신·얼굴을 나란히 붙인다."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from scripts.base import ROOT, job, need, read, safe, sha, title_name, write
from .film import ACTIVE, FPS, SEQUENCE, check_sequence

ORDER = tuple(item[0] for item in SEQUENCE)
CAPTIONS = {key:title for key,title,*_ in ACTIVE}
HEIGHT = 1440


def schedule(receipts):
    """인사의 원래 이름과 관계없이 영화에 기록한 장 순서와 경계를 검증한다."""
    need(2 <= len(receipts) <= 7, "한 화면에 비교할 모델 2~7개를 지정하세요.")
    for info in receipts:
        need(info["fps"] == FPS and info["count"] == 960 and info["duration"] == 40.
             and not info["audio"], "무음 40초 전신 영상만 비교할 수 있습니다.")
        check_sequence(info["chapters"],info["count"])
    rows={entry["name"]:entry for entry in receipts[0]["chapters"]}
    result=[]
    position=0
    for key in ORDER:
        row=rows[key]
        result.append(dict(name=key, label=CAPTIONS[key], start=position, count=row["count"],
                           source_start=row["start"]))
        position+=row["count"]
    return result


def sources(models):
    need(2 <= len(models) <= 7 and len(set(n.casefold() for n in models)) == len(models),
         "서로 다른 모델 폴더를 왼쪽부터 2~7개 지정하세요.")
    videos=[]
    for name in models:
        title_name(name)
        location=safe(ROOT,Path("models")/name)
        project=job(name)
        folder=safe(location,"Preview/Review")
        title=title_name(read(project,"source/optics.json")["title"].split(" · ")[0])
        receipt=read(folder,"report/film.json")
        movie=safe(folder,"Motion.mp4",file=True)
        model=safe(location,name+".glb",file=True)
        current=read(project.parent,"current.json")
        need(project.parent.name==name and current["job"]==project.name
             and sha(model)==current["files"][model.name]==receipt["hash"]==receipt["asset"]
             and sha(movie)==receipt["video"] and movie.stat().st_size==receipt["size"],
             "영상과 GLB가 같은 인계에서 만들어졌는지 확인하세요. "+name)
        videos.append((name,title,movie,receipt))
    return videos


def dimensions(count):
    # 7명 기준 3840픽셀이다. 소수의 인물을 크게 늘리지 않고 가운데에 맞춘다.
    return max(2480,74+538*count),HEIGHT



hd='0x112A3A'
muted='0xADCAD3'
light='0xF2F9F9'
aqua='0x78E3CE'
line='0x2D495B'
def txt(title,x,y,size,fg=light,font='malgunbd'):
    return fr"drawtext=fontfile='C\:/Windows/Fonts/{font}.ttf':text='{title}':fontsize={size}:fontcolor={fg}:x={x}:y={y}"
def box(x,y,w,h,c):
    return f'drawbox=x={x}:y={y}:w={w}:h={h}:c={c}:t=fill'
def render(ffmpeg,videos,chapters,k,dest):
    row=chapters[k]
    n,t=row["count"],row["source_start"]
    width,height=dimensions(len(videos))
    args=[ffmpeg,'-hide_banner','-nostdin','-n','-v','error','-filter_complex_threads','4']
    for _,_,movie,_ in videos:
        args.extend(['-threads','2','-ss',f'{t/24.:.9f}','-i',str(movie)])
    duration=f'{n/24.:.10f}'
    filters=[f"color=c={hd}:size={width}x{height}:rate=24:d={duration},format=yuv420p[base0]"]
    fields=[txt("D3D   /   STUDIO",48,49,39,aqua,'consolab'),box(422,42,2,57,line),txt("전신 동작과 표정",464,36,55),
            txt(f"F6     /     {len(videos)} CHARACTERS     /     24 FPS",width-1226,53,31,muted,'consola'),
            box(width-388,45,2,50,line),txt(f'0{k+1}    /    07',f'{width-57}-text_w',49,37,aqua,'consolab'),box(48,131,width-96,2,line)]
    for j,(name,title,movie,spec) in enumerate(videos):
        # 한 번 디코딩한 영상의 몸·표정 두 구역을 같은 프레임으로 붙인다.
        x=(width-538*len(videos)+22)//2+j*538
        filters.append(f'[{j}:v]trim=end_frame={n},setpts=PTS-STARTPTS,split=2[b{j}][a{j}]')
        filters.append(f'[b{j}]crop=888:964:106:0,scale=516:560:flags=lanczos,setsar=1[body{j}]')
        filters.append(f'[a{j}]crop=728:588:1120:200,scale=516:416:flags=lanczos,setsar=1[face{j}]')
        filters.append(f'[base{j}][body{j}]overlay={x}:242:shortest=1[mid{j}]')
        filters.append(f'[mid{j}][face{j}]overlay={x}:816:shortest=1[base{j+1}]')
        size=min(43,490//len(title))
        fields.extend([txt(title,f'{x+258}-text_w/2',163,size),
               box(x,242,86,90,hd),txt(f'0{j+1}',x+17,265,40,aqua,'consolab')])
    fields.append(box(48,1274,width-96,2,line))
    stride=(width-74)//len(chapters)
    for j,part in enumerate(chapters):
        title=part["label"]
        x=48+j*stride
        center=x+(stride-22)//2
        if j==k:
            fields.extend([box(x,1303,stride-22,89,aqua),txt(title,f'{center}-text_w/2',1321,41,hd)])
        else:
            fields.append(txt(title,f'{center}-text_w/2',1325,37,muted))
    filters.append(f'[base{len(videos)}]'+','.join(fields)+',format=yuv420p[out]')
    args+=['-filter_complex',';'.join(filters),'-map','[out]','-an','-sn','-dn','-map_metadata','-1','-frames:v',str(n),
           '-c:v','libx264','-threads','5','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-r','24','-video_track_timescale','24000','-bf','0','-movflags','+faststart',str(dest)]
    subprocess.run(args,check=True,timeout=963)


def verify(probe,path,size,frames):
    data=subprocess.check_output([probe,"-v","error","-count_frames","-show_streams",
                                  "-of","json",str(path)],timeout=210)
    streams=json.loads(data)["streams"]
    need(len(streams)==1 and streams[0].get("codec_type")=="video","무음 영상만 사용합니다.")
    s=streams[0]
    need(s["codec_name"]=="h264" and s["pix_fmt"]=="yuv420p"
         and (s["width"],s["height"])==size and s["r_frame_rate"]==str(FPS)+"/1"
         and int(s["nb_read_frames"])==frames and abs(float(s["duration"])-frames/FPS)<.003,
         "영상 구도·프레임·길이 불일치 "+path.name)


def create(models,name="Ensemble"):
    """인계 폴더는 읽기 전용으로 사용한다. 검토용 비교판과 지문은 덮어쓰지 않는다."""
    title_name(name)
    videos=sources(models)
    chapters=schedule([r for _,_,_,r in videos])
    frames=sum(c["count"] for c in chapters)
    size=dimensions(len(videos))
    directory=safe(ROOT,"projects/_checks/comparisons")
    directory.mkdir(parents=True,exist_ok=True)
    movie=safe(directory,name+".mp4")
    ledger=safe(directory,name+".json")
    fg,probe=shutil.which("ffmpeg"),shutil.which("ffprobe")
    need(fg and probe,"비교 영상을 확인하려면 FFmpeg와 FFprobe가 필요합니다.")
    record=dict(version=1,renderer=sha(Path(__file__)),chapters=chapters,fps=FPS,frames=frames,
                width=size[0],height=size[1],audio=False,
                sources=[dict(name=n,title=t,model=q["asset"],video=q["video"])for n,t,_,q in videos])
    def summary(reused):
        return dict(movie=movie.relative_to(ROOT).as_posix(),frames=frames,fps=FPS,
                    sha256=record["sha256"],reused=reused)
    if ledger.exists():
        old=read(directory,ledger.name)
        need(old==dict(record,sha256=old.get("sha256")) and movie.is_file()
             and sha(movie)==old["sha256"], "보존된 비교판과 다릅니다. --name으로 새 이름을 지정하세요.")
        verify(probe,movie,size,frames)
        record["sha256"]=old["sha256"]
        return summary(True)
    for _,_,path,q in videos:
        verify(probe,path,(1920,1080),q["count"])
    scratch=safe(ROOT,"runtime/transient")
    scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch,prefix="ensemble-")as temp:
        stage=Path(temp)
        parts=[]
        for i,chapter in enumerate(chapters):
            path=stage/f"chapter-{i}.mp4"
            render(fg,videos,chapters,i,path)
            verify(probe,path,size,chapter["count"])
            parts.append("file "+path.name+"\n")
        index=stage/"list.txt"
        index.write_text("".join(parts),encoding="utf8")
        result=stage/"motion.mp4"
        subprocess.run([fg,"-v","error","-nostdin","-f","concat","-safe","1","-i",str(index),
                        "-map","0:v:0","-c:v","copy","-an","-map_metadata","-1","-metadata",
                        "title=D3D · 전신 동작과 표정","-video_track_timescale","24000",
                        "-movflags","+faststart",str(result)],check=True,timeout=300)
        verify(probe,result,size,frames)
        need(videos==sources(models),"제작 중 원본 인계가 변경되었습니다.")
        record["sha256"]=sha(result)
        if movie.exists():
            need(sha(movie)==record["sha256"],"기존 영상이 다릅니다. --name으로 새 이름을 지정하세요.")
        else:
            os.link(result,movie)
        write(ledger,record)
    return summary(False)
