"""안와 하단부터 턱까지 실제 얼굴 표정을 0.5도씩 돌려 재검토 위치를 찾는다."""
from base64 import b64encode
from hashlib import sha256
import numpy as np

from scripts.base import read,need
from scripts.appearance.glb import GLB
from scripts.gaze.states import inspect
from tools.geometry import expressions
from . import assets,face_section,gaze_cross


ANGLES=face_section.FINE
LEVELS=np.round(np.linspace(1.12,-.48,81),5)
AREAS={"socket":("안와 아래",.54,.9),"cheek":("볼",.22,.52),
       "lip":("윗입술 옆",.02,.20),"jaw":("아래턱",-.26,0.)}
BINS=(4,7,10)
BASE_NAMES={"neutral":"중립","smile":"미소","open":"입 벌림"}


def opposite(preset):
    """원래 시선 비율을 반전하고 양쪽 감기와 눈썹 값을 교환한다."""
    h,v=preset["look"]
    return dict(preset,look=[-h,v],blink=preset["blink"][::-1],brows=preset["brows"][::-1])


def settings(g,plan):
    """표정 중간값도 눈과 눈썹의 독립 키를 풀기 전에 원래 제어 공간에서 구한다."""
    control=plan["gaze"]
    spec=gaze_cross.settings(g,plan,{})
    rig=inspect(g,control)
    pack=spec["face"]
    need(set(spec["expressions"])=={"smile","open"},"가동 얼굴에 미소와 입 벌림의 대응이 필요합니다.")
    shots=face_section._settings(g,plan)
    labels={k:dict(label=v,group="기본",missing=[])for k,v in BASE_NAMES.items()}
    if pack:
        source=expressions.catalog()
        presets=dict(pack["presets"])
        wink=source.get("wink")
        need(wink is not None and set(wink["blink"])=={0,1},"한쪽 감기 기준이 필요합니다.")
        mirror=expressions.resolve(opposite(wink),control["limits_deg"],pack["order"])
        def which(v):
            return ("왼눈" if v[2]>v[3] else "오른눈")+" 윙크"
        presets["wink"]=dict(presets["wink"],label=which(presets["wink"]["v"]))
        presets["winkOther"]=dict(mirror,label=which(mirror["v"]))
        for k in ("closed","wink","winkOther","joy","laugh","surprise","worry","sad","focus","doubt",
                  "curious","glare","sleep","tense","inner","outer","far","talkA","talkI","talkU","talkO","talkEnd"):
            if k not in presets:
                continue
            entry=presets[k]
            v=entry["v"]
            group="발음" if k.startswith("talk")else ("눈과 눈썹" if k in
                ("closed","wink","winkOther","sleep","inner","outer","far")else "감정")
            labels[k]=dict(label=entry["label"],group=group,missing=list(entry["missing"]))
            shots[k]=gaze_cross.combined(g,control,spec,dict(role="pose",values=v,input=v[:3]),rig)
    for k,label,kind,blink in (("halfBlink","눈 절반 감기","neutral",.5),
                                ("halfMouth","미소와 개구 절반","mixed",0.)):
        labels[k]=dict(label=label,group="중간 상태",missing=[])
        shots[k]=gaze_cross.combined(g,control,spec,dict(role=kind,input=[0.,0.,blink]),rig)
    need(set(shots)==set(labels),"표정 이름과 실제 키의 대응 오류")
    return shots,labels


def _curves(lines):
    """각 구역의 최대 현 안쪽 거리와 높이를 수평각별로 구한다. mm 단위다."""
    need(lines.shape==(len(ANGLES),len(LEVELS)) and np.isfinite(lines).all(),"안면 수평선 표본 오류")
    width=np.zeros_like(lines)
    for n in BINS:
        mid=lines[:,n:-n]
        gap=.5*(lines[:,2*n:]+lines[:,:-2*n])-mid
        width[:,n:-n]=np.maximum(width[:,n:-n],gap)
    values={}
    for key,(_,a,b) in AREAS.items():
        zone=np.flatnonzero((LEVELS>=a)&(LEVELS<=b))
        row=zone[np.argmax(width[:,zone],axis=1)]
        values[key]=(row,width[np.arange(len(ANGLES)),row])
    return values


