"""기존 가림·복원·착장과 신발만 해제한 동작을 같은 GLB에서 분리한다."""
import numpy as np

from scripts.base import need,read
from scripts.appearance import motion
from tools.geometry import footwear,heel_support


def layout(g,plan):
    role=plan["integration"]
    spec=role['footwear']
    hidden=spec["hide"]
    names=set(spec["affected"])
    base=plan["form"]["body"]["weights"]
    need(set(hidden)|names|set(base)<=set(g.parts),"착탈에 필요한 실제 메시가 없습니다.")
    upper=spec["transition_m"][1]
    keys=("SoleLower_L","SoleRaise_L","SoleLower_R","SoleRaise_R")
    controller={}
    activity={}
    for name,pieces in g.parts.items():
        labels=list(pieces[0].targets)
        need(all(list(p.targets)==labels for p in pieces),"원단의 키 순서 불일치 "+name)
        slots=[(key,labels.index(key))for key in keys if key in labels]
        need(("ShoeOff"in labels)==(name in names) and bool(slots)==(name in names),
             "신발 동작이 의도한 부위에만 있어야 합니다. "+name)
        if name not in names and name not in base:continue
        need(set(base.get(name,{}))<=set(labels),"몸 복원 키 누락 "+name)
        entry=dict(body=[[labels.index(t),v] for t,v in base.get(name,{}).items()])
        controller[name]=entry
        if name not in names:continue
        entry["off"]=labels.index("ShoeOff")
        entry["support"]=slots
        rest=g.surface(name)[0]
        offsets={}
        for target in ("ShoeOff",*(n for n,_ in slots)):
            need(all(p.weights[labels.index(target)]==0. for p in pieces),"휴식 자세에서 신발 키 활성화 "+name)
            v=np.vstack([g.sample(p,{target:1.},normals=False)[0]for p in pieces])
            delta=np.linalg.norm(v-rest,axis=1)
            ix=delta>1.e-7
            need(ix.any() and not ix[rest[:,1]>=upper].any(),"발 보정이 상체에 영향을 주거나 비어 있습니다. "+name)
            if target!='ShoeOff':
                sign=1 if target.endswith('_L')else -1
                need((rest[ix,0]*sign>0.).all(),"반대편 발이 움직입니다. "+name)
            offsets[target]=int(ix.sum())
        activity[name]=offsets
    need(role['body_skin'] in activity and not role['face_skin'] in controller,"몸과 얼굴의 복원 역할 불일치")
    return dict(hidden=hidden,controls=controller,changed=activity)


def intersections(socks,native,glb):
    """겉감과 피부·윤곽선의 실제 교차. 두 형식과 모든 남은 원단을 같은 이름으로 확인한다."""
    other=set(native)-set(socks)
    need(socks and other and set(native)==set(glb) and set(socks)<=set(native),
         "신발 해제에 필요한 원단 또는 피부가 빠졌습니다.")
    return {"/".join((key,sock,name)):len(layer[sock].overlap(layer[name]))
            for sock in socks for name in sorted(other)
            for key,layer in (("native",native),("glb",glb))}


