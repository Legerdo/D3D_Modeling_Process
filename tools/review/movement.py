"""같은 편집 장면과 교환 파일을 선택한 프레임에서 대조하고 오프라인 움직임 검토판을 만든다."""

from base64 import b64encode
import gzip
from html import escape
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from scripts import environment
from scripts.appearance.contract import selection
from scripts.appearance.glb import GLB
from scripts.base import need, read, safe, sha, ROOT
from tools.geometry.strides import LENGTHS
from tools.geometry import yoga
from . import assets, confirmation, turns

HERE = Path(__file__).resolve().parent

WATCH = {
    "Walk": ("걷기","지지와 보폭",1,[("디딤",0),("통과",7),("반대 발",14),("발끝",22)],
             "발뒤꿈치가 닿고 앞쪽으로 지지가 넘어가는 동안 팔과 밑단 사이를 확인하세요."),
    "SitStand": ("앉았다 일어나기","골반과 옷자락",41,[("숙이기",14),("착석",41),("일어서기",55),("복귀",84)],
                 "가상 좌판 윤곽을 기준으로 골반 높이, 허벅지 앞면과 옷 주름을 살펴보세요."),
    "Run": ("달리기","접지와 공중 구간",7,[("왼발",3),("공중",7),("오른발",12),("다음 보폭",16)],
            "빠른 지지 교대에서 팔꿈치와 손의 궤적, 뒤로 접힌 무릎과 신발을 대조하세요."),
    "Jump": ("두 발 점프","도약과 착지",19,[("준비",9),("도약",14),("정점",19),("착지",24),("완충",28)],
             "두 밑창이 함께 떨어지는 순간과 다시 닿은 뒤의 무릎 굽힘을 비교하세요."),
    "Shuffle": ("셔플","러닝맨 → T스텝",6,[("왼발 지지",6),("발 교대",18),("전환",48),("왼쪽 축",54),("오른쪽 축",78)],
                "들어 올린 발과 뒤로 미는 발을 번갈아 본 뒤, 방향을 바꾸는 발끝과 양쪽 손을 살펴보세요."),
    "Yoga": ("요가 테스트","목 · 응시 · 비틀기 · 균형",16,
             [(item["label"],item["frame"]-1)for item in yoga.marks()],
             "항목을 골라 자세를 멈추거나 해당 구간을 반복하세요. 정면 응시는 고정된 정면 카메라를 기준으로 합니다."),
}


def _shared():
    """검증된 GLB 접근자·정점색·재질 독해를 시선 화면과 공유하고 별도 클립을 구동한다."""
    source = (ROOT/"scripts/gaze/viewer.js").read_text("utf8")
    def span(start, end):
        return source[source.index(start):source.index(end,source.index(start)+1)]
    code = "\n".join((span("function decode(", "const source ="),
                      span("function read(", "function controls("),
                      span("function rotation(", "function renderScene(")))
    original = "vec4 c=rgba*texture(tex,coords)*factor;"
    need(original in code and '"factor","cutoff"' in code, "공용 셰이더의 단색 모드 연결을 확인하세요.")
    code = code.replace("uniform float cutoff;","uniform float cutoff;uniform bool clay;")
    code = code.replace(original,original+" if(clay)c=vec4(.56,.60,.65,c.a);")
    code = code.replace("(.83+.18*smoothstep(-.4,.68,l))",
                        "(clay ? (.38+.62*max(0.,l)) : (.845+.17*smoothstep(-.46,.72,l)))")
    return code.replace('"factor","cutoff"','"factor","cutoff","clay"')


def _events(report):
    labels = {}
    terms = {"legs":"양쪽 다리","arm":"아래팔·하의","sleeve":"소매·팔","lap":"하체·하의"}
    for key,(label,detail,initial,steps,hint) in WATCH.items():
        rows=report["movements"][key]["frames"]
        data=[[*v["floor_mm"],*v["bend"]] for v in rows]
        hits=[]
        for row in rows:
            reasons = [terms.get(k.partition("/")[0],k) for k,v in row["cuts"].items()
                       if k!="shared_seam" and v]
            hits.append(" / ".join(dict.fromkeys(reasons)))
        labels[key]=dict(label=label,detail=detail,initial=initial,steps=steps,info=hint,
                         length=LENGTHS[key],data=data,contacts=hits)
    return labels