def marks(lines):
    """먼 쪽 윤곽이 빠르게 변하는 구도를 좌우 따로 남긴다. 코의 의도된 돌출도 검토한다."""
    indic=_curves(lines)
    report={}
    for region,(row,depth)in indic.items():
        spots=[]
        for side in (-1.,1.):
            pos=np.flatnonzero((ANGLES*side>=30.)&(ANGLES*side<=60.))
            sub=depth[pos]
            max_d=float(np.max(sub))
            # 변화가 없는 구도는 한쪽 끝보다 중앙 45도에서 본다.
            tied=pos[np.isclose(sub,max_d,atol=1.e-6,rtol=0.)]
            k=int(tied[np.argmin(abs(ANGLES[tied]*side-45.))])
            spots.append(dict(yaw=float(ANGLES[k]),level=round(float(LEVELS[row[k]]),3),
                              inward_mm=round(float(depth[k]),4)))
        report[region]=spots
    return report


def encode(lines):
    """웹 표시에서만 0.01 mm 단위로 묶는다. 측정은 원본 실수로 한다."""
    q=np.rint(lines*100.)
    need(np.isfinite(q).all() and q.min()>=-32768 and q.max()<=32767,"표시할 안면 단면이 수치 범위를 벗어났습니다.")
    return b64encode(q.astype("<i2").tobytes()).decode("ascii")


def evaluate(folder,g,*,display=False):
    plan=read(folder,"plan.json")
    cfg=read(folder,"source/optics.json")
    cheek=read(folder,"appearance.json")["cheek"]
    h=1000.*(cheek["eye_z_m"]-cheek["mouth_z_m"])
    need(h>0. and cheek["iris_dx_m"]>0.,"눈높이와 입 높이를 확인하세요.")
    rows=1000.*cheek["mouth_z_m"]+LEVELS*h
    names=plan["gaze"]["skin"]
    ink=cfg.get("ink")
    need(not ink or (ink in g.parts and ink not in names), "별도 피부 외곽선 부품을 확인하세요.")
    need(ink or not plan.get("integration"), "분리 두상의 외곽선 누락")
    shots,labels=settings(g,plan)
    areas={k:dict(title=t,low=lo,high=hi) for k,(t,lo,hi)in AREAS.items()}
    samples={}
    pool=[]
    unique={}
    cache={}
    for key,shot in shots.items():
        values=shot["weights"]
        relevant=tuple((n,tuple(values.get(str(g.parts[n][0].node),())))for n in ([*names,ink] if ink else names))
        if relevant not in cache:
            lines=face_section.outline(g,names,shot,rows,ANGLES)
            info=marks(lines)
            rim=face_section.rim_profile(g,names,ink,shot,cheek) if ink else []
            cache[relevant]=(lines,info,rim)
        lines,info,rim=cache[relevant]
        samples[key]=dict(**labels[key],zones=info,contour=rim)
        if display:
            raw=encode(lines)
            ident=sha256(raw.encode("ascii")).digest()
            if ident not in unique:
                unique[ident]=len(pool)
                pool.append(raw)
            labels[key].update(index=unique[ident],zones=info,contour=rim)
    report=dict(asset=g.sha,count=len(shots),column_count=len(rows),yaw_count=len(ANGLES),
                step=.5,limits=[-90.,90.],regions=areas,poses=samples,
                scope="실제 정지 표정과 피부·눈꺼풀 단면. 최대 패임은 확대할 위치이며 판정 점수가 아니다. 입 주변 윤곽의 단차는 별도 기록한다.")
    if not display:
        return report
    chart=dict(names=labels,areas=areas,rows=rows.tolist(),levels=LEVELS.tolist(),curves=pool,step=.5,
               count=len(ANGLES),scale=.01,steps=BINS)
    return report,chart,shots