class OpenSole:
    """운동 중 발끝이 드러나는 디자인의 발바닥 지지와 스타킹 안쪽을 함께 본다."""

    def __init__(self,g,parts,source,plan,ground,report):
        self.role=role=plan["integration"]["footwear"]
        need(plan["integration"]["body_skin"] in role["sole_surfaces"],
             "노출된 발 피부가 지지 대상에서 빠졌습니다.")
        self.g=g
        self.source=source
        floor=ground.get("plane_m",0.)
        self.plane=heel_support.plane(g,plan,floor)
        adjusted=bool(parts[plan["integration"]["body_skin"]].get("HeelOrigin",False))
        need(adjusted==(self.plane>floor),"편집본과 GLB의 맨발 기준이 다릅니다.")
        self.tolerance=ground["tolerance_mm"]
        self.selection=footwear.supports(g,role)
        if adjusted:
            # 지면을 바꾸기 전에 독립 소체에서 정한 값과 양쪽의 실제 기저 자세를 먼저 맞춘다.
            still=motion.state(g,{})
            transforms,samples={},{}
            for side in "LR":
                p=footwear.contact_points(g,self.selection[side],still,{"ShoeOff":1.},transforms,samples)
                need(abs(float(p[:,1].min())-self.plane)*1000.<=self.tolerance,
                     "신발 해제 중립에서 발과 원래 소체의 높이가 다릅니다. "+side)
        self.results={}
        self.faces={n:g.surface(n)[1]for n in role["affected"]}
        self.keys=[]
        for name in self.faces:
            blocks=parts[name].data.shape_keys.key_blocks
            for key in ("ShoeOff","SoleLower_L","SoleLower_R","SoleRaise_L","SoleRaise_R"):
                if key in blocks:
                    self.keys.append(blocks[key])
        report["wardrobe"]=dict(asset=g.sha,results=self.results,sole_surfaces=role["sole_surfaces"],
                                 floor_m=floor,off_plane_m=self.plane,
                                 **layout(g,plan))

    def sample(self,view,row):
        import bpy
        from mathutils.bvhtree import BVHTree
        stance=footwear.adjust(self.g,self.role,view,row["floor_mm"],self.plane,selection=self.selection)
        row["shoes_off"]=stance
        moves=dict(ShoeOff=1.,**stance["weights"])
        saved=[block.value for block in self.keys]
        need(not any(abs(v)>1.e-7 for v in saved),"신발을 신은 동작에 이미 해제 키가 적용됐습니다.")
        native,glb={},{}
        def build(xyz,triangles):
            return BVHTree.FromPolygons(xyz.tolist(),triangles.tolist(),all_triangles=True)
        try:
            for block in self.keys:
                block.value=moves[block.name]
            bpy.context.view_layer.update()
            for name,tri in self.faces.items():
                native[name]=build(*self.source.surface(name))
                glb[name]=build(footwear.evaluate(self.g,name,view,moves),tri)
            counts=intersections(self.role["socks"],native,glb)
            row["cuts"].update({"off/"+k:v for k,v in counts.items()})
        finally:
            for block,prior in zip(self.keys,saved,strict=True):
                block.value=prior

    def finish(self,name,rows,detail):
        note=footwear.confirm(rows,self.tolerance)
        pairs={k:v for k,v in detail["contacts"].items()if k.startswith("off/")}
        note["pair_count"]=len(pairs)
        note["passed"]=bool(note["passed"] and pairs and not any(v["peak"] for v in pairs.values()))
        self.results[name]=note
        detail["tests"]["open_footwear"]=note["passed"]


def replay(g,folder,report):
    """신발을 벗겨도 회전을 그대로 두고, 실제 밑창과 노출된 지지면의 최저점을 대조한다."""
    plan=read(folder,"plan.json")
    need(g.sha==report['asset'],"신발 해제 검사와 전신 동작 파일 불일치")
    role=plan['integration']['footwear']
    if "sole_surfaces" in role:
        need(plan["integration"]["body_skin"] in role["sole_surfaces"],
             "노출된 발 피부가 지지 대상에서 빠졌습니다.")
    selection=footwear.supports(g,role)
    ground=read(folder,'appearance.json')['grounding']
    floor=ground.get('plane_m',0.)
    plane=heel_support.plane(g,plan,floor)
    clips={a["name"]:i for i,a in enumerate(g.doc["animations"])}
    need(set(clips)==set(report["movements"]),"신발 해제 자세가 동작 수와 다릅니다.")
    controls=layout(g,plan)
    readings={}
    for label,clip in report["movements"].items():
        rows=clip['frames']
        need(rows and [r['frame']for r in rows]==list(range(1,len(rows)+1)),"신발 해제 프레임 불연속")
        for row in rows:
            view=motion.state(g,dict(animation=clips[label],seconds=row['seconds']))
            row["shoes_off"]=footwear.adjust(g,role,view,row['floor_mm'],plane,selection=selection)
        note=footwear.confirm(rows,ground['tolerance_mm'])
        need(note["passed"],label+"의 신발 해제 접지 이탈 "+str(note))
        readings[label]=note
    report["wardrobe"]=dict(asset=g.sha,results=readings,**controls)
    if "sole_surfaces" in role:
        report["wardrobe"]["sole_surfaces"]=role["sole_surfaces"]
        report["wardrobe"].update(floor_m=floor,off_plane_m=plane)
    return readings


