"""움직인 실제 부위의 수치와 1부터 세는 프레임을 연결한다. 사용자 승인은 기록하지 않는다."""

from html import escape
from pathlib import Path
from urllib.parse import quote

from scripts.base import need, read, sha, safe
from tools.geometry.strides import LENGTHS


def views_for(label, frames, length):
    """모델마다 가장 많이 꺾인 순간, 지지 전환, 앉기와 셔플의 다른 두 단계를 고른다."""
    need(label in LENGTHS and len(frames)==length+1 and length==LENGTHS[label],"동작 전 구간이 필요합니다.")
    need([r["frame"] for r in frames]==list(range(1,length+2)),"동작 프레임 번호 누락")
    def best(field,lo=0,hi=None):
        return max(frames[lo:hi],key=field)["frame"]
    def flex(row):
        return max(row["bend"])
    def height(row):
        return min(row["floor_mm"])
    if label=="Walk":
        return [("발 교대",best(lambda x:abs(x["step_mm"])),90),("팔과 밑단",best(flex),30)]
    if label=="SitStand":
        return [("착석",best(lambda x:-x["hip_mm"][1]),90),("일어서기",best(flex,length//2+9),35)]
    if label=="Run":
        return [("무릎 회수",best(flex),90),("양발 이탈",best(height),-40)]
    if label=="Jump":
        return [("정점",best(height),30),("착지 완충",best(flex,24),-90)]
    if label=="Yoga":
        return [("응시 왼쪽",225,0),("응시 오른쪽",256,0),("손바닥 뒤집기",327,0),("몸통 비틀기",505,45),
                ("의자 자세",589,90),("양발 런지",683,45),("한 발 균형",833,-45)]
    return [("러닝맨",best(lambda r:max(r["floor_mm"]),0,48),45),
            ("T스텝",best(lambda r:max(map(abs,r["toe_turn"])),48),0)]


def _joint_readings(details, joints):
    need(len(details["clips"])==len(joints["clips"]),"동작별 관절 측정 누락")
    fields={}
    end={}
    for axis in details["axes"]:
        if axis["bone"] not in {"lowerarm_l","lowerarm_r","calf_l","calf_r"}:
            continue
        for row in axis["samples"]:
            c=abs(float(row["input"]))
            if c <= end.get(axis["bone"],{}).get("degrees",-1.) or not row["bands"]:
                continue
            end[axis["bone"]] = dict(degrees=c,
                volume=min(q["volume_ratio"] for q in row["bands"].values()),axis=axis["id"])
    for shot in details["clips"]:
        label=shot["id"]
        if label not in LENGTHS:
            continue
        samples=shot["sequence"]
        need(len(samples)==LENGTHS[label]+1,label+"의 검사 시점이 누락됐습니다.")
        for item in samples:
            for k,metric in item["bands"].items():
                dst=fields.setdefault(label,{})
                current=dst.get(k)
                value=metric["volume_ratio"]
                if current is None or current["value"]>value:
                    dst[k]=dict(action=label,frame=item["index"]+1,band=k,value=value)
    need(set(fields)==set(LENGTHS),"전신 클립 단면 측정 누락")
    return dict(axes=end,sections=fields)


def _peaks(ledger):
    tasks={}
    for item in ledger["samples"]:
        spec=item["trial"]
        label=spec["name"]
        if spec["kind"]!="clip" or label not in LENGTHS:
            continue
        for region,parts in item["values"].items():
            for component,v in parts.items():
                point=dict(action=label,frame=spec["sample"]+1,section=region,mesh=component,
                           longest=v["length"][-1],shortest=v["length"][0],
                           p99=v["length"][2],travel_mm=v["max_change_mm"],
                           compressed=v["compression"],stretched=v["stretch"],
                           alerts=v["area_alerts"],collapsed=v["collapsed"])
                ratio=point['longest']
                where=tasks.setdefault(label,{})
                if "high" not in where or where["high"]["longest"]<ratio:
                    where["high"]=point
                if "low" not in where or where["low"]["shortest"]>point["shortest"]:
                    where["low"]=point
    return tasks


def details(folder, stage, report):
    """수치 경보와 직접 확인된 외관 문제는 다른 항목으로 유지한다."""
    automatic=read(stage,"appearance/gaze.json")
    need(automatic["asset"]==report["asset"],"시선과 전신에 사용한 파일이 다릅니다.")
    cross=automatic["combined"]
    kinds={}
    for row in cross["rows"]:
        for entry in row["contacts"]:
            label=" / ".join(entry["parts"])
            if entry["added"]>kinds.get(label,{}).get("added",0):
                kinds[label]=dict(pose=row["id"],added=entry["added"],count=entry["count"])
    profile=read(folder,"joints.json")
    observations={}
    for mode,kind in (("glb","asset"),("native","native")):
        parts=read(stage,"checks/"+mode+".json")
        local=read(stage,"checks/deformation/"+mode+".json")
        need(parts["source"]==report[kind]==local["source"],"단면 기록의 검사본이 다릅니다.")
        observations[mode]=_joint_readings(parts, profile)
        observations[mode]["strain"]=_peaks(local)
    allviews={k:views_for(k,x["frames"],LENGTHS[k])for k,x in report["movements"].items() if k in LENGTHS}
    source=safe(folder,"MOTION_REVIEW.json")
    notes=read(folder,source.name)if source.is_file() else []
    need(isinstance(notes,list),"제작자 기록 형식 오류")
    for row in notes:
        need(set(row)=={"problem","treatment","check","label","frame","angle"} and
             all(isinstance(row[t],str) and row[t].strip() for t in ("problem","treatment","check")),
             "문제·수정·재확인 조건을 함께 기록하세요.")
        name=row["label"]
        need((name in ("face","gaze") and row["frame"]==0) or
             (name in report["movements"] and type(row["frame"]) is int and
              1<=row["frame"]<=len(report["movements"][name]["frames"])),
             "기록의 동작 프레임이 잘못되었습니다.")
        angle=row["angle"]
        valid=(type(angle)in (int,float) and abs(angle)<=90 and (angle*2)%1==0) if name=="face" else (
            type(angle)is int and abs(angle)<=180)
        need(valid,"기록의 확인 각도 오류")
    observations.update(poses=allviews,notes=notes,new_contacts=kinds,
        gaze=dict(roles_missing=cross["missing"],limited=cross["limited_presets"],
                  lip_pairs=cross["lip_pairs"],gaze_count=len(automatic["rows"]),cross_count=len(cross["rows"])))
    return observations


def _anchor(label, frame, caption, angle=45, bones=False):
    link=f"Showroom.html#{quote(label)}/{int(frame)}/{int(angle)}/both/"+("bones" if bones else "plain")
    return f'<a class="viewlink" href="{link}" target="_blank" rel="noopener">{escape(caption)} · {frame}f</a>'


def _zone(label):
    text=label.casefold()
    parts={"clavicle":"어깨","neck":"목","pelvis":"골반","lowerarm":"팔꿈치","upperarm":"위팔","thigh":"허벅지",
           "calf":"무릎","foot":"발목","spine":"몸통","hand":"손목","head":"머리"}
    for region,title in parts.items():
        if region in text:
            return ("왼쪽 " if region+"_l" in text else "오른쪽 " if region+"_r" in text else "")+title
    return label.partition("/")[-1]


def _notes(entries):
    rows=[]
    for entry in entries:
        problem,treatment,check=[escape(entry[k])for k in ("problem","treatment","check")]
        if entry["label"]=="face":
            angle=float(entry["angle"])
            anchor=(f'<a class="viewlink" href="Showroom.html#face/{angle:g}/neutral/worn" '
                    f'target="_blank" rel="noopener">얼굴 확대 · {angle:g}°</a>')
        elif entry["label"]=="gaze":
            anchor='<a class="viewlink eye-link" href="../Gaze.html" target="_blank" rel="noopener">시선·표정 조작</a>'
        else:
            anchor=_anchor(entry["label"],entry["frame"],"다시 보기",entry["angle"])
        rows.append(f'<article><h3>{problem}</h3><p>{treatment}</p><p class="check">{check}</p>{anchor}</article>')
    return "".join(rows)


def sections(report):
    data=report["observations"]
    notes=_notes(data["notes"])
    links=[]
    titles=dict(Walk="걷기",SitStand="앉기와 복귀",Run="달리기",Jump="두 발 점프",Shuffle="셔플",Yoga="요가 테스트")
    for k,title in titles.items():
        shots=" ".join(_anchor(k,frame,caption,angle,True)for caption,frame,angle in data["poses"][k])
        contacts=report["movements"][k]["contacts"]
        for key,hit in contacts.items():
            if hit["peak"] and key!="shared_seam":
                caption="교차 "+{"legs":"다리","lap":"하체","arm":"팔","sleeve":"소매","knee":"무릎 안쪽","hip":"고관절","other":"소체","mount":"착장 부품 사이"}[key.split("/")[0]]
                shots+=' '+_anchor(k,hit["first_peak"],caption,45,True)
        links.append((k,title,shots))
    lines=[]
    for k,title,_ in links:
        strain=data["glb"]["strain"][k]
        minimum=min(data["glb"]["sections"][k].values(),key=lambda q:q["value"])
        low,high=strain["low"],strain["high"]
        def ratio_link(record,value):
            return _anchor(k,record["frame"],_zone(record["section"])+f" {value:.2f}배",45,True)
        narrow=_anchor(k,minimum["frame"],f'{_zone(minimum["band"])} {minimum["value"]*100:.1f}%',90,True)
        lines.append(f'<tr><td>{title}</td><td>{narrow}</td><td>{ratio_link(low,low["shortest"])}</td>'
                     f'<td>{ratio_link(high,high["longest"])}</td></tr>')
    checks=[]
    for k,title,shots in [*links,("Gesture","기존 인사",_anchor(next(label for label in report["movements"] if label not in LENGTHS), 21, "인사",45,True)),("Gaze","시선·감기·입","""<a class="viewlink eye-link" href="../Gaze.html" target="_blank" rel="noopener">눈썹 · 입술 · 착장</a>""")]:
        checks.append(f'<div class="decision"><div><b>{title}</b><div class="jump">{shots}</div></div>'
                      f'<select aria-label="{title} 판독" data-id="{k}" data-name="{title}">'
                      '<option>미확인</option><option>확인</option><option>보완 필요</option></select></div>')
    axes=data["glb"]["axes"]
    terms=[f"{_zone(k)} {e['degrees']:g}°에서 {e['volume']*100:.1f}%" for k,e in sorted(axes.items())]
    active=data["new_contacts"]
    nearby="새 교차 쌍이 가장 많았던 자세를 표시합니다. 안쪽 고정면과 밖으로 보이는 관통은 화면에서 구분하세요." if active else "등록된 표정 조합에서 중립과 다른 신규 모발·장식 접촉 쌍이 검출되지 않았습니다."
    caps=[f'<li>{escape(name)} · {escape(item["pose"])} · {item["added"]}쌍</li>'for name,item in active.items()]
    faces=data["gaze"]
    missing="지원하지 않는 입 역할 또는 일부 조합이 있습니다. 검사 기록의 gaze 항목을 참고하세요." if (faces["roles_missing"] or faces["limited"])else ""
    liptext="입술 대응 정점을 측정했습니다." if faces["lip_pairs"]=="mapped" else "입술 대응 정점은 미측정입니다."
    facts=f"""<section><small>변형이 컸던 구간</small><h2>관절과 면의 변화</h2>
<p>각 숫자를 누르면 해당 시점이 열립니다. 굽힘 안쪽 한 변이 짧아지거나 바깥이 늘어날 수 있습니다. 양쪽 무릎이 서로 닿는지, 실제로 찢어지거나 의상이 뚫리는지 살펴보세요.</p>
<div class="scroll"><table><thead><tr><th>동작</th><th>최소 구간 부피</th><th>짧아진 변</th><th>늘어난 변</th></tr></thead>
<tbody>{''.join(lines)}</tbody></table></div>
<p>이 값은 GLB의 중립 대비 비율입니다. 변의 길이는 단일 모서리의 극값이어서 주변 전체의 변화량과 다를 수 있습니다. 부피는 기준 단면 사이의 부피입니다.</p>
<p><b>단독 회전 끝값</b><br>{' · '.join(terms)}</p>
<p>{nearby} {liptext} {missing}</p><ul>{''.join(caps)}</ul></section>"""
    report_notes=f'<section><small>제작자 기록</small><h2>수정한 부분과 재확인 방법</h2><div class="issues">{notes}</div></section>' if notes else ""
    facts+=posture_summary(report)
    template=(Path(__file__).parent/"decision.html").read_text("utf8")
    return template.replace("%%CHECKS%%","".join(checks)).replace("%%ID%%",report["asset"])+report_notes+facts

def posture_summary(report):
    yoga=report["yoga"]
    rows=[]
    for key,detail in report["movements"].items():
        title=dict(Walk="걷기",SitStand="앉기",Jump="점프",Run="달리기",Shuffle="셔플",Yoga="요가").get(key,"인사")
        def pick(labels):
            selected=[(name,v["thin"])for name,v in detail["limbs"].items()
                       if name.split("_")[0] in labels and v["thin"]]
            name,dim=min(selected,key=lambda pair:pair[1]["ratio"])
            caption=f'{_zone(name)} {dim["ratio"]*100:.1f}%'
            return _anchor(key,dim["frame"],caption,90 if name.endswith("_l") else -90,True)
        escaped={frame for q in detail["limbs"].values()for frame in q["escape"]}
        folded=len({i for side in ("l","r") for i in detail["contacts"].get("knee/"+side,{}).get("frames",[])})
        fold_label=str(folded) if "folds" in detail["tests"] else "미측정"
        internal=len({i for area in ("hip","other","knee/l","knee/r") for i in detail["contacts"].get(area,{}).get("frames",[])})
        skin_label=str(internal) if "skin" in detail["tests"] else "미측정"
        rows.append("<tr><td>"+title+"</td><td>"+pick({"calf","thigh"})+"</td><td>"+
                    pick({"upperarm","lowerarm"})+"</td><td>"+pick({"clavicle","hand","foot","neck"})+
                    "</td><td>"+str(len(escaped))+"</td><td>"+fold_label+"</td><td>"+skin_label+"</td></tr>")
    marks=yoga["positions"]
    sequence=" ".join(_anchor("Yoga",v["frame"],v["label"],v["angle"])for v in marks)
    neck=" · ".join(escape(meta["label"])+" "+f"{abs(item['degrees']):.1f}°"
                    for item,meta in zip(yoga["neck"],marks[:6],strict=True))
    error=max(yoga["max_error_deg"].values())
    if yoga.get("fixed_brow_reason"):
        brows="고정 눈썹은 가동 시험에서 제외했습니다. "+escape(yoga["fixed_brow_reason"])
    else:
        brows="고개 회전을 제외한 눈썹의 안쪽과 양끝 반응입니다. "+" · ".join(
            title+f' 안쪽 {yoga["brow_motion"][s]["inner_mm"]:.2f} mm, 끝 {yoga["brow_motion"][s]["tail_mm"]:.2f} mm'
            for s,title in (("L","왼쪽"),("R","오른쪽")))
    total=sum(len(v["frames"])for v in report["movements"].values())
    seam_notice=""
    if any("stitches" in v for v in report["movements"].values()):
        results=[]
        for name,title in (("native","편집본"),("glb","교환본")):
            entries=[(point["mm"],key,point["frame"]) for key,z in report["movements"].items()
                     for point in z["stitches"][name]["seams"].values()]
            peak,label,frame=max(entries)
            results.append(_anchor(label,frame,title+" "+format(peak,".5f")+" mm",150))
        seam_notice=('<p>붙여 둔 봉제선의 두 원단에서 같은 점끼리 가장 멀어진 프레임입니다. '
                     '등록된 쌍의 실제 거리를 재며 두 천이 교차하는 검사와 구분합니다.</p>'
                     '<div class="jump">'+" ".join(results)+'</div>')
    return f"""<section><small>전신 윤곽 · 모든 동작</small><h2>가장 얇아진 위치</h2>
<p>전신 중심선을 따라 {report["stations"]}개 위치를 {total:,}프레임에서 확인했습니다. 단면 중앙의 부피를 유지해도 바로 옆에서 피부가 접힐 수 있습니다. 수치는 여섯 방향 중 가장 짧은 관통 길이를 중립 자세의 같은 위치와 비교한 비율입니다.</p>
<div class="scroll"><table><thead><tr><th>동작</th><th>다리</th><th>팔</th><th>어깨·목·손발</th><th>피부 이탈 프레임</th><th>무릎 내부 교차 프레임</th><th>소체 교차 프레임</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div><p>소체 교차는 머리 관절 바로 위까지 서로 이웃하지 않는 피부 면의 교차를 셉니다. 같은 쪽 무릎 내부의 교차는 소체에 포함됩니다. 너비 수치는 중심선 주위의 국소 표본입니다. 표시한 부위와 그 앞뒤를 살피고, 모서리 신장과 두께를 함께 판단하세요. 손가락은 별도의 관절별 점검에서 확인할 수 있습니다.</p>{seam_notice}</section>
<section><small>요가 테스트 · {len(marks)}구간</small><h2>목과 시선, 비틀림, 균형</h2>
<p>{neck}</p>
<p>목과 머리를 함께 움직인 결과를 정면 기준으로 측정했습니다. 정면 응시 구간에는 머리가 최대 {yoga["peak_head_deg"]:.1f}° 돌아갈 때 양쪽 홍채 방향과 고정된 정면 축 사이의 최대 오차가 {error:.4f}°였습니다. 앞을 보는 구간은 정면에서, 비틀기는 45도와 뒤에서 확인하세요.</p>
<p>{brows}</p>
<p>팔을 펴고 손을 돌리는 동안 양손 {yoga["fingers"]["joints"]}마디를 손목 기준으로 비교했습니다. 의도하지 않은 변화의 최댓값은 위치 {yoga["fingers"]["position"]["mm"]:.4f} mm, 각도 {yoga["fingers"]["rotation"]["deg"]:.4f}°였습니다.</p>
<div class="jump">{sequence}</div></section>"""