def summary(report):
    """사전 점검의 간결한 재검토 목록이다. 합격을 자동으로 결정하지 않는다."""
    top={}
    rows=report["poses"]
    for area in AREAS:
        column=[dict(pose=key,**v)for key,s in rows.items()for v in s["zones"][area]]
        top[area]=max(column,key=lambda x:x["inward_mm"])
    rim=[dict(pose=key,**v)for key,s in rows.items()for v in s["contour"]]
    return dict(asset=report["asset"],expressions=len(rows),angles=report["yaw_count"],rows=report["column_count"],
                limited={k:v["missing"] for k,v in rows.items()if v["missing"]},
                revisit=top,rim=max(rim,key=lambda item:item["step_mm"],default=None))


def lid_region(source_ids, delta_mm, base_normals, pose_normals, grid=None):
    """접촉선과 광대·이마에 이어지는 7행은 따로 센다. 법선은 분할 정점별로 대조한다."""
    ids=np.asarray(source_ids)
    grid=grid or dict(start=0,rows=27,width=160,inner=4,border=20)
    start,rows,width,inner,border=(grid[k]for k in ("start","rows","width","inner","border"))
    need(0<=start and width>=4 and 0<inner<border<rows,"안검 격자의 경계 순서 오류")
    mask=(ids>=start)&(ids<start+rows*width)
    need(grid.get("part") or mask.all(),"기존 안검 밖 정점이 있습니다.")
    need(len(np.unique(ids[mask]))==rows*width,"안검 단면의 원래 정점이 누락됐습니다.")
    delta=face_section.fixed_vertices(np.asarray(delta_mm)[mask],ids[mask]-start)
    a,b=np.asarray(base_normals),np.asarray(pose_normals)
    need(a.shape==b.shape==(len(ids),3) and np.isfinite([a,b]).all(),"눈꺼풀 조명 방향에 누락이 있습니다.")
    length=np.linalg.norm(a,axis=1)*np.linalg.norm(b,axis=1)
    need(length.min()>1.e-9,"눈꺼풀에 길이 없는 법선이 있습니다.")
    angles=np.degrees(np.arccos(np.clip((a*b).sum(1)/length,-1.,1.)))
    edge=angles[mask & (ids>=start+border*width)]
    movement=np.linalg.norm(delta,axis=1).reshape(rows,width)
    return dict(contact_mm=round(float(movement[:inner].max()),5),
                outer_mm=round(float(movement[border:].max()),5),
                outer_normal_p95=round(float(np.percentile(edge,95)),4),
                outer_normal_max=round(float(edge.max()),4))


def lid_report(folder,g,mapping):
    """실제 교환본의 감기·추종 키에서 안와 외곽의 움직임과 빛 방향을 측정한다."""
    cfg=read(folder,"source/optics.json")
    from scripts.fullbody import eye_part
    plan=read(folder,"plan.json")
    gaze=plan["gaze"]
    integration=plan.get('integration')
    result={}
    if not integration and not cfg.get("rim"):
        return result
    with np.load(mapping,allow_pickle=False)as ids:
        for side in ("L","R"):
            name=eye_part(cfg,side)
            grid=integration['eyelids'][side] if integration else None
            if name not in gaze["lids"] or name not in g.parts:
                need(not integration,"안검 역할의 필수 부품 누락 "+side)
                continue
            if grid:need(name==grid['part'],"눈꺼풀 대응 설정 불일치 "+side)
            raw=ids[name+"__vertex"]
            parts=g.parts[name]
            edge=g.nodes[parts[0].node].get("extras",{}).get("외곽 감기 구간"+(side if grid else ""))
            if not grid and not edge and len(np.unique(raw))!=27*160:
                continue
            contract=gaze["lids"][name][side]
            rows={}
            def sample(weights):
                entries=[g.sample(p,weights) for p in parts]
                return np.vstack([p for p,_ in entries]),np.vstack([n for _,n in entries])
            source,base=sample({})
            for k in (*contract["blink"],contract["up"],contract["down"]):
                need(all(k in p.targets for p in parts),name+"의 감기·추종 표정 키가 없습니다. "+k)
                points,normals=sample({k:1.})
                rows[k]=lid_region(raw,1000.*(points-source),base,normals,grid)
                rows[k]["normal_deltas"]=all("NORMAL" in p.targets[k] for p in parts)
            result[side]=dict(name=name,keys=rows,transition=edge)
            if grid:
                need(rows[contract['blink'][-1]]['contact_mm']>0.,'감기 끝에서 움직인 접촉점 없음 '+side)
                result[side]['grid']=grid
    need(not integration or set(result)=={'L','R'}, '두 눈의 단면 결과가 모두 필요합니다.')
    return result