def setup(meta,report,plan):
    """브라우저에 필요한 채널 번호와 실제 프레임의 보정량만 전달한다."""
    proof=report['wardrobe']
    need(proof["asset"]==meta["asset"],"착탈 화면이 다른 인계본입니다.")
    meta["outfit"]={key:proof[key] for key in ("controls","hidden")}
    meta["outfit"]["bareSole"]=bool(proof.get("sole_surfaces"))
    meta["outfit"]["floor"]=proof.get("floor_m",0.)
    meta["outfit"]["barePlane"]=proof.get("off_plane_m",meta["outfit"]["floor"])
    for label,clip in meta["clips"].items():
        rows=report["movements"][label]["frames"]
        need(proof["results"][label]["passed"] and len(rows)==clip["length"]+1,"신발 해제 표본 누락")
        clip["off"]=[r["shoes_off"] for r in rows]
        show=report["movements"][label].get("performance",{})
        if "hops" in show:
            meta["hello"]=label
            steps=[("준비",0)]
            for order,flight in enumerate(show["hops"],1):
                steps.extend([(str(order)+"차 도약",flight["peak"]-1),("착지",flight["end"])])
            steps.extend([("목례",round(clip["length"]*.83)),("복귀",clip["length"])])
            clip.update(label="점프 인사",detail="양팔과 착지",initial=show["hops"][0]["peak"]-1,steps=steps,
                        info="양손이 올라간 순간과 착지 때의 무릎을 비교하세요. 표정 버튼은 눈을 확대합니다.")
    if plan['integration'].get('motion')=='active':
        need('hello' in meta,"두 손 인사 실측이 없습니다.")
        meta["clips"]["Yoga"]["detail"]="깊은 신전 · 균형 · 응시"

def shots(g,plan,table,*,rests=8):
    """단독과 착장의 기존 각도는 그대로 두고 신발 해제와 두 위험 자세만 추가한다."""
    spec=plan["integration"]["footwear"]
    names=sorted(set(g.parts)-set(spec['hide']))
    ids=sorted(g.parts[n][0].node for n in names)
    films={entry["name"]:i for i,entry in enumerate(g.doc['animations'])}
    posts=[]
    def put(key,yaw,height,center,moves,params,el=0):
        _,base=motion.state(g,params)
        for part in spec["affected"]:
            item=g.parts[part][0]
            idx=str(item.node)
            values=base[idx].copy()
            for slot,label in enumerate(item.targets):
                if label in moves:values[slot]=moves[label]
            base[idx]=values
        posts.append(dict(id=key+"_"+str(yaw),category="footwear",state="off",nodes=ids,center=center,
                          span_m=height,distance_m=None,yaw=yaw,elevation=el,channel="pbr",track=True,
                          ibl_rotation=90-yaw,weights=base,**params))
    top=max(float(g.surface(n)[0][:,1].max())for n in names)
    for j in range(rests):
        put("off",45*j,top*1.10,[0.,top*.495,0.],{"ShoeOff":1.},{})
    risk=[]
    for label,sequence in table.items():
        for row in sequence:
            for side,(shoe,sock) in enumerate(zip(row['floor_mm'],row['shoes_off']['original_mm'],strict=True)):
                if shoe<1.6:
                    risk.append((sock,label,row['frame'],side))
    need(risk,"신발을 벗은 지지 표본이 없습니다.")
    selection=footwear.supports(g,spec)
    for mark,(before,n,f,s) in zip(('high','low'),(max(risk),min(risk)),strict=True):
        row=table[n][f-1]
        params=dict(animation=films[n],seconds=row['seconds'])
        view=motion.state(g,params)
        moves=dict(ShoeOff=1.,**row['shoes_off']['weights'])
        xyz=footwear.contact_points(g,selection["LR"[s]],view,moves)
        center=(xyz.min(0)+xyz.max(0))*.5
        center[1]=xyz[:,1].min()+.31*np.ptp(xyz[:,1])
        for yaw in (0,45,90):
            put(mark+"_"+n+str(f),yaw,float(top*.30),center.tolist(),moves,params,5.)
    return posts


