"""실제 GLB를 고정 사선으로 자르고, 같은 표정과 조명에서 볼·턱을 대조한다."""
from base64 import b64encode
import io
import math
import json
from pathlib import Path
import re
import tempfile

import numpy as np
from PIL import Image

from scripts.base import need,read,safe,sha
from scripts.appearance.glb import GLB
from scripts.appearance import runtime
from scripts.gaze.states import inspect
from . import assets,gaze_cross


ANGLES=(-90,-75,-60,-52.5,-45,-39,-34,-30,0,30,34,39,45,52.5,60,75,90)
FINE=np.linspace(-90.,90.,361)
POSES=("neutral","smile","open")
LEVELS=np.linspace(.64,-.36,51)


def trace(points,triangles,levels,angles):
    """삼각형과 수평면이 만나는 점 가운데 화면에서 가장 먼 볼 외곽을 잡는다."""
    tri=points[triangles]
    tri=tri[(tri[:,:,1].max(1)>min(levels))&(tri[:,:,1].min(1)<=max(levels))]
    start=tri.reshape(-1,3)
    end=np.roll(tri,-1,axis=1).reshape(-1,3)
    theta=np.radians(np.abs(angles))
    side=np.where(np.asarray(angles)<0,1.,-1.)
    directions=np.column_stack((side*np.cos(theta),np.zeros(len(angles)),np.sin(theta)))
    result=[]
    for height in levels:
        # 역면과 실제 피부의 감김 방향이 달라도 같은 수준을 비교한다.
        keep=(start[:,1]<=height)&(end[:,1]>height) | (end[:,1]<=height)&(start[:,1]>height)
        need(np.any(keep),"사선에서 확인할 피부 단면이 비어 있습니다.")
        a,b=start[keep],end[keep]
        section=a+(b-a)*((height-a[:,1])/(b[:,1]-a[:,1]))[:,None]
        result.append((section@directions.T).max(0))
    return np.asarray(result).T


def dip(line,levels=LEVELS):
    """높이가 같은 양쪽 표본의 직선보다 안으로 들어간 최대 거리와 위치. 거리 단위는 mm."""
    best=(0.,None,None)
    for k in (4,7,10,13):
        gap=(line[2*k:]+line[:-2*k])*.5-line[k:-k]
        i=int(np.argmax(gap))
        if gap[i]>best[0]:
            best=(float(gap[i]),round(float(levels[i+k]),3),k)
    return dict(mm=round(best[0],4),height=best[1],half_steps=best[2])


def reference(folder,plan,heights,angle):
    """원래 잠근 카메라와 마스크가 모두 있을 때만 도해의 같은 높이 폭을 환산한다."""
    views=[s for s in plan["views"]if s.get("level")=="head" and s.get("pose") in (None,"rest","base","neutral")
           and "camera" in s and s["camera"].get("distance_m") is None
           and abs(s["camera"].get("elevation",0.))<.001
           and abs((s["camera"]["yaw"]-angle+180.)%360.-180.)<.001]
    if len(views)!=1:
        return None
    v=views[0]
    file="masks/"+v["id"]+".png"
    if not (folder/file).is_file():
        return None
    cam=v["camera"]
    with Image.open(safe(folder,file,file=True)) as img:
        mask=np.asarray(img.convert("L"))
    h,w=mask.shape
    need((w,h)==tuple(v["crop"][2:]),"얼굴 마스크 배율이 다릅니다.")
    scale=1000.*cam["span_m"]/max(w,h)
    cx,cy,cz=np.asarray(cam["target_m"])*1000.
    sign=-1 if angle<0 else 1
    theta=math.radians(angle)
    target=math.cos(theta)*cx+math.sin(theta)*cy
    out=[]
    for z in heights:
        i=int(round(h*.5-(z-cz)/scale-.5))
        if not 0<=i<h:
            return None
        pixels=np.flatnonzero(mask[i]>127)
        if not pixels.size:
            return None
        edge=pixels[0] if sign>0 else pixels[-1]+1
        out.append(round(float(sign*((w*.5-edge)*scale-target)),4))
    return out


def _configuration(folder):
    cheek=read(folder,"appearance.json")["cheek"]
    config=read(folder,"source/optics.json")
    w=cheek["iris_dx_m"]
    length=cheek["eye_z_m"]-cheek["mouth_z_m"]
    need(length>0. and w>0.,"눈·입 위치를 확인하세요.")
    pivot=[cheek.get("mid_x_m",0.),cheek["eye_z_m"]-.25*length,.68*w]
    span=max(w*6.1,length*4.45)
    rows=1000.*(cheek["mouth_z_m"]+length*LEVELS)
    return config,pivot,span,rows