def check_ink(old,new,offset):
    """원본 GLB 좌표를 mm로 대조한다. 얼굴의 가로·세로 또는 적용 범위가 바뀌면 실패한다."""
    need(old.shape==new.shape==(len(offset),3) and len(old)>0 and
         np.isfinite([old,new]).all() and np.isfinite(offset).all(),"윤곽 면의 이전·현재 점을 맞대지 못했습니다.")
    delta=new-old
    maxerr=float(np.max(np.abs(delta[:,2]+offset)))
    lateral=float(abs(delta[:,0]).max())
    vertical=float(abs(delta[:,1]).max())
    need(max(maxerr,lateral,vertical)<.001,"윤곽 면에서 지정한 깊이 이외의 변화가 있습니다.")
    return dict(depth_error_mm=maxerr,lateral_mm=lateral,vertical_mm=vertical)


def sewn_mount(folder,old,current,name):
    """옷의 고리를 같이 수선할 때만 전후의 정적 위치를 해당 재단식으로 독립 검증한다."""
    import json
    from tools.geometry.sash import fit_ribbon
    cfg=read(folder,"source/optics.json")
    faces=set(cfg["faceparts"])|set(read(folder,"plan.json")["gaze"]["skin"])
    cloth=set(read(folder,"clothing.json")["occluders"])-faces
    need(name in cloth and name in old.parts and name in current.parts,"허리 리본의 비교 부품이 없습니다.")
    node=current.nodes[current.parts[name][0].node]
    values=node.get("extras",{}).get("SashFit")
    need(isinstance(values,str) and values,"리본 고리의 제작 조건이 없습니다.")
    data=json.loads(values)
    band=data["band"]
    need(band!=name and band in cloth and band in old.parts and band in current.parts,"리본을 붙인 허리띠를 확인하세요.")
    def points(g,part):
        p=g.surface(part)[0]
        return p[:,[0,2,1]]*[1.,-1.,1.]
    p=points(old,name)
    anchors=points(old,band)
    fitted=fit_ribbon(p,anchors,data["shape"])
    now=points(current,name)
    need(now.shape==fitted.shape,"허리 리본의 정점 수가 달라졌습니다.")
    error=float(np.max(abs(now-fitted))*1000.)
    count=int(np.count_nonzero(np.max(abs(p-fitted),axis=1)>1.e-6))
    need(error<.001 and 0<count<len(p),"리본 끝·고정 고리 이외의 정점이 바뀌었습니다.")
    return dict(part=name,band=band,shape=data["shape"],changed=count,max_error_mm=error)