def capture(g,folder,table,out,size=576):
    from scripts.appearance import runtime
    from scripts.base import sha
    plan=read(folder,'plan.json')
    series=shots(g,plan,table)
    out.mkdir(parents=True,exist_ok=False)
    proof=runtime.invoke(dict(action='capture',asset=str(g.path),hash=g.sha,verify_accessors=[],
                              dest=str(out),shots=series,size=size),timeout=900)
    need(not proof.get('errors') and not proof['validation']['issues']['numErrors'],"GLB 착장 렌더러 오류")
    records=[]
    for request,actual in zip(series,proof['frames'],strict=True):
        need(actual['id']==request['id'] and sha(out/(request['id']+'.png'))==actual['sha256'],
             "착장 촬영 파일·시점 오류")
        mats,_=motion.state(g,request)
        err=max(float(abs(np.asarray(actual['actual_matrices'][str(i)]).reshape(4,4).T-m).max())
                for i,m in mats.items())
        err_w=max(float(abs(np.asarray(actual['actual_weights'][k])-v).max()) for k,v in request['weights'].items())
        need(err_w<1.e-5 and err<1.e-5,"신발 해제 모프·동작의 외부 재생 불일치 "+str((request['id'],err,err_w)))
        records.append(dict(id=request['id'],yaw=request['yaw'],frame=actual['sha256'],
                            pose_error=err,weight_error=err_w))
    return dict(asset=g.sha,observations=records)

def native_compare(folder,native,g,table,out,size=576):
    """두 가지 동작을 같은 각도로 다시 연다. 프리뷰는 완성된 보고서 안에만 남긴다."""
    from pathlib import Path
    import os
    import subprocess
    from scripts import environment
    from scripts.base import ROOT,sha,write
    series=shots(g,read(folder,"plan.json"),table,rests=0)
    poses=[]
    for subset in (series[:3],series[3:]):
        sample=subset[0]
        name=g.doc['animations'][sample['animation']]['name']
        frame=next(r for r in table[name] if r["seconds"]==sample["seconds"])
        poses.append(dict(name=name,frame=frame["frame"],weights=dict(ShoeOff=1.,**frame['shoes_off']['weights']),
                           shots=subset))
    write(out/"poses.json",dict(dest=str(out),size=size,source=sha(native),native=str(native),
                                 glb=str(g.path),asset=g.sha,poses=poses))
    exe=environment.blender()
    need(exe,"배경 Blender 경로 누락")
    cmd=[str(exe),"-b","--factory-startup","--disable-autoexec","-t","4","--python-exit-code","1",
         "-P",str(Path(__file__).with_name('wardrobe_native.py')),"--","wardrobe",folder.name,"validation",str(out/"poses.json")]
    env={k:v for k,v in os.environ.items()if k.upper()not in {"PYTHONHOME","PYTHONPATH","PYTHONSTARTUP"}}
    proc=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True,timeout=600)
    need(proc.returncode==0,"신발 해제 파일 대조 중단\n"+(proc.stdout+proc.stderr).decode("utf8","replace")[-1300:])
    result=read(out,'result.json')
    need(result['asset']==g.sha and result['native']==sha(native) and
         [r['id']for r in result['frames']]==[s['id']for s in series] and all(
         sha(out/('native_'+r['id']+'.png'))==r['sha']for r in result['frames']),"편집본 재개방 사진 오류")
    return result