def axis_table(g,profile):
    """검사한 월드 휴식축을 GLB 본 로컬의 회전축으로 옮긴다."""
    labels={"Root":"전체", "pelvis":"골반", "spine_01":"허리", "spine_02":"등", "spine_03":"가슴",
            "neck_01":"목","head":"머리","hand":"손목","clavicle":"어깨 띠","upperarm":"어깨",
            "lowerarm":"팔꿈치","thigh":"고관절","calf":"무릎","foot":"발목","ball":"발 앞쪽",
            "index":"검지","thumb":"엄지","middle":"중지","ring":"약지","pinky":"소지"}
    import numpy as np
    lookup={g.nodes[i].get("name"):i for i in g.doc["skins"][0]["joints"]}
    result=[]
    for key,spec in profile["joints"].items():
        k=profile.get("aliases",{}).get(key,key)
        need(k in lookup,"GLB에서 조작 본을 찾지 못했습니다. "+key)
        idx=lookup[k]
        base=key[:-2]if key[-2:] in ("_r","_l")else key
        title=labels.get(base,base)
        if base[:-3] in labels and base[-2:].isdigit():
            title=labels[base[:-3]]+" "+str(int(base[-2:]))
        if key.endswith("_l"):
            title="왼쪽 "+title
        if key.endswith("_r"):
            title="오른쪽 "+title
        for n,line in enumerate(spec["axes"],1):
            vec=np.asarray(line["vector"],float)[[0,2,1]]*[1.,1.,-1.]
            local=g.matrices[idx][:3,:3].T@vec
            local=local/np.linalg.norm(local)
            right = {0:"앞뒤",1:"기울기",2:"회전"}.get(int(np.argmax(np.abs(line["vector"]))))
            if key not in ("neck_01","head","spine_01","spine_02","spine_03","pelvis"):
                right="축 "+str(n)
            result.append(dict(id=line["id"],node=idx,bone=key,axis=local.tolist(),
                              range=line["limit"],samples=line["sample"],label=title+" · "+right))
    return result