def _settings(g,plan):
    controls=plan["gaze"]
    settings=gaze_cross.settings(g,plan,{})
    bones=inspect(g,controls)
    return {role:gaze_cross.combined(g,controls,settings,dict(role=role,input=[0.,0.,0.]),bones)
            for role in POSES}


def outline(g,names,shot,rows,angles=FINE):
    triangles=[]
    points=[]
    count=0
    for name in names:
        for item in g.parts[name]:
            weights=shot["weights"].get(str(item.node))
            p=g.sample(item,dict(zip(item.targets,weights,strict=True))if weights is not None else {},
                       normals=False)[0]
            points.append(p)
            triangles.append(item.triangles.astype(np.int64)+count)
            count+=len(p)
    return trace(np.vstack(points)*1000.,np.vstack(triangles),rows,angles)


def rim_profile(g,skin,ink,state,cheek):
    """피부 외곽보다 앞으로 나온 역면의 급격한 전환을 찾는다. 시점별 가시성은 촬영에서 본다."""
    h=(cheek["eye_z_m"]-cheek["mouth_z_m"])*1000.
    samples=np.linspace(.58,.13,181)
    levels=cheek["mouth_z_m"]*1000.+samples*h
    theta=FINE[(abs(FINE)>=30)&(abs(FINE)<=82)]
    p=outline(g,skin,state,levels,theta)
    q=outline(g,[*skin,ink],state,levels,theta)
    step=np.abs(np.diff(q-p,axis=1))
    result=[]
    for sign in (-1,1):
        rows=np.where(theta*sign>0.)[0]
        i,j=np.unravel_index(step[rows].argmax(),step[rows].shape)
        k=rows[i]
        result.append(dict(angle=float(theta[k]),step_mm=round(float(step[k,j]),5),
                           y_mm=round(float(levels[j]),4),gap_mm=round(h*.0025,5)))
    return result


def measure(folder,g):
    plan=read(folder,"plan.json")
    cfg,pivot,span,rows=_configuration(folder)
    controls=_settings(g,plan)
    refs=[reference(folder,plan,rows,a)for a in ANGLES]
    result={}
    fine={}
    contour={}
    cheek=read(folder,"appearance.json")["cheek"]
    for label,state in controls.items():
        all_angles=outline(g,plan["gaze"]["skin"],state,rows)
        fine[label]=[dip(row) for row in all_angles]
        if cfg.get("ink") in g.parts:
            contour[label]=rim_profile(g,plan["gaze"]["skin"],cfg["ink"],state,cheek)
        profiles=all_angles[np.rint((np.asarray(ANGLES)+90.)*2.).astype(int)]
        result[label]=[dict(angle=angle,line=np.round(profile,4).tolist(),dip=dip(profile))
                       for angle,profile in zip(ANGLES,profiles,strict=True)]
    return dict(asset=g.sha,contour=contour,fine=dict(start=-90.,step=.5,count=len(FINE),profiles=fine),center=pivot,span=span,rows=np.round(rows,4).tolist(),reference=refs,
                poses=result,units="mm",levels=LEVELS.round(4).tolist(),
                scope="이름을 등록한 피부와 눈꺼풀의 투영 외곽. 귀·머리·화장·역면과 실제 사진의 외곽은 다를 수 있다. 직선 대비 거리는 판독 보조용이다.")


def source(folder,capture,name):
    if not name:
        return None
    if re.fullmatch(r"r[0-9]{4}",name):
        home=safe(capture.parent,name)
        need(home!=capture and home.name<capture.name,"비교할 이전 조립 차수를 지정하세요.")
        before=read(home,"capture.json")
        need(before["id"]=="assembly" and before["revision"]==name
             and before["lock"]==sha(folder/"review_lock.json"),"조립본의 카메라 잠금이 다릅니다.")
        target=safe(home,"exchange/asset.glb",file=True)
        need(sha(target)==before["files"]["exchange/asset.glb"] and
             sha(home/"capture.json")==read(home,"review.json")["capture"],"원래 화면의 교환본이 변경됐습니다.")
        return target
    old,sep,take=name.partition("@")
    need(not sep or re.fullmatch(r"r[0-9]{4}",take),"조립 차수는 작업ID@r0001 형식으로 지정하세요.")
    prior,_,prior_capture,path=assets.delivery(old)
    need(prior!=folder and folder.parent==prior.parent,"같은 인물의 다른 인계 번호가 필요합니다.")
    need(read(folder,"reference_manifest.json")["sources"]==read(prior,"reference_manifest.json")["sources"],
         "원화·크기 또는 촬영 방향이 다릅니다.")
    return source(prior,prior_capture,take) if sep else path