def sheet(native,g,folder,report,output):
    """실제 편집본과 같은 지문의 GLB 8방향·두 위험 자세를 한 파일에 보존한다."""
    import base64
    import tempfile
    from html import escape
    from pathlib import Path
    from scripts.base import ROOT,sha
    table={name:data['frames']for name,data in report["movements"].items()}
    proof=report["wardrobe"]
    need(proof['asset']==g.sha and sha(native)==report['native'],"착장 판독 원본 불일치")
    with tempfile.TemporaryDirectory(dir=ROOT/"runtime/transient",prefix="wardrobe-")as td:
        out=Path(td)
        render=capture(g,folder,table,out/'glb')
        local=native_compare(folder,native,g,table,out)
        need(all(p["intersections"] and not any(p["intersections"].values())for p in local["poses"]),
             "신발을 벗긴 뒤 발 주변 원단과 피부의 교차가 남았습니다.")
        proofs=render["observations"]
        need(len(proofs)==14 and len(local['frames'])==6 and [x['id'] for x in proofs[8:]]==
             [x['id'] for x in local['frames']],"교환본 14컷과 편집본 6컷 미일치")
        proof.update(external=render,editable=local)
        def tile(item,tag):
            key=item["id"]
            path=out/("glb/"+key+".png"if tag=="GLB"else "native_"+key+".png")
            img=base64.b64encode(path.read_bytes()).decode("ascii")
            caption=tag+'　'+str(item["yaw"])+'°'
            return f'<figure><img src="data:image/png;base64,{img}" alt="{caption}"><figcaption>{caption}</figcaption></figure>'
        blocks=['<div class="ring">'+''.join(tile(v,'GLB') for v in proofs[:8])+'</div>']
        for i,entry in enumerate(local["poses"]):
            name=entry['clip']
            f=entry['frame']
            s=table[name][f-1]
            stance=s["shoes_off"]
            before,after=stance['original_mm'],stance['after_mm']
            pair=max((j for j,h in enumerate(s["floor_mm"]) if h<=1.6),key=lambda j:abs(before[j]))
            link=f'../Showroom.html#{escape(name)}/{f}/45/off'
            side=["왼발","오른발"][pair]
            title="신발을 벗긴 뒤 가장 높이 뜬 발" if i==0 else "신발을 벗긴 뒤 가장 낮아진 발"
            blocks.append(f'<section><h2>{title}</h2><p><a href="{link}">{escape(name)} {f}f　·　3D로 보기 ↗</a>'
                          f'　{side}의 보정 전 높이 {before[pair]:.2f} mm　/　보정 후 {abs(after[pair]):.2f} mm</p>')
            items=proofs[8+3*i:11+3*i]
            blocks.append('<div class="compare">'+''.join(tile(v,tag) for tag in ('GLB','BLEND')for v in items)+'</div>')
            blocks.append(f'<p class="fine">다리에 남긴 원단과 발 주변의 등록 면 교차 0건　·　두 형식의 최대 대응점 차이 '
                          f'{max(entry["error_mm"].values()):.4f} mm</p></section>')
        markup=Path(__file__).with_name("wardrobe.html").read_text("utf8")
        frames=sum(len(v) for v in table.values())
        markup=markup.replace("%%SOLE%%","노출된 발바닥" if proof.get("sole_surfaces") else "양말 바닥")
        if proof.get("off_plane_m") is not None:
            gap=(proof["off_plane_m"]-proof["floor_m"])*1000.
            if gap>0:
                note=(f"<p>신발을 벗길 때는 다리를 길게 늘이지 않고 소체의 맨발 기준면을 씁니다. "
                      f"착장 바닥보다 {gap:.2f} mm 위에 있는 면으로부터의 거리를 표시합니다. "
                      f"다른 재생기에서 바닥을 고정하면 인물 전체를 그만큼 내려 배치하세요.</p>")
                markup=markup.replace("</header>",note+"</header>")
        html=markup.replace("%%BODY%%","".join(blocks)).replace("%%ASSET%%",g.sha).replace(
            "%%FRAMES%%",f"{frames:,}").replace("%%TITLE%%",escape(report["title"]))
        output.write_text(html,encoding="utf8",newline="\n")