def socket_report(folder,prior_name,source,current,active,scan,*,ribbon=None):
    """안와 아래 역면만 수선한 두 인계본의 모든 표정을 원래 정점 번호로 대조한다."""
    from scripts.base import safe,sha
    from tools.geometry.face_volume import socket_depth
    from .iris_track import _posed
    from scripts.appearance import motion
    prior,_,take,file=assets.delivery(prior_name)
    need(source==file and current.sha==scan["asset"],"안와 윤곽 검사는 이전 인계 원본과 현행 얼굴 대장을 사용하세요.")
    mapping=safe(take,"appearance/mapping.npz",file=True)
    need(read(prior,"delivery.json")["files"][mapping.relative_to(prior).as_posix()]==sha(mapping),
         "이전 안와의 정점 대응표가 변경됐습니다.")
    cheek=read(folder,"appearance.json")["cheek"]
    cfg=read(folder,"source/optics.json")
    plan=read(folder,"plan.json")
    need(read(prior,"appearance.json")["cheek"]==cheek and read(prior,"source/optics.json")==cfg and
         read(prior,"plan.json")["gaze"]==plan["gaze"],"안와 위치와 눈 역할이 같은 두 인계가 필요합니다.")
    ink=cfg["ink"]
    first=GLB(source)
    need(first.parts.keys()==current.parts.keys() and ink not in plan["gaze"]["skin"],"윤곽용 역면과 나머지 부품을 대조하세요.")
    info=current.nodes[current.parts[ink][0].node].get("extras",{})
    need("안와 윤곽 복귀 mm" in info and "안와 윤곽 복귀 구간" in info,"이번 교환본의 안와 윤곽 수선값이 없습니다.")
    setting=dict(retreat_mm=info["안와 윤곽 복귀 mm"],fade=info["안와 윤곽 복귀 구간"])
    depth=socket_depth(first.surface(ink)[0]*1000.,cheek,**setting)
    changed=int(np.count_nonzero(depth>.001))
    need(changed>0,"수선 대상인 역면 정점이 없습니다.")
    sewn=sewn_mount(folder,first,current,ribbon) if ribbon else None
    rest={}
    for name in current.parts:
        a,fa=first.surface(name)
        b,fb=current.surface(name)
        need(a.shape==b.shape and np.array_equal(fa,fb),"중립 자세의 삼각형 구성 또는 순서가 다릅니다. "+name)
        if name==ink:
            check_ink(a*1000.,b*1000.,depth)
        elif sewn and name==ribbon:
            rest[name]=sewn["max_error_mm"]
        else:
            rest[name]=float(np.max(abs(a-b))*1000.)
    need(max(rest.values())<.001,"중립 자세의 피부·의상·장비 정점이 변경됐습니다.")
    old=settings(first,plan)[0]
    new=settings(current,plan)[0]
    need(old.keys()==new.keys()==scan["poses"].keys(),"전후 표정의 구성이 다릅니다.")
    from scripts.fullbody import eye_part
    from .lid_check import protected_rows
    eyes={eye_part(cfg,s) for s in ("L","R")}
    result={}
    earlier=[]
    with np.load(mapping,allow_pickle=False)as m0,np.load(active,allow_pickle=False)as m1:
        for key,pose in old.items():
            prev=motion.state(first,pose)
            now=motion.state(current,new[key])
            largest=edge=0.
            for name in set(cfg["faceparts"]+plan["gaze"]["skin"]):
                a=_posed(first,name,*prev)
                b=_posed(current,name,*now)
                need(a.shape==b.shape and np.isfinite([a,b]).all(),"전후 얼굴 부품의 정점 대응 오류 "+name)
                if name==ink:
                    check=check_ink(a,b,depth)
                elif name in eyes:
                    index=name+"__vertex"
                    x=face_section.fixed_vertices(a,m0[index])
                    y=face_section.fixed_vertices(b,m1[index])
                    need(x.shape==y.shape and x.shape[1]==3,"눈꺼풀 행과 단면 방향을 확인하세요.")
                    protected=protected_rows(plan,name,len(x))
                    diff=abs(x-y)
                    largest=max(largest,float(diff[protected].max()))
                    edge=max(edge,float(diff[~protected].max()))
                else:
                    largest=max(largest,float(np.max(abs(a-b))))
            need(largest<.001 and (key!="neutral" or edge<.001),"눈매 접촉선·눈·입·턱 또는 중립 안와가 변경됐습니다. "+key)
            result[key]=dict(protected_mm=largest,lid_motion_mm=edge,**check)
            earlier.extend(dict(pose=key,**r) for r in face_section.rim_profile(first,plan["gaze"]["skin"],ink,pose,cheek))
    before=max(earlier,key=lambda row:row["step_mm"])
    record=dict(prior=first.sha,current=current.sha,part=ink,setting=setting,changed=changed,
                rest_max_mm=max(rest.values()),poses=result,before=before,after=summary(scan)["rim"])
    if sewn:
        record["ribbon"]=sewn
    return record