def fixed_vertices(points,ids):
    """UV 이음에서 복수로 저장한 GLB 정점을 원래 메시의 번호로 돌린다."""
    ids=np.asarray(ids)
    need(ids.ndim==1 and ids.dtype.kind in "iu" and len(points)==len(ids)>0,"얼굴 정점 대응표 크기 오류")
    numbers,first=np.unique(ids,return_index=True)
    need(np.array_equal(numbers,np.arange(len(numbers))),"얼굴 스킨 원래 번호에 누락이 있습니다.")
    one=points[first]
    need(np.all(np.isfinite(points)) and np.max(np.abs(one[ids]-points))<=.00025,
         "UV 이음의 동일한 얼굴 정점 위치가 다릅니다.")
    return one


def fixed_distances(basis,earlier,current,cheek):
    """얼굴이 움직여도 처음 정한 입선과 눈높이의 보호 대상 번호를 유지한다. 단위 mm."""
    need(basis.shape==earlier.shape==current.shape and len(basis)>0,"얼굴의 전후 정점 대응이 다릅니다.")
    d=np.abs(current-earlier)
    y=basis[:,1]
    below=y<=1000.*cheek["mouth_z_m"]
    above=y>=1000.*cheek["eye_z_m"]
    nose=np.abs(basis[:,0]-1000.*cheek.get("mid_x_m",0.))<=1000.*cheek["iris_dx_m"]*.48
    protected=below|above|nose
    return dict(points=len(basis),lower=int(below.sum()),protected=int(protected.sum()),
                lateral_mm=float(d[:,0].max()),vertical_mm=float(d[:,1].max()),
                protected_mm=float(d[protected].max(initial=0.)),lower_mm=float(d[below].max(initial=0.)),
                relief_mm=float(d[:,2].max()),changed=int((d[:,2]>.001).sum()))


def check_depth(folder,prior,current,previous_table,current_table,*,expanded=False):
    """폭과 턱을 고정한 두 인계 GLB의 중립·미소·개구 정점을 서로 직접 대조한다."""
    plan=read(folder,"plan.json")
    cheek=read(folder,"appearance.json")["cheek"]
    parts=plan["gaze"]["skin"]
    need(cheek["part"] in parts,"머리 피부가 단면 대장에 없습니다.")
    def samples(g,table):
        if expanded:
            from .face_sweep import settings
            poses,_=settings(g,plan)
        else:
            poses=_settings(g,plan)
        out={}
        with np.load(table,allow_pickle=False)as mapping:
            for role,state in poses.items():
                ret=[]
                for name in parts:
                    vertices=[]
                    for piece in g.parts[name]:
                        w=state["weights"].get(str(piece.node))
                        changes=dict(zip(piece.targets,w,strict=True))if w is not None else {}
                        vertices.append(g.sample(piece,changes,normals=False)[0])
                    ret.append(fixed_vertices(np.vstack(vertices)*1000.,mapping[name+"__vertex"]))
                out[role]=ret
        return out
    earlier=samples(prior,previous_table)
    current_rows=samples(current,current_table)
    result={}
    need(earlier.keys()==current_rows.keys(),"전후의 지원 표정 목록이 다릅니다.")
    for pose in earlier:
        need([s.shape for s in earlier[pose]]==[s.shape for s in current_rows[pose]],"피부 부품별 번호 불일치")
        result[pose]=fixed_distances(np.vstack(earlier["neutral"]),np.vstack(earlier[pose]),
                                     np.vstack(current_rows[pose]),cheek)
    limit=.001
    need(all(min(row["lower"],row["protected"])>0 and max(row["lateral_mm"],row["vertical_mm"],
             row["protected_mm"])<=limit for row in result.values()),"깊이 조정 중 폭·높이·고정점 또는 턱선이 달라졌습니다.")
    need(result["neutral"]["changed"]>0,"깊이 차이가 없는 같은 얼굴입니다.")
    return dict(parts=parts,prior=prior.sha,current=current.sha,tolerance_mm=limit,poses=result,
                space="소체와 눈꺼풀의 원래 정점. 입선 이하·눈높이 이상과 중심부 보호. 별도 채색과 윤곽 면 제외.")


def depth_delivery(folder,identifier,previous,projected,active):
    prior,_,capture,glb=assets.delivery(identifier)
    need(previous==glb,"깊이 고정 검사는 앞선 인계의 실물 GLB를 지정하세요.")
    mapping=safe(capture,"appearance/mapping.npz",file=True)
    need(read(prior,"delivery.json")["files"][mapping.relative_to(prior).as_posix()]==sha(mapping),
         "이전 얼굴의 정점 대응표 변경")
    need(read(prior,"appearance.json")["cheek"]==read(folder,"appearance.json")["cheek"],
         "기준 눈·입 위치가 달라졌습니다.")
    return check_depth(folder,GLB(glb),projected,mapping,active,expanded=True)