def view(folder, glb_path, report, *, check=True, review=True, projected=None, hands=None, trial=None):
    plan = read(folder,"plan.json")
    config = read(folder,"appearance.json")
    states,_ = selection(plan,config)
    if projected is not None:
        need(projected.path==Path(glb_path) and projected.sha==sha(glb_path), "검토 화면을 만드는 중 교환본이 변경됐습니다.")
    g = projected if projected is not None else GLB(glb_path)
    need(g.sha==report["asset"] and not report["quick"],"다른 GLB의 측정 또는 부분 검사입니다.")
    need(not check or report["conform"],"시간·접지·본 또는 정점 재생 차이를 먼저 확인하세요.")
    need(len(g.doc["skins"])==1,"한 장면에 연결 스킨 하나가 필요합니다.")
    names={x["name"]:i for i,x in enumerate(g.nodes)if x.get("name")}
    nodes={str(v[0].node):k for k,v in g.parts.items()}
    keys=["pelvis","head","spine_01","spine_02","spine_03","neck_01","clavicle_l","clavicle_r"]+[b+"_"+s for s in ("l","r")
              for b in ("thigh","calf","foot","ball","upperarm","lowerarm","hand")]
    bones={k:names[k]for k in keys}
    height = max(float(g.surface(n)[0][:,1].max())for n in states["worn"])
    labels = _events(report)
    for clip in g.doc["animations"]:
        key=clip["name"]
        if key in labels:
            continue
        clocks = [g.array(q["input"]).ravel() for q in clip["samplers"]]
        total = int(round(float(max(k[-1]for k in clocks)-min(k[0]for k in clocks))*24))
        samples=report["movements"][key]["frames"]
        labels[key]=dict(label="인사",detail=key,initial=round(.48*total),
                         data=[[*v["floor_mm"],*v["bend"]] for v in samples],
                         contacts=[" / ".join(label for label,x in v["cuts"].items() if x and label!="shared_seam")for v in samples],
                         steps=[("준비",0),("중간",round(.48*total)),("복귀",total)],
                         info="기존 인사의 고개 움직임과 손, 얼굴 표정을 확인하세요.",length=total)
    if report.get("greeting_eyes"):
        from .iris_track import events
        iris=report["greeting_eyes"]
        panel=labels[iris["clip"]]
        need(iris["asset"]==g.sha and iris["frames"]==panel["length"]+1,"인사 안구 대조표의 시간 또는 지문 오류")
        panel["eyeEvents"]=events(iris)
        panel["info"]="인물 기준으로 왼눈과 오른눈을 표시합니다. 눈 표본 버튼으로 얼굴을 확대하고 방향키로 앞뒤 움직임을 보세요."
    route=read(folder,"source/optics.json")
    title = route["title"]
    meta=dict(size=glb_path.stat().st_size,asset=g.sha,nodes=nodes,bones=bones,clips=labels,
              axes=axis_table(g,read(folder,"joints.json")), yoga=list(yoga.marks()),
              face=[config['face']['center_m'][0],config['face']['center_m'][2],-config['face']['center_m'][1]],
              worn=states["worn"],base=states["base"],height=height,
              seat=round(report["movements"]["SitStand"]["frames"][41]["hip_mm"][1]*.001-.062,4))
    if plan.get("integration"):
        from . import wardrobe
        wardrobe.setup(meta,report,plan)
        meta["lens"]=(config.get("perspective") or {}).get("distance_m",height*.57)
    # 실물 GLB의 얼굴 키만 골라 정지 회전에서 표정별로 사용한다.
    if review:
        from .face_sweep import evaluate
        ledger,meta["faceStudy"],faces=evaluate(folder,g,display=True)
        report["face_sweep"]=ledger
    else:
        from .face_section import _settings
        faces=_settings(g,plan)
    meta["faceStates"]={name:dict(rotations=pose["rotations"],weights={
        key:[[i,float(v)]for i,v in enumerate(values)]
        for key,values in pose["weights"].items()})for name,pose in faces.items()}
    if (folder/"delivery.json").is_file():
        cap=Path(read(folder,"delivery.json")["exchange"]).parent
        meta["gazePath"]="../"+cap.as_posix()+"/appearance/gaze.html"
        if trial is not None:
            meta["gazePath"]=Path(os.path.relpath(folder/cap/"appearance/gaze.html",trial)).as_posix()
    from .standard_motion import hand_shader, packed
    if "handoff" in plan:
        meta["lens"]=(config.get("perspective") or {}).get("distance_m",height*.57)
        meta["hello"]=route["clip"]
        if not plan.get("integration") and meta["hello"] in labels:
            hello=meta["hello"]
            flights=report["movements"][hello].get("performance",{}).get("hops",[])
            if flights:
                labels[hello].update(label="점프 인사",detail="양팔과 착지",initial=flights[0]["peak"]-1,
                    steps=[("준비",0),*((f"{i}차 도약",x["peak"]-1) for i,x in enumerate(flights,1)),
                           ("복귀",labels[hello]["length"])])
    if hands:
        meta["handStudy"]=report["hands"]
    shared=hand_shader(_shared())
    shared+="\n"+"\n".join((HERE/k).read_text("utf8") for k in
                            ("grasp_view.js","hand_view.js","movement_hands.js"))
    engine=(HERE/"movement.js").read_text("utf8").replace("// @shared",shared)
    engine=engine.replace("// @face-curves",(HERE/"face_controls.js").read_text("utf8"))
    code=(HERE/"movement.html").read_text("utf8")
    if "outfit" in meta:
        code=code.replace('data-mode="base">소체','data-mode="base">옷 숨김')
    if "lens" in meta:
        code=code.replace('<span class="tag">직교 · 24 FPS</span>',
                          '<button class="tag" id="projectionBtn" aria-label="원근 전환" title="직교와 원근 전환">직교 · 24 FPS</button>')
    raw=b64encode(gzip.compress(glb_path.read_bytes(), compresslevel=5, mtime=0)).decode("ascii")
    for key,value in dict(NAME=escape(title),TINT="#eff7f6",SPOT="#5ab8a7",
                          EYES="../Gaze.html",BACK="Start.html",
                          META=json.dumps(meta,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c"),
                          ENGINE=engine.replace("</script","<\\/script"),
                          HANDS=packed(hands.read_bytes()) if hands else "", BYTES=raw).items():
        code=code.replace("%%"+key+"%%",value)
    return code

def _run(folder, native, exchange, dest, *, bands=False, between=None):
    exe=environment.blender()
    need(exe,"Blender가 필요합니다.")
    worker=HERE/("movement_probe.py" if between is None else "inbetweens.py")
    if between is not None:
        need(not bands,"단면과 프레임 사이의 검사를 구분하세요.")
        (dest.parent/"ranges.json").write_text(json.dumps(between,allow_nan=False),encoding="utf8")
    cmd=[str(exe),"-b","--factory-startup","--disable-autoexec","-t","5","--python-exit-code","2",
         "-P",str(worker),"--",str(folder),str(native),str(exchange),str(dest)]
    if bands:
        cmd.append("bands")
    env={k:v for k,v in os.environ.items() if k.upper() not in ("PYTHONPATH","PYTHONHOME","PYTHONSTARTUP")}
    result=subprocess.run(cmd,cwd=ROOT,capture_output=True,env=env,timeout=1700)
    msg=(result.stdout+result.stderr).decode("utf8","replace")
    need(not result.returncode and dest.is_file(),"동작 대조 실패\n"+msg[-1500:])
    return read(dest.parent,dest.name)


def check_bands(arg):
    return inspect_motion(arg)


def inspect_motion(arg,between=None):
    folder,plan,capture,glb=assets.delivery(arg)
    meta=read(folder,"delivery.json")
    native=safe(folder,plan["name"]+".blend",file=True)
    active=safe(capture,"appearance/mapping.npz",file=True)
    for item in (native,active):
        need(sha(item)==meta["files"][item.relative_to(folder).as_posix()],"인계 자료의 지문이 변경됐습니다.")
    need(sha(safe(folder,"joints.json",file=True))==read(folder,"review_lock.json")["inputs"]["joints.json"],
         "잠근 단면 등록이 변경됐습니다.")
    scratch=safe(ROOT,"runtime/transient")
    scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch,prefix="movement-") as p:
        result=_run(folder,native,safe(capture,"exchange/asset.glb",file=True),Path(p)/"check.json",
                    bands=between is None,between=between)
        need(result["asset"]==sha(glb)==meta["files"][glb.name] and
             result["native"]==sha(native)==meta["files"][native.name],"동작 검사 도중 인계본 변경")
        return result


