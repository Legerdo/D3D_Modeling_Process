"""전신 연결 시험의 역할·원본 보호, 선발 전 호환성 확인과 크기 계측."""
from pathlib import Path
from collections import Counter
import numpy as np

from .base import ROOT,read,need,safe,sha


def roles(plan,appearance):
    """한 피부를 쓰던 작업도 읽는다. 분리 작업에서 명칭을 추정하지 않는다."""
    new=plan.get("integration")
    if new is None:
        skin=appearance['cheek']['part']
        from . import handoff
        if handoff.active(plan):
            return dict(body_skin=skin,face_skin=skin,motion="active",
                        activity=plan["handoff"].get("activity", handoff.activity()))
        return dict(body_skin=skin,face_skin=skin)
    need(new.get('version')==1 and new['face_skin']==appearance['cheek']['part'],"얼굴 측정 역할 불일치")
    need(new['body_skin']!=new['face_skin'],"전신 지지망과 독립 두상을 구분하세요.")
    return new


def body(folder):
    return roles(read(folder,'plan.json'), read(folder,'appearance.json'))['body_skin']


def eye_part(optics,side):
    if 'lids' in optics:
        return optics['lids'][side]
    return optics['rim']+side


def validate(folder):
    folder=Path(folder)
    plan=read(folder,"plan.json")
    cfg=read(folder,"appearance.json")
    role=roles(plan,cfg)
    need('integration' in plan,'전신 통합 설정이 없는 작업입니다.')
    drive=read(folder,'joints.json')
    need(type(drive.get("monitor",{}))==dict, "관절 감시표는 이름별 객체입니다.")
    need(plan["gaze"]["head"] in drive["joints"],"머리 기준 본의 검사 누락")
    names={q["id"] for stage in plan["stages"]for q in stage['parts']}
    trunk,face=role['body_skin'],role['face_skin']
    need({trunk,face,role['ink']}<=names and face in plan["gaze"]["skin"] and trunk in plan['form']['body']['weights'],"전신과 두상의 주체 누락")
    need(plan["form"]["refinement"]["oral"]["skin"]==face,"입술 지지면이 다른 부품에 연결됨")
    must={side:role['eyelids'].get(side) for side in ("L","R")}
    need(all(must.values()),'양쪽 안검 격자를 확인하세요.')
    covered=set()
    optical=read(folder,"source/optics.json")
    for side,row in must.items():
        name=row["part"]
        need(row['brow']in names and eye_part(optical,side)==name and name in plan["gaze"]["lids"],'시선과 눈썹 역할 누락')
        n=row["width"]*row["rows"]
        need(row["width"]>=4 and 1<=row['inner']<row['border']<row["rows"] and row["start"]>=0,"안검 행과 너비 확인")
        group={(name,i)for i in range(row["start"],row["start"]+n)}
        need(not group&covered,'안검 양쪽의 점 정의 중복')
        covered.update(group)
        use=plan["gaze"]["lids"][name][side]
        need(len(use["blink"])>=3 and use.get("up") and use.get("down"),'안검의 단계별 감기와 상하 추종 누락')
        need(plan["gaze"]["eyes"][side]["bone"]in drive["joints"],'눈 회전 본 검사 누락')
    seams=[s for s in cfg['seams'] if s['id']==role['link']]
    need(len(seams)==1 and seams[0]['closed'] and seams[0]['kind']=='continuous','닫힌 목 이음 확인')
    seam=seams[0]
    need(seam['a']['part']==trunk and seam['b']['part']==face,'목 양쪽 역할 오류')
    recipe=read(folder,"source/junction.json")
    need(recipe['parts']=={'crown':face,'trunk':trunk,'ink':role['ink']} and
         set(recipe['eye_pivots'])=={q['bone'] for q in plan['gaze']['eyes'].values()},
         '목 연결 파일의 세 망과 양안의 본 역할을 확인하세요.')
    need(role["body_input"]!=role["face_input"],"두 파생 원형이 같은 파일입니다.")
    for nm in [role["body_input"],role["face_input"]]:
        need(sha(safe(folder,'reference/'+nm,file=True))==recipe['inputs'][nm],"파생 원본 변경 "+nm)
    with np.load(safe(folder,'source/junction.npz',file=True),allow_pickle=False)as d:
        need(str(d["source_hash"])==sha(folder/'source/junction.json'),"연결 계획 변경")
        for label in ("trunk","crown","ink"):
            ids,prior=d[label+'_used'],d[label+'_mapping']
            need(np.array_equal(prior[ids],np.arange(len(ids)))and np.count_nonzero(prior>=0)==len(ids),
                 '원래 정점과 파생 정점의 대응이 다릅니다.')
        need(np.array_equal(d['joins'][0],seam['b']['vertices'])and np.array_equal(d['body_seam'],seam['a']['vertices']),"목 접합 순서가 바뀌었습니다.")
        for side,row in must.items():
            before=recipe['loops'][side]
            n=row["rows"]*row["width"]
            old=before["start"]+np.arange(n)
            need((before['rows'],before['width'])==(row['rows'],row['width']) and
                 old[0]>=0 and old[-1]<len(d["crown_mapping"]) and
                 np.array_equal(d["crown_mapping"][old],row["start"]+np.arange(n)),
                 "안검 원형과 파생망의 점 순서가 다릅니다. "+side)
        need(d['joins'].ndim==2 and len(d['joins'])==recipe['rows'] and
             len(np.unique(d['joins']))==d["joins"].size,"목 연결 단의 순서나 중복을 확인하세요.")
    foot=role['footwear']
    affected=set(foot['affected'])
    need(foot['hide'] and foot['socks'] and len(affected)==len(foot['affected']) and
         len(set(foot['hide']))==len(foot['hide']) and set(foot['hide'])<=names and
         affected<=names and not affected&set(foot['hide']) and
         set(foot['socks'])<=affected and trunk in affected and face not in affected,
         '신발과 소체 복원 부위가 겹치거나 등록이 누락됨')
    stages=plan["stages"]
    outfit=[v["id"]for v in next(q for q in stages if q['id']=='clothes')['parts']]
    grouped=[key for row in role['groups']for key in row['parts']]
    need(Counter(grouped)==Counter(outfit) and all(g['support']and set(g['support'])<=set(drive['joints'])for g in role['groups']),
         '의상 지지면·가동축 누락 또는 중복')
    need(set(role['shape_budget'])=={"max_glb_mib","max_split_ratio","max_dense_mib"},"크기 기준 항목 누락")
    if role.get("motion")=="active":
        from tools.geometry.strides import LENGTHS
        from tools.geometry.dynamic_pose import LAST
        table={r['name']:r for r in drive['clips']}
        greeting=optical['clip']
        need(drive["fps"]==24 and greeting not in LENGTHS and len(table)==len(drive["clips"])
             and all(name in table and table[name]['samples']==frames+1 and table[name].get("bands")
                     for name,frames in {**LENGTHS,greeting:LAST}.items()),'인사와 전신 시험 프레임 부족')
        need(set(table["Yoga"]["bands"])<=set(table[greeting]["bands"]),"인사에서 요가 관절 검사가 누락됐습니다.")
        cfg=role["activity"]
        need(len(set(cfg['hands']))==len(cfg["hands"])==2 and set(cfg['hands'])<=set(drive['joints'])
             and all(type(cfg[t])==int and cfg[t]>0 for t in ("balance_sample_span","hops","min_air_frames"))
             and 0<cfg["extended_deg"]<cfg["knee_deg"]<=150. and 0<cfg["lean_deg"]<90.
             and 0<cfg["stance_mm"]<cfg["lift_mm"] and 0<cfg["cushion_deg"]<140.,
             "손끝, 도약, 좌우 신전의 시연 목표를 확인하세요.")
    if not all(np.isfinite(v) and v>0. for v in role['shape_budget'].values()):
        raise ValueError("UV 분할과 버퍼 확인 예산이 필요합니다.")
    return role