def overview(report):
    """검토판에서 인물별 실제 표정과 최대 굴곡 위치를 직접 연다."""
    from html import escape
    from urllib.parse import quote
    data=summary(report)
    angles=[]
    known=report["poses"]
    def ref(target,angle,zone,mode="base"):
        return f'Showroom.html?v={data["asset"][:12]}#face/{angle:g}/{quote(target,safe="")}/{mode}/lines/{zone}'
    for key,item in data["revisit"].items():
        tag=escape(known[item["pose"]]["label"])
        label=escape(report["regions"][key]["title"])
        url=ref(item["pose"],item["yaw"],key)
        angles.append(f'<a class="viewlink" href="{url}">{label} · {tag} {item["yaw"]:+g}°</a>')
    edge=data["rim"]
    if edge:
        angles.append(f'<a class="viewlink" href="{ref(edge["pose"],edge["angle"],"lip")}">윤곽 단차 · '
                      f'{escape(known[edge["pose"]]["label"])} {edge["angle"]:+g}°</a>')
    angles.extend(f'<a class="viewlink" href="{ref("neutral",a,"cheek","worn")}">작화 대조 {a:+d}°</a>'
                  for a in (-30,30))
    intro=ref("neutral",39,"cheek","worn")
    notice=(f'일부 키가 없는 {len(data["limited"])}개 표정은 검토실에 제외 항목을 표시합니다.' if data["limited"]else "")
    if not edge:
        notice+=" 별도 윤곽선 메시가 없어 그 단차는 측정하지 않습니다."
    lids=""
    if report.get("eyelids"):
        keys=[("halfBlink",25),("closed",0),("wink",-39),("winkOther",39),("laugh",-52.5)]
        links=" ".join(f'<a class="viewlink" href="{ref(k,a,"socket")}">{escape(known[k]["label"])}</a>'
                       for k,a in keys if k in known)
        lids=f'<h3>눈꺼풀과 볼의 경계</h3><p class="jump">{links}</p><p>눈썹 바로 아래와 안와 아래에 각진 띠가 생기는지 보세요. 눈을 감기 직전과 완전히 감은 뒤의 피부를 양쪽에서 비교합니다.</p>'
    if report.get("lid_check"):
        from .lid_check import description
        lids+=description(report["lid_check"])
    check=report.get("socket_check")
    if check:
        src=check["before"]
        target=check["after"]
        old=escape(known[src["pose"]]["label"])
        pose=escape(known[target["pose"]]["label"])
        go=ref(src["pose"],src["angle"],"socket")
        here=ref(target["pose"],target["angle"],"socket")
        lids+=(f'<h3>안와 아래의 윤곽선</h3><p>표정 {len(check["poses"])}개에서 피부·눈매 안쪽·입술과 턱을 대조했습니다. '
               f'별도 윤곽 면 {check["changed"]:,}개 점의 깊이를 조정했습니다. '
               f'표정과 각도를 통틀어 한 높이 간격에서 생기는 윤곽 단차의 최댓값은 '
               f'{src["step_mm"]:.2f} mm에서 {target["step_mm"]:.2f} mm로 바뀌었습니다.</p>'
               f'<p class="jump"><a class="viewlink" href="{go}">수정 전 위치에서 보기 · {old} {src["angle"]:+g}°</a> '
               f'<a class="viewlink" href="{here}">현재 최대 지점 · {pose} {target["angle"]:+g}°</a></p>'
               '<p>두 링크 모두 현재 모델입니다. 같은 사선의 사진은 아래 볼·턱 전후표에서 비교하세요.</p>')
    return f"""<section id="frontFaces"><small>FACE　/　0.5°</small><h2>안면 정밀 검사</h2>
<p><a class="viewlink" href="{intro}">정밀 회전 열기</a>　표정과 중간 상태 {data['expressions']}개 · {data['angles']}개 각도 · {data['rows']}개 높이</p>
<p>표정 순회로 같은 각도에서 눈과 입을 움직여 보세요. 단면을 켜면 현재 피부와 중립선을 비교할 수 있습니다. {notice}</p>
<p class="jump">{' '.join(angles)}</p>
<p>위 단추는 이 얼굴에서 선의 변화가 큰 관찰 지점입니다. 앞뒤 0.5°와 반대편을 보고 실제로 끊기는지 확인하세요. 의도한 코와 입의 돌출도 표시될 수 있습니다.</p>
{lids}</section>"""


def current(key):
    folder,_,_,glb=assets.delivery(key)
    return evaluate(folder,GLB(glb))