def _home(folder, capture, report, *, trial=None):
    cfg=read(folder,"source/optics.json")
    title=escape(cfg["title"])
    rows=[]
    for key,t in report["movements"].items():
        count=sum(1 for row in t["frames"]if any(q for flag,q in row["cuts"].items()if flag!="shared_seam"))
        rows.append("<tr>"+"".join("<td>"+v+"</td>" for v in (WATCH[key][0] if key in WATCH else "인사",str(len(t["frames"])),
                    str(t["checkpoints"]),f'{t["hip_travel_mm"]:.0f} mm',f'{t["peak_knee_deg"]:.1f}°',
                    str(count)))+"</tr>")
    max_skin=max(row["max_mesh_mm"]for row in report["movements"].values())
    max_joint=max(row["max_joint_mm"]for row in report["movements"].values())
    q=capture.relative_to(folder).as_posix()
    local_gaze="../"+q+"/appearance/gaze.html"
    local_home="../../../../models/"+read(folder,"plan.json")["name"]+"/Start.html"
    if trial is not None:
        local_gaze=Path(os.path.relpath(capture/"appearance/gaze.html",trial)).as_posix()
        local_home="../Start.html"
    require=read(capture,"appearance/gaze.json")
    gaze=require.get("combined",{})
    brow=("표정과 상하·좌우 시선, 감기를 함께 확인하세요." if not cfg.get("brow")
          else "시선 화면에서 한쪽 감기와 눈썹의 양끝을 따로 조작할 수 있습니다.")
    layers=sorted({len(spec["blink"]) for part in read(folder,"plan.json")["gaze"]["lids"].values()
                   for spec in part.values()})
    oral=(f'구강의 색면과 지지 피부를 {len(gaze["oral"]["rows"])}개 조합에서 대조했습니다.'
          if gaze.get("oral") else "구강 내부 정밀 대조는 미측정입니다. 실제 입선과 개구를 확대해 확인하세요.")
    notice="원화의 그림자와 보이지 않은 면은 추정이다. 제작자가 점수 없는 관찰과 수치 검토를 차례로 진행했다. 독립 감사와 다른 엔진, 천의 실시간 물리 시뮬레이션은 포함하지 않았다."
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · 검토 기록</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#edf1f3;color:#1a2a3d;font:15px/1.7 'Malgun Gothic',system-ui,sans-serif;word-break:keep-all}}
main{{margin:auto;max-width:1024px;padding:clamp(16px,4vw,54px)}}header,section{{padding:clamp(18px,3vw,35px);border:1px solid #d9e0e4;background:#fff;margin-bottom:16px;border-radius:19px}}
header{{display:flex;align-items:center;justify-content:space-between;gap:22px;flex-wrap:wrap}}h1,h2{{letter-spacing:-.04em;line-height:1.3;margin:8px 0}}
h1{{font-size:clamp(25px,4vw,34px)}}h2{{font-size:21px}}small{{font-weight:bold;color:#087765;letter-spacing:.11em;font-size:12px}}
p{{color:#465a6e;margin:13px 0 4px}}nav{{display:flex;gap:7px;flex-wrap:wrap}}a{{color:#154d76}}nav a{{font-weight:bold;padding:10px 14px;border-radius:11px;text-decoration:none;color:#243a4b;background:#e9eff3;font-size:14px}}nav a:first-child{{background:#192c3f;color:#fff}}
table{{width:100%;border-collapse:collapse;margin:13px 0;font-size:14px;font-variant-numeric:tabular-nums}}
td,th{{text-align:right;padding:10px 9px;border-bottom:1px solid #e5eaee;white-space:nowrap}}th{{color:#475970;background:#f0f4f6;font-size:13px}}td:first-child,th:first-child{{text-align:left}}
.scroll{{overflow-x:auto}}code{{overflow-wrap:anywhere;font-size:11px}}strong{{color:#152a3d}}
</style></head>
<body><main><header><div><small>D3D　/　24 FPS</small><h1>{title} 검토 기록</h1></div>
<nav><a href="Showroom.html">전신 동작</a><a href="Showroom.html#Yoga">요가 테스트</a><a id="gaze" href="../Gaze.html">시선과 표정</a><a id="model" href="../../Start.html">모델 홈</a></nav></header>
<section><small>01　/　전신</small><h2>전신 동작과 요가 테스트</h2>
<p>요가 테스트에서 목 6방향과 정면 응시, 양팔 비틀기를 구간별로 선택할 수 있습니다. O는 360° 회전, F는 얼굴 확대입니다. 관절별 단독 회전에서 등록한 본과 축을 고릅니다.</p><p>동작을 고르면 대표 자세에서 멈춥니다. <strong>나란히</strong>로 착장과 소체를 같은 각도에서 비교하세요. 좌우 방향키는 한 프레임씩 이동하고 B는 관절선을 켭니다. 앉기는 가상 좌판을 기준으로 합니다. 소체가 맨발로 보일 때도 착장의 발 위치를 유지하므로 바닥과 발바닥 사이에 밑창만큼의 간격이 남습니다.</p>
<div class="scroll"><table><thead><tr><th>동작</th><th>전체 프레임</th><th>두 형식 대조</th><th>골반 높이 변화</th><th>최대 무릎 굽힘</th><th>교차 프레임</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p>실제 교환본의 밑창과 무릎, 골반, 양쪽 다리와 지정한 의상 면을 전 프레임에서 검사했습니다. 검사한 옷은 {escape(", ".join([*report.get("panels",read(folder,"clothing.json")["garment"]),*report.get("sleeves",{})]))}입니다. 양쪽 다리끼리, 하의와 하체·아래팔, 별도 등록한 소매와 팔이 겹친 프레임을 셉니다. 이어진 변과 분할점은 제외합니다. 장식과 모발의 모든 교차를 포함하지 않습니다.</p>
<p>저장한 편집본과 교환본의 주요 시점 {sum(v['checkpoints']for v in report["movements"].values())}개를 대조한 최대 차이는 관절 {max_joint:.4f} mm, 검사 부품의 대응 정점 {max_skin:.4f} mm입니다. <a href="report/motion.json">검사 기록 보기</a></p>
</section>
<section><small>02　/　얼굴</small><h2>안구와 눈꺼풀</h2><p>시선·감기 {len(require["rows"])}자세와 표정·착장 {len(gaze.get("rows",[]))}자세를 검사했습니다. {brow} 45°와 90°에서 눈꺼풀과 앞머리를 비교하세요.</p>
<p>{oral} 등록된 감기 단계 수는 부품별로 {' · '.join(map(str,layers))}입니다.</p></section>
<section><small>03　/　편집</small><h2>Blender에서 열기</h2><p>기존 인사는 기본 동작입니다. 텍스트 편집기에 있는 ▶ 번호별 동작 스크립트를 확인한 뒤 Alt + P로 실행하면 해당 동작의 본과 의상 키가 함께 바뀝니다. 자동 실행은 필요하지 않습니다. 외부 프로그램에서는 GLB의 이름별 클립을 선택하세요.</p>
<p>{notice}</p><p><code>{escape(folder.name)}<br>GLB SHA-256　{report["asset"]}</code></p></section>
</main>
<script>if(location.pathname.includes('/projects/')){{
document.getElementById("gaze").href={json.dumps(local_gaze)};
document.getElementById("model").href={json.dumps(local_home)};
}}</script></body></html>"""

def comparison(folder, capture):
    """카메라가 같은 이전 승인 사진과 새 사진만 한 화면에 넣는다. 이전 3D 파일을 포함하지 않는다."""
    origin_path = folder/"reference/origin.json"
    if not origin_path.is_file():
        return None
    reference = read(folder, "reference/origin.json")
    older = reference.get("old","")
    if not older or Path(older).name!=older:
        return None
    previous = safe(folder.parent, older)
    if not (previous/"delivery.json").is_file():
        return None
    old=read(previous, "delivery.json")
    current=read(folder, "delivery.json")
    if not all(old["files"].get(k)==v for k,v in reference["files"].items()):
        raise ValueError("이전 제작본의 지문이 다릅니다.")
    old_stage=safe(previous,old["exchange"]).parent
    shots={}
    pictures=[]
    pose_keys=("yaw","elevation","state","center","span_m","distance_m","vfov","ibl_rotation","channel")
    def secured(root, stage, name, delivery):
        path=safe(stage,"appearance/"+name,file=True)
        need(delivery["files"].get(path.relative_to(root).as_posix())==sha(path),"이전 승인 사진 지문 불일치")
        return path
    for ix,(root, stage, delivery) in enumerate(((previous,old_stage,old),(folder,capture,current))):
        views=secured(root,stage,"views.json",delivery)
        doc=read(views.parent,views.name)
        data={}
        for shot in doc["shots"]:
            label=shot["id"]
            if label not in ("face_base_000","face_base_045","face_base_090"):
                continue
            props=[doc["size"]]+[shot.get(k)for k in pose_keys]
            if ix and props!=shots.get(label):
                return None
            shots[label]=props
            path=secured(root,stage,"images/"+label+".png",delivery)
            data[label]=b64encode(path.read_bytes()).decode("ascii")
        pictures.append(data)
    if not pictures[0] or set(pictures[0])!=set(pictures[1]):
        return None
    images=[]
    for key in sorted(shots):
        images.append('<div class="pair" hidden>'+''.join(
            '<figure><img alt="'+alt+'" src="data:image/png;base64,'+z[key]+'"><figcaption>'+alt+'</figcaption></figure>'
            for z,alt in zip(pictures,("적용 전","적용 후"),strict=True))+'</div>')
    template="""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>!TITLE! · 눈매 전후 비교</title><style>
body{background:#edf1f3;font:15px/1.65 "Malgun Gothic",system-ui,sans-serif;color:#192738;margin:0}
main{max-width:1100px;padding:3vw;margin:auto}header,nav,.pair{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
header{justify-content:space-between;margin:20px 0}button,a{font:inherit;text-decoration:none;cursor:pointer;color:#243548;background:#fff;border:0;padding:9px 15px;border-radius:10px}
button[aria-pressed=true],a{color:white;background:#18283e}h1{font-size:clamp(20px,4vw,32px);margin:5px 0}p{color:#53616b;word-break:keep-all}
.pair[hidden]{display:none}figure{flex:1;background:#fff;border-radius:14px;overflow:hidden;margin:0;position:relative}figcaption{font-weight:bold;position:absolute;left:10px;top:7px;background:#fff9;border-radius:7px;padding:5px 9px}
img{width:100%;display:block}footer{display:flex;flex-wrap:wrap;gap:9px}
small{font:13px Consolas,monospace;color:#406078}
@media(max-width:630px){figure{flex-basis:100%}img{max-height:38vh;object-fit:contain}button{padding:8px 11px}}
</style></head><body><main>
<header><div><small>D3D　/　FACE</small><h1>!TITLE! · 눈매 전후 비교</h1></div>
<nav><button>정면</button><button>45°</button><button>90°</button></nav></header>
!IMAGES!
<p>두 파일의 소체를 같은 배율·중심·광원 방향에서 촬영한 원본입니다. 눈썹의 높이, 홍채의 폭과 볼로 이어지는 눈꺼풀을 비교하세요.</p>
<small>!OLD!　→　!NEW!</small>
<footer><a href="Start.html">검토 기록</a><a href="Showroom.html">전신 동작</a><a id="eyes" href="../Gaze.html">시선·표정</a></footer>
<script>const buttons=[...document.querySelectorAll('button')],pairs=[...document.querySelectorAll('.pair')];
buttons.forEach((b,i)=>b.onclick=()=>{buttons.forEach((s,j)=>{s.setAttribute('aria-pressed',String(i===j));pairs[j].hidden=i!==j})});buttons[0].click();
if(location.pathname.includes('/projects/'))document.getElementById("eyes").href="!EYES!"</script>
</main></body></html>"""
    title=read(folder,"source/optics.json")["title"]
    return (template.replace("!TITLE!",escape(title)).replace("!OLD!",escape(older))
            .replace("!NEW!",escape(folder.name)).replace("!EYES!","../"+capture.relative_to(folder).as_posix()
            +"/appearance/gaze.html").replace("!IMAGES!","".join(images)))


def deliver_model(arg, previous=None, face_before=None, *, keep_width=False, check_socket=False, ribbon=None,
                  lid_before=None, earlier_depth=False, origin_portrait=False, trial=None):
    """검증한 현재 인계의 교환 파일 하나와 그 편집본만 읽고, 프로젝트 검토 홈을 준비한다."""
    from . import lid_check
    face_before=lid_check.options(lid_before,face_before,earlier_depth,keep_width,check_socket)
    need(ribbon is None or (bool(ribbon) and check_socket),"허리 리본 재단 비교에는 --check-socket과 이전 인계를 지정하세요.")
    need(not check_socket or face_before,"안와 윤곽 수선 검사는 --face-before에 이전 인계 번호를 지정하세요.")
    need(not keep_width or face_before,"폭·턱 고정 검사는 --face-before에 이전 인계 번호를 지정하세요.")
    folder,plan,capture,glb=assets.delivery(arg)
    meta=read(folder,"delivery.json")
    native=safe(folder,plan["name"]+".blend",file=True)
    need(sha(native)==meta["files"][native.name],"편집본의 지문이 변경됐습니다.")
    exchange=safe(capture,"exchange/asset.glb",file=True)
    active=safe(capture,"appearance/mapping.npz",file=True)
    need(sha(active)==meta["files"][active.relative_to(folder).as_posix()],"대응표가 바뀌었습니다.")
    local=safe(folder,"Review") if trial is None else trial
    if trial is not None:
        from .delivery_trial import validate_destination
        validate_destination(folder, trial)
    expected={"report/motion.json","Showroom.html","Start.html"}
    from . import motion_frames
    supplemental = motion_frames.pending(folder,capture)
    if supplemental:
        expected.add("report/framing.html")
    if plan.get("integration"):expected.update(("report/footwear.html","report/surface.html"))
    boards={"walking":"인사 · 걷기 · 달리기 · 앉기","jump_shuffle":"도약 · 착지 · 셔플",
            "neck":"목 · 정면 응시","twist":"위팔 · 몸통 · 의자 자세",
            "balance":"전사 자세 · 균형 · 발목","base":"가림을 걷은 전신","focus":"정면 응시와 손바닥 확대"}
    expected.update("images/"+k+".webp"for k in boards)
    poster="images/folds.webp"
    if (local/poster).is_file():
        expected.add(poster)
    film_files={"Motion.mp4","report/film.json"}
    video_present=any((local/k).exists() for k in film_files)
    if video_present:
        expected.update(film_files)
    prior_image="images/joints.webp"
    retained=(local/prior_image).is_file()
    if previous or retained:
        expected.add(prior_image)
    compare=comparison(folder,capture) if trial is None else None
    from .pose_batch import ReviewAsset
    projected=ReviewAsset(glb)
    final={}
    if plan.get("integration"):
        from . import integration
        checklist,inventory=integration.final_inventory(folder,projected,capture)
        final["body_check"]=checklist
    if ("handoff" in plan or plan.get("integration",{}).get("motion")=="active"
            or (folder/"source/nape.json").is_file()):
        from .morph_width import require
        final["morph_programs"]=require(projected)
    if origin_portrait:
        from .portrait_pair import create
        need("integration" in plan and not compare,"원래 프로젝트의 전후 사진 또는 별도 파생 비교 중 하나만 선택하세요.")
        compare=create(folder,projected)
    if compare or (local/"Portrait.html").is_file():
        expected.add("Portrait.html")
    if local.exists():
        need(not local.is_symlink() and not getattr(local,'is_junction',lambda:False)(),"검토 폴더 연결을 허용하지 않습니다.")
        names={p.relative_to(local).as_posix()for p in local.rglob("*") if p.is_file()}
        if names:
            need(names==expected|{"checksums.sha256"},"기존 검토 자료와 새 검토 홈을 구분하세요.")
            need(read(local,"report/motion.json")["asset"]==sha(glb),"다른 교환본의 검토 자료입니다.")
            listed=read_index(local)
            need(listed=={n:sha(safe(local,n,file=True))for n in expected},
                 "기존 검토 홈에 수동 수정이 있습니다.")
    scratch=safe(ROOT,"runtime/transient")
    scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch,prefix="movement-") as p:
        temp=Path(p)
        (temp/"report").mkdir()
        report=_run(folder,native,exchange,temp/"report/motion.json")
        need(report["asset"]==sha(glb) and report["native"]==sha(native),"동작 측정 이후 파일이 바뀌었습니다.")
        need(all(x["comparison"]=="vertices" for x in report["movements"].values()),
             "대응표에 의한 실제 정점의 이동을 확인하세요.")
        need(report["conform"],"동작 대조가 완료되지 않았습니다. "+str(summary(report)))
        report["observations"]=confirmation.details(folder,capture,report)
        if "morph_programs" in final:
            report["morph_programs"]=final["morph_programs"]
        from . import iris_track
        need(projected.sha==report["asset"],"검사한 교환본이 달라졌습니다.")
        report["greeting_eyes"]=iris_track.measure(folder,projected)
        if plan.get("integration") and 'wardrobe' not in report:
            from . import wardrobe
            wardrobe.replay(projected,folder,report)
        from .hand_port import prepare
        hands=prepare(folder,projected,plan,report,temp)
        page=view(folder,glb,report,projected=projected,hands=hands,trial=trial)
        (temp/"Showroom.html").write_text(page,encoding="utf8",newline="\n")
        report["title"]=read(folder,"source/optics.json")["title"]
        if plan.get("integration"):
            from . import wardrobe
            need(inventory["estimate"]["asset"]==report["asset"] and sha(active)==meta["files"][active.relative_to(folder).as_posix()],
                 "안구·접합 검사 이후 GLB 또는 정점 대응표가 바뀌었습니다.")
            report["body_check"]=inventory
            wardrobe.sheet(native,projected,folder,report,temp/"report/footwear.html")
            from . import surface_field
            report["surface_field"]=surface_field.create(folder,projected,report,temp/"report/surface.html")
        report["turns"]=turns.capture(temp/"Showroom.html",temp/"images",report)
        need(set(report["turns"])==set(boards),"회전표 파일 누락")
        if supplemental:
            report["framing"]=motion_frames.capture_missing(folder,capture,projected,temp/"report/framing.html")
        # 추가 항목도 기존 홈의 수동 변경을 확인한 뒤에만 만든다.
        from scripts.fullbody import body as body_part
        part=body_part(folder)
        if any(k.startswith("KneeFold_r_") for p in projected.parts[part] for k in p.targets):
            from .flexion_plate import plate
            report["fold_comparison"]=plate(glb,part,report["title"],temp/poster)
            expected.add(poster)
            boards["folds"]="무릎 뒤 단면 비교"
        elif poster in expected:
            raise ValueError("원래 있던 무릎 보정이 누락되었습니다.")
        if previous or retained:
            boards["joints"]="무릎과 팔꿈치 전후"
            if previous:
                from .hinge_plate import capture as compare_hinges
                report["hinges"]=compare_hinges(previous,folder,glb,temp/prior_image)
            else:
                report["hinges"]=read(local,"report/motion.json")["hinges"]
                need(report["hinges"]["after"]==report["asset"],"같은 비교표를 유지할 수 없습니다.")
                (temp/prior_image).write_bytes(safe(local,prior_image,file=True).read_bytes())
        from . import face_section
        from .face_sweep import lid_report
        report["face_sweep"]["eyelids"]=lid_report(folder,projected,active)
        report["face_sections"]=face_section.measure(folder,projected)
        prior_face=face_section.source(folder,capture,face_before)
        if lid_before:
            report["face_sweep"]["lid_check"]=lid_check.compare(
                folder,capture,lid_before,projected,active,report["face_sweep"],face_before,prior_face,
                earlier_depth=earlier_depth)
        if check_socket:
            from .face_sweep import socket_report
            report["face_sweep"]["socket_check"]=socket_report(
                folder,face_before,prior_face,projected,active,report["face_sweep"],ribbon=ribbon)
        if keep_width:
            report["face_sections"]["depth_check"]=face_section.depth_delivery(
                folder,face_before,prior_face,projected,active)
        previous_page=(local/"Start.html").read_text("utf8") if (local/"Start.html").exists() else ""
        if prior_face is None and "<!--oblique-head-->" in previous_page:
            begin=previous_page.index("<!--oblique-head-->")
            end=previous_page.index("<!--/oblique-head-->")+len("<!--/oblique-head-->")
            sheet=previous_page[begin:end]
            need(report["asset"] in sheet,"현재 얼굴의 지문이 다릅니다.")
            history=read(local,"report/motion.json")
            earlier=history["face_sections"]
            prior_lids=history.get("face_sweep",{}).get("lid_check")
            if prior_lids:
                first=prior_lids.get("earlier_depth")
                need(prior_lids["source"]==earlier.get("before") and prior_lids["current"]==report["asset"]
                     and prior_lids["poses"].keys()==report["face_sweep"]["poses"].keys()
                     and (not first or (first["prior"]==prior_lids["source"]
                                        and first["current"]==prior_lids["prior"])),
                     "눈꺼풀 전후 자료와 앞볼 측정의 인계가 다릅니다.")
                report["face_sweep"]["lid_check"]=prior_lids
            restore=history.get("face_sweep",{}).get("socket_check")
            if restore:
                need(restore.get("prior")==earlier.get("before") and restore["current"]==report["asset"],
                     "안와 윤곽선의 전후 자료가 이 인계와 다릅니다.")
                report["face_sweep"]["socket_check"]=restore
            if earlier.get("earlier_contour"):
                report["face_sections"]["earlier_contour"]=earlier["earlier_contour"]
            if earlier.get("before"):
                report["face_sections"]["before"]=earlier["before"]
                if earlier.get("depth_check"):
                    fixed=earlier["depth_check"]
                    need(fixed["prior"]==earlier["before"] and fixed["current"]==report["asset"],
                         "전후 가로 폭을 대조한 대상이 다릅니다.")
                    report["face_sections"]["depth_check"]=fixed
        else:
            if prior_face:
                report["face_sections"]["before"]=sha(prior_face)
            sheet=face_section.plate(folder,projected,report["face_sections"],prior_face)
        (temp/"report/motion.json").write_text(json.dumps(report,ensure_ascii=False,
                allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
        from .face_sweep import overview
        home=_home(folder,capture,report,trial=trial)
        if supplemental:
            home=home.replace("</nav>",'<a href="report/framing.html">도약 구도 보완</a></nav>',1)
        if hands:
            home=home.replace("</nav>",'<a href="Showroom.html#hands">손가락 시범</a>'
                              '<a href="Showroom.html#grip">파지 시범</a></nav>',1)
        if plan.get("integration"):
            from .wardrobe import navigation
            home=navigation(home,report)
        home=home.replace("</nav>",'<a href="#frontFaces">안면 정밀 검사</a></nav>',1)
        sheet=overview(report["face_sweep"])+sheet
        home=home.replace("</nav>",'<a href="#cheek">볼·턱 사선</a></nav>',1)
        home=home.replace("<section><small>02　/　얼굴",sheet+"<section><small>02　/　얼굴",1)
        need("<!--oblique-head-->" in home,"얼굴 비교를 열 위치가 없습니다.")
        links=" ".join(f'<a class="viewlink" href="images/{key}.webp" target="_blank" rel="noopener">{label}</a>'
                       for key,label in boards.items())
        gallery=('<section><small>8방향 비교 · 국소 확대</small><h2>정면부터 뒤 사선까지</h2>'
                 '<p>전신 표는 같은 프레임을 왼쪽부터 45° 간격으로 회전해 보여 줍니다. 확대 표는 고개와 손을 돌리는 순서대로 세 시점을 비교합니다.</p>'
                 f'<p class="jump">{links}</p></section>')
        home=home.replace("</header>", "</header>"+gallery+confirmation.sections(report))
        home=home.replace("document.getElementById(\"model\").href", "document.querySelectorAll('.eye-link').forEach(a=>a.href=document.getElementById('gaze').href);document.getElementById(\"model\").href")
        if "Portrait.html" in expected:
            prior=compare or safe(local,"Portrait.html",file=True).read_text("utf8")
            (temp/"Portrait.html").write_text(prior,encoding="utf8",newline="\n")
            title="두상 이식 전후" if origin_portrait else "눈매 전후"
            home=home.replace("</nav>",f'<a href="Portrait.html">{title}</a></nav>')
        if video_present:
            from .film import with_film
            info=read(local,"report/film.json")
            need(info["asset"]==report["asset"] and info["video"]==sha(local/"Motion.mp4"),
                 "기존 동작 영상과 인계 지문 불일치")
            for item in film_files:
                shutil.copyfile(safe(local,item,file=True),safe(temp,item))
            home=with_film(home,info)
        (temp/"Start.html").write_text(home,encoding="utf8",newline="\n")
        receipt="".join(sha(temp/file)+"  "+file+"\n" for file in sorted(expected))
        (temp/"checksums.sha256").write_text(receipt,encoding="utf8",newline="\n")
        local.mkdir(exist_ok=True)
        safe(local,"report").mkdir(exist_ok=True)
        safe(local,"images").mkdir(exist_ok=True)
        for name in [*sorted(expected),"checksums.sha256"]:
            os.replace(temp/name,safe(local,name))
    return dict(entry=(local/"Start.html").relative_to(ROOT).as_posix(),asset=report["asset"],
                results=summary(report),next="공식 collect로 모델 홈의 검토 자료를 갱신하세요.",**final)


def read_index(root):
    names=(root/"checksums.sha256").read_text("utf8").splitlines()
    return {row[66:]:row[:64] for row in names if row[64:66]=="  "}


def summary(report):
    from .limb_guard import first_flags
    return {k:dict(joints=q["max_joint_mm"],surface=q["max_mesh_mm"],
                   limb_error=first_flags(q.get("limbs",{})),
                   track_error=None if q["tests"].get("shape_tracks",True) else q["shape_tracks"]["worst"],
                   stitches={} if q["tests"].get("stitches",True) else q["stitches"],
                   bands=q.get("posed_bands",{}).get("failures",{}),
                   failed=[v for v,b in q["tests"].items() if not b],
                   inspect={flag:dict(peak=val["peak"],at=val["first_peak"],frames=len(val["frames"]))
                            for flag,val in q["contacts"].items()
                            if flag!="shared_seam" and val["peak"]})
            for k,q in report["movements"].items()}