def dependencies(folder,plan):
    """조립 전 원본과 파생 대응표를 둘 다 잠근다. 자료를 외부 경로에서 가져오지 않는다."""
    if "integration" not in plan:return []
    role=validate(folder)
    return [safe(folder,sub,file=True) for sub in (
        "reference/"+role['body_input'],"reference/"+role['face_input'],
        "source/junction.json","source/junction.npz","source/optics.json")]


def modules(stage):
    """기존 단일 피부 작업의 서명은 그대로 두고 파생망에서만 공용 도구를 고정한다."""
    required=["neck","transplant","upper_support"]
    if stage=="assembly":
        required+=["locomotion","dynamic_pose","reach","articulation","flexion","pose_controls",
                   "strides","joint_envelope","posture_cloth","yoga","yoga_rig",
                   "garment_binding","shoulder_ease","stitch"]
    return [Path(__file__),*(safe(ROOT,"tools/geometry/"+name+".py",file=True)for name in required)]


def estimate(g, source_sizes, budget):
    """파일이 차지한 범위와 모든 POSITION/NORMAL 델타 해제 시의 비용은 다른 값이다."""
    meshes={}; warnings=[]
    for name,items in g.parts.items():
        n=sum(len(p.xyz)for p in items)
        raw=source_sizes.get(name)
        attrs=Counter()
        dense=0;seen=set();sparse=0
        for piece in items:
            for row in piece.targets.values():
                for key,aid in row.items():
                    accessor=g.doc['accessors'][aid]
                    if key in ('POSITION','NORMAL','TANGENT'):
                        dense+=int(accessor['count'])*12
                    sparse+=int("sparse" in accessor)
                    attrs[key]+=1
                    if 'bufferView'in accessor:seen.add(accessor['bufferView'])
                    if 'sparse'in accessor:
                        for part in ('indices','values'):seen.add(accessor['sparse'][part]['bufferView'])
        size=sum(g.doc['bufferViews'][idx]['byteLength']for idx in seen)
        ratio=n/raw if raw else None
        if ratio is not None and ratio>budget["max_split_ratio"]:
            warnings.append(name+" 분할량 검토")
        meshes[name]=dict(native=raw,exported=n,ratio=ratio,targets=len(items[0].targets),
                           attributes=dict(attrs),sparse=sparse,dense=dense,buffer_bytes=size,
                           uv=all('TEXCOORD_0'in p.primitive['attributes']for p in items))
    dense=sum(m['dense']for m in meshes.values())
    size=g.path.stat().st_size
    if size>budget['max_glb_mib']*1048576:warnings.append("교환 파일 크기")
    if dense>budget['max_dense_mib']*1048576:warnings.append("복원 모프 크기")
    return dict(asset=g.sha,file_bytes=size,dense_bytes=dense,meshes=meshes,warnings=warnings,
                definition="단정도 VEC3 위치·법선·접선 변위의 이론상 복원량. 실제 GPU 메모리는 별도.")
