"""같은 원화를 쓴 독립 전신 시범과 선행 인계를 한 곳에서 새로 촬영한다."""
from pathlib import Path
from base64 import b64encode
import json
import tempfile

from scripts.base import ROOT,need,read,sha,safe
from scripts.appearance import runtime,motion
from scripts.appearance.contract import selection
from scripts.appearance.glb import GLB
from . import assets,face_sweep,nape


# 각 구도는 신체 양쪽을 비교할 수 있게 쌍으로 둔다.
CASES=(("정면",0,"worn","neutral"),("왼 사선",45,"worn","neutral"),("오른 사선",-45,"worn","neutral"),
       ("안와 +69°",69,"base","neutral"),("안와 −69°",-69,"base","neutral"),
       ("측면",90,"base","neutral"),("반대 측면",-90,"base","neutral"),
       ("민머리",0,"base","neutral"),("볼 +45°",45,"base","neutral"),("볼 −45°",-45,"base","neutral"),
       ("개구",45,"worn","open"),("미소",-45,"worn","smile"),("웃는 눈",25,"worn","laugh"),
       ("눈 감기",60,"base","closed"))


def control(folder,g,directory,camera,size, *, rear=None):
    plan=read(folder,"plan.json")
    states,_=selection(plan,read(folder,"appearance.json"))
    poses,_=face_sweep.settings(g,plan)
    shots=[]
    series=CASES+nape.VIEWS if rear else CASES
    for i,(label,angle,wear,pose) in enumerate(series):
        nodes=sorted(g.parts[n][0].node for n in states[wear])
        need(nodes and (pose in poses or isinstance(pose,int)),"전후에 같은 가동·피부가 필요합니다.")
        frame=nape.pose_at(g,pose) if isinstance(pose,int) else poses[pose]
        center=rear["camera"] if i>=len(CASES) else camera[0]
        shots.append(dict(id=f"pair_{i:02d}",category="face",state=wear,nodes=nodes,track=True,
                          center=center,span_m=camera[1],distance_m=None,vfov=35.,elevation=-18 if label=="아래에서" else 0,
                          yaw=angle,channel="pbr",ibl_rotation=90.-angle,**frame))
    directory.mkdir()
    result=runtime.invoke(dict(action="capture",asset=str(g.path),hash=g.sha,verify_accessors=[],
                               size=size,dest=str(directory),shots=shots),timeout=820)
    need(not result.get('errors') and not result['validation']['issues']['numErrors'],"전후 비교 렌더러 오류")
    rest={name:motion.extrema(g.surface(name)[0]) for name in g.parts} if rear else None
    photos=[]
    for shot,actual in zip(shots,result['frames'],strict=True):
        f=safe(directory,shot['id']+'.png',file=True)
        need(actual['id']==shot['id'] and actual['sha256']==sha(f)
             and motion.sample(g,shot|actual,rest)['matched'],"전후 표정·시점·파일 확인 실패")
        photos.append(b64encode(f.read_bytes()).decode('ascii'))
    return dict(asset=g.sha,photos=photos)


def create(folder,glb):
    record=read(folder,"reference/lineage.json")
    older,_,_,file=assets.delivery(record['source_body_job'])
    need(older!=folder and sha(file)==record['source_body_glb'],"이식 전 원형의 인계 지문 확인")
    for k,v in record['files'].items():
        need(sha(safe(folder,'reference/'+k,file=True))==v,"이식 입력 파일이 변경됐습니다.")
    def source_ids(root):
        records=read(root,'reference_manifest.json')['sources']
        return [(s['sha256'],s['size'],s['exif_orientation'])for s in records]
    need(source_ids(folder) and source_ids(folder)==source_ids(older),"전신 비교의 원화·해상도가 다릅니다.")
    plan=read(folder,"plan.json")
    need(plan["integration"]["face_skin"] in glb.parts,"전신 두상 역할 확인")
    cfg=read(folder,"appearance.json")["face"]
    x,y,z=cfg["center_m"]
    camera=([x,z,-y],cfg['span_m'])
    previous=GLB(file)
    rear=None
    if (folder/"source/nape.json").is_file():
        rear=nape.compare(folder,previous,glb)
        need(not rear["release"]["review"],"뒷목 곡면에 재검토 구간이 남았습니다. "+str(rear['release']))
        need(max(abs(row[1]-ref[0])for row,ref in zip(rear['center_mm'],read(folder,"source/nape.json")["skin_mm"],strict=True))<.15,
             "원형의 뒷목 표본이 이전 GLB와 다릅니다.")
    with tempfile.TemporaryDirectory(dir=ROOT/"runtime/transient",prefix="portrait-")as d:
        rows=[control(root,g,Path(d)/str(i),camera,768,rear=rear)
              for i,(root,g) in enumerate(((older,previous),(folder,glb)))]
    payload=dict(cases=CASES,samples=rows,width_mm=round(camera[1]*1000,3),title=read(folder,'source/optics.json')['title'])
    if rear:
        payload.update(cases=CASES+nape.VIEWS,nape=rear,first_nape=len(CASES))
    text=Path(__file__).with_suffix(".html").read_text("utf8")
    return text.replace("%%PROOF%%",json.dumps(payload,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c"))