def navigation(home,report):
    from urllib.parse import quote
    label=next(n for n,v in report["movements"].items() if v.get('performance',{}).get("hops"))
    jumps=report['movements'][label]['performance']['hops']
    bends=report['movements']['Yoga']['performance']['stretch']
    reaches=[c["lean_deg"]for c in bends.values()]
    drift=max(x["slide_mm"]for x in bends.values())
    links=[(f"{quote(label)}/{jumps[0]['peak']}/0/worn","점프 인사"),
           (f"Yoga/{bends['side_l']['frame']}/0/worn","왼쪽 신전"),
           (f"Yoga/{bends['side_r']['frame']}/0/worn","오른쪽 신전"),("Walk/1/45/off","신발 해제")]
    pills="".join(f'<a class="viewlink" href="Showroom.html#{t}">{caption}</a>'for t,caption in links)
    section=(f'<section><small>전신 시범　/　빠른 이동</small><h2>두 손 인사와 좌우 신전</h2>'
             f'<p class="jump">{pills}<a class="viewlink" href="report/footwear.html">신발 해제 20컷</a><a class="viewlink" href="report/surface.html">표면과 깊이</a></p>'
             f'<p>두 발이 함께 뜬 구간은 {len(jumps)}회입니다. 좌우 신전에서 골반부터 목까지의 기울기는 '
             f'{abs(reaches[0]):.1f}°와 {abs(reaches[1]):.1f}°입니다. 유지 구간의 최대 발목 이동은 {drift:.4f} mm입니다.</p>'
             '<p>옷만 숨기면 착장 속의 몸이 보입니다. 소체 복원은 몸과 발을 복구하며 신발 해제는 발의 접지 높이를 별도로 맞춥니다.</p></section>')
    data=report["body_check"]
    eyes=data["orbit"];link=data["join"];cost=data['estimate']
    v=eyes['worst']
    r="외곽을 넘은 가장 큰 거리는" if v['mm']>0 else "가장 작은 안쪽 여유는"
    section+=('<section><small>두상과 몸의 연결</small><h2>안구 외곽과 목 이음</h2>'
              f'<p>기본 {eyes["core"]}자세와 교차 {eyes["cross"]}자세에서 각 {eyes["yaw_count"]}각도를 비교했습니다. '
              f'눈을 감싸는 구의 지지선이 피부 윤곽을 넘는 자세는 {len(eyes["reported"])}개입니다. '
              f'{r} {v["deg"]:g}°에서 {abs(v["mm"]):.3f} mm입니다. 실제 가림과 표면 교차는 별도 검사입니다.</p>'
              f'<p>목의 {link["ring"]}쌍에서 분할된 정점을 포함한 {link["tested"]}개 조합을 대조했습니다. '
              f'중립의 최대 간격 {link["peak"]["position_mm"]:.5f} mm, 법선 차이 {link["peak"]["light_deg"]:.3f}°, '
              f'복원 키로 인한 이동 {link["peak"]["body_key_mm"]:.5f} mm입니다.</p>'
              f'<p>GLB {cost["file_bytes"]/1048576:.1f} MiB · 모프 변위의 예상 복원량 {cost["dense_bytes"]/1048576:.1f} MiB'
              f'　<a href="report/motion.json">자세별 수치와 범위</a></p></section>')
    return home.replace("</header>","</header>"+section,1).replace(
        "소체가 맨발로 보일 때도 착장의 발 위치를 유지하므로 바닥과 발바닥 사이에 밑창만큼의 간격이 남습니다.",
        "나란히 보기에서는 왼쪽이 착장, 오른쪽이 옷만 숨긴 상태이므로 맨발 아래에 밑창만큼의 간격이 남습니다.")