def _photos(folder,g,directory,resolution=506):
    cfg,center,span,_=_configuration(folder)
    plan=read(folder,"plan.json")
    states=_settings(g,plan)
    face=set(cfg["faceparts"])|set(plan["gaze"]["skin"])
    visible=sorted(set(v[0].node for k,v in g.parts.items() if k in face))
    need(all(k in g.parts for k in plan["gaze"]["skin"]),"같은 형식의 앞선 안구·얼굴이 필요합니다.")
    tasks=[]
    for role,pose in states.items():
        for i,angle in enumerate(ANGLES):
            tasks.append(dict(id="face_"+role+"_"+str(i),category="face",state="base",
                         yaw=angle,elevation=0.,center=center,span_m=span,nodes=visible,
                         channel="pbr",distance_m=None,vfov=35.,ibl_rotation=90.-angle,**pose))
    directory.mkdir()
    result=runtime.invoke(dict(action="capture",verify_accessors=[],asset=str(g.path.resolve()),hash=g.sha,
                    dest=str(directory),size=resolution,shots=tasks),timeout=580)
    need(not result.get("errors") and len(result["frames"])==len(tasks),"사선 얼굴의 표정 촬영 수가 다릅니다.")
    data={}
    for shot in tasks:
        name=shot["id"]
        out=io.BytesIO()
        with Image.open(safe(directory,name+".png",file=True))as im:
            need(im.size==(resolution,resolution),"촬영한 얼굴 크기가 다릅니다.")
            im.save(out,format="WEBP",method=5,quality=96)
        data[name]=b64encode(out.getvalue()).decode("ascii")
    return data


def plate(folder,g,measurement,earlier=None):
    """촬영한 GLB를 검토 화면에만 넣고 원본이나 임시 전개 이미지 파일을 남기지 않는다."""
    from scripts.base import ROOT
    sources=[g]
    if earlier:
        sources.insert(0,GLB(earlier))
    need(measurement["asset"]==g.sha,"현재 하관 기록과 GLB가 다릅니다.")
    values=[]
    scratch=safe(ROOT,"runtime/transient")
    scratch.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=scratch,prefix="profile-")as work:
        for n,asset in enumerate(sources):
            item=measurement if asset==g else measure(folder,asset)
            if asset!=g:
                measurement["earlier_contour"]=item["contour"]
            values.append(dict(pictures=_photos(folder,asset,Path(work)/str(n)),poses=item["poses"],asset=asset.sha))
    payload=dict(depth=measurement.get('depth_check'),rows=measurement["rows"],center=measurement["center"],span=measurement["span"],
                 models=values,angles=ANGLES,reference=measurement["reference"])
    text=Path(__file__).with_suffix(".html").read_text("utf8")
    return text.replace("%%FIELDS%%",json.dumps(payload,allow_nan=False,separators=(",",":")))


def routing(data):
    """형태를 자동 승인하지 않는다. 입 옆에서 다시 튀어나오는 위치와 원화 차이만 선별한다."""
    levels=np.asarray(data["levels"])
    result=[]
    # 0.08 높이 간격의 양쪽을 비교한다. 턱으로 내려가다 국소적으로 다시 커지는 부분이다.
    for role,series in data["poses"].items():
        for index,view in enumerate(series):
            a=view["angle"]
            if abs(a) not in (45.,52.5,60.):
                continue
            line=np.asarray(view["line"])
            selected=np.flatnonzero((levels<=.44)&(levels>=-.18))
            back=np.minimum(line[selected-4]-line[selected],line[selected+4]-line[selected])
            deepest=int(np.argmax(back))
            item=dict(pose=role,angle=a,dip=view["dip"])
            if back[deepest]>0.:
                item.update(turn_height=float(levels[selected[deepest]]),turn_mm=round(float(back[deepest]),4))
            if role=="neutral" and data["reference"][index] is not None:
                delta=np.asarray(data["reference"][index])-line
                relevant=selected[levels[selected]>=.08]
                j=int(relevant[np.argmax(abs(delta[relevant]))])
                item.update(drawing_minus_model_mm=round(float(delta[j]),4),drawing_height=float(levels[j]))
            result.append(item)
    return dict(contour=data.get("contour",{}),note="국소 패임과 입 옆의 굴곡을 양 사선 사진·원화와 함께 보세요. 가장 큰 차이가 자동 결함은 아닙니다.",
                turns=[x for x in result if "turn_mm" in x],
                oblique=[x for x in result if abs(x["angle"])==45.])


def current(key):
    folder,_,_,path=assets.delivery(key)
    return measure(folder,GLB(path))
