"""저장된 편집본과 GLB를 독립 재생한다. 프로젝트 파일과 활성 사용자 장면은 수정하지 않는다."""

from pathlib import Path
import json
import math
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

from scripts.base import need, read, sha
from scripts.appearance.glb import GLB
from scripts.appearance import motion, probe
from tools.geometry.strides import LENGTHS
from tools.geometry import yoga
from tools.review import limb_guard, yoga_check, pose_batch
from tools.review.key_tracks import ShapeRoutes

BONES = ("pelvis","head","thigh_l","thigh_r","calf_l","calf_r","foot_l","foot_r",
         "ball_l","ball_r","upperarm_l","upperarm_r","lowerarm_l","lowerarm_r","hand_l","hand_r")
OBSERVE = {"Walk":[0,3,7,14,19,22,28], "SitStand":[0,12,18,28,41,56,66,84],
           "Run":[0,3,6,7,9,12,16,18], "Jump":[0,8,14,19,24,28,42],
           "Shuffle":[0,6,12,18,30,42,48,54,66,78,90,96]}


def _active(keys, clip):
    ad = keys.animation_data
    if ad:
        ad.action = None
        for track in ad.nla_tracks:
            track.mute = True
        for item in list(keys.key_blocks)[1:]:
            item.value = 0.
        slots = [slot for slot in clip.slots
                 if slot.target_id_type=="KEY" and slot.name_display==keys.name]
        if slots:
            ad.action = clip
            ad.action_slot = slots[0]


def _play(rig, objects, label):
    clip = bpy.data.actions[label]
    anim = rig.animation_data
    anim.action = None
    for track in anim.nla_tracks:
        track.mute = True
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    anim.action = clip
    anim.action_slot = next(slot for slot in clip.slots if slot.target_id_type=="OBJECT")
    for ob in objects.values():
        keys = ob.data.shape_keys
        if keys:
            _active(keys,clip)
    return [float(x) for x in clip.frame_range]


def _sample(asset, name, view):
    mats, weights = view
    items = asset.parts[name]
    idx = items[0].node
    local = asset.transform_for(idx, mats)
    labels = dict(zip(items[0].targets,weights.get(str(idx),[]),strict=True))
    return np.vstack([asset.sample(item,labels,matrices=local,normals=False)[0] for item in items])


def _angle(a,b):
    dot = (a @ b)/(np.linalg.norm(a)*np.linalg.norm(b))
    return float(np.degrees(np.arccos(np.clip(dot,-1.,1.))))


def _tree(points, faces):
    ids, inv = np.unique(faces,return_inverse=True)
    return BVHTree.FromPolygons(points[ids].tolist(),inv.reshape(-1,3).tolist(),all_triangles=True)


def arm_faces(points,triangles,joints,side,start,stop):
    """위·아래팔을 하나의 길이 좌표로 잇는다. 각 본은 1구간이고 접합단은 개별 위치다."""
    need(side in ("l","r") and 0<=start<stop<=2.,"소매 아래 팔 구간을 확인하세요.")
    center=points[triangles].mean(1)
    a,b,c=[joints[s+"_"+side]for s in ("upperarm","lowerarm","hand")]
    mask=np.zeros(len(triangles),bool)
    for i,(p,q) in enumerate(((a,b),(b,c))):
        axis=q-p
        t=(center-p)@axis/(axis@axis)
        closest=p+np.clip(t,0.,1.)[:,None]*axis
        distance=np.linalg.norm(center-closest,axis=1)
        mask|=(distance<.34*np.linalg.norm(axis))&(t>=0.)&(t<=1.)&(start<=t+i)&(t+i<=stop)
    mask&=np.sign(a[0])*center[:,0]>.9*abs(a[0])
    need(np.any(mask),"소매에 대응하는 팔 피부가 비었습니다.")
    return triangles[mask]


class Native:
    def __init__(self,objects):
        self.objects=objects

    def triangles(self,name):
        mesh=self.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        mesh.calc_loop_triangles()
        faces=np.empty((len(mesh.loop_triangles),3),np.int32)
        mesh.loop_triangles.foreach_get("vertices",faces.ravel())
        return faces

    def surface(self,name):
        ob=self.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh=ob.data
        a=np.empty((len(mesh.vertices),3),np.float32)
        mesh.vertices.foreach_get("co",a.ravel())
        m=np.asarray(ob.matrix_world)
        world=probe.convert(a@m[:3,:3].T+m[:3,3])
        faces=np.empty((len(mesh.loop_triangles),3),np.int32)
        mesh.loop_triangles.foreach_get("vertices",faces.ravel())
        return world,faces


class Clearance:
    """장비끼리 겹쳤을 때에도 같은 프레임의 부품 이름과 실제 삼각형을 남긴다."""

    def __init__(self,groups,asset,maps=None,*,contour=None):
        from tools.geometry.posture_cloth import clearance_parts,exposed
        selected,self.pairs=clearance_parts(groups)
        self.faces={}
        self.outer={}
        self.maps=maps or {}
        for group in groups:
            for boundary in ("outer","after"):
                for a,limit in group.get(boundary,{}).items():
                    surface=exposed(asset.surface(a)[1],limit,self.maps.get(a),after=boundary=="after")
                    for b in group["clear"]:
                        self.outer[(a,b)]=surface
        for k,end in selected.items():
            self.faces[k]=exposed(asset.surface(k)[1],end,maps[k] if maps is not None else None)
        self.contour=None
        if contour is not None:
            from tools.geometry.outline_pair import combined
            need(isinstance(contour,dict) and set(contour)=={"ink","skin","count","vertices"},
                 "피부 윤곽 검사 등록을 확인하세요.")
            ink,skin=contour["ink"],contour["skin"]
            end=contour["count"]
            need((ink,skin) in self.outer and any(
                item.get("after",{}).get(ink)==end and skin in item["clear"] for item in groups),
                "이너와 피부의 기존 검사 쌍이 먼저 필요합니다.")
            extra=self.outer[ink,skin]
            joined=combined(self.faces[ink],self.maps.get(ink),extra,end,contour["vertices"])
            self.outer[ink,skin]=joined
            self.contour=dict(ink=ink,skin=skin,garment=len(extra),outline=len(joined)-len(extra))
            self.dynamic=asset if isinstance(asset,Native) else None
            if self.dynamic is not None:
                self.mark=np.zeros(len(asset.objects[ink].data.vertices),bool)
                self.mark[contour["vertices"]]=True
                self.mark[end:]=True

    def test(self,geometry,parts,locations=False,*,reuse=None):
        # 한 프레임 내에서 겹칠 수 있는 부품과 실제 노출면에 대해서만 BVH를 만든다.
        if self.contour and self.dynamic is not None:
            # 편집본은 굽힘으로 사각형의 대각선이 바뀔 수 있다. 좌표는 현재 프레임의 기존 값을 쓴다.
            ink,skin=self.contour["ink"],self.contour["skin"]
            triangles=self.dynamic.triangles(ink)
            self.outer[ink,skin]=triangles[self.mark[triangles].all(1)]
            self.faces[skin]=self.dynamic.triangles(skin)
        limits={n:pose_batch.bounds(parts[n]) for n in self.faces}
        trees={} if reuse is None else reuse
        def mesh(name,faces):
            key=name,id(faces)
            if key not in trees:
                if self.contour and self.dynamic is not None and (faces is self.faces[skin]
                                                                   or faces is self.outer[ink,skin]):
                    trees[key]=geometry.tree(parts[name],faces,dynamic=(ink,skin,name))
                else:
                    trees[key]=geometry.tree(parts[name],faces)
            return trees[key]
        for a,b in self.pairs:
            visible=self.outer.get((a,b))
            if pose_batch.disjoint(limits[a],limits[b]):
                hits=[]
            else:
                source=mesh(a,self.faces[a] if visible is None else visible)
                hits=source.overlap(mesh(b,self.faces[b]))
            if a==b:
                from tools.geometry.posture_cloth import separate_contacts
                hits=separate_contacts(hits,self.faces[a],self.maps.get(a))
            yield "mount/"+a+"/"+b,(len(hits) if not locations else
                                   self.outer.get((a,b),self.faces[a])[[i for i,_ in hits]])



class Hardware:
    """각 장식마다 전체 정점이 함께 움직이는지를 편집본과 교환본에서 확인한다."""

    def __init__(self,layout,asset,maps=None):
        from tools.geometry.garment_binding import segments
        self.groups={}
        for name,ends in layout.items():
            source=asset[name] if isinstance(asset,dict)else asset.surface(name)[0]
            indices=np.arange(len(source))
            if maps is not None:
                native=np.asarray(maps[name])
                unique,indices=np.unique(native,return_index=True)
                need(np.array_equal(unique,np.arange(len(unique))),"장식 대응표에 빠진 정점이 있습니다.")
            for i,section in enumerate(segments(len(indices),ends)):
                ids=indices[section]
                self.groups[name+"."+str(i+1)]=(name,ids,source[ids])
        self.clear()

    def clear(self):
        self.worst={k:dict(mm=0.,frame=1)for k in self.groups}
        self.frames=0

    def inspect(self,parts,frame):
        from tools.geometry.garment_binding import residual
        self.frames+=1
        for label,(name,indices,home) in self.groups.items():
            error=residual(home,parts[name][indices])
            need(math.isfinite(error),"장식의 강체 변형이 유효하지 않습니다.")
            if error>self.worst[label]["mm"]:
                self.worst[label]=dict(mm=error,frame=frame)

    def outcome(self):
        return dict(frames=self.frames,tolerance_mm=.2,passed=all(v["mm"]<=.2 for v in self.worst.values()),
                    pieces=self.worst)


class Tests:
    """기본 소체에서 좌우 다리·아래팔·하의 간 접촉과 같은 부위의 국소 변형을 본다."""

    def __init__(self, asset, body, skirts, joints, sleeves=None):
        self.body = body
        surface, triangles = asset.surface(body)
        self.faces = triangles
        self.seam_ids = np.unique(surface,axis=0,return_inverse=True)[1].reshape(-1)
        size = joints["pelvis"][1] - np.mean([joints[k][1]for k in ("foot_l","foot_r")])
        hip = joints["pelvis"][1]
        self.length = float(size)
        # 높이만으로는 손가락을 하체로 잘못 읽을 수 있어 실제 팔의 좌우 위치로 나눈다.
        x,y,_ = surface[triangles].mean(1).T
        lower = (y < hip-.065*size)&(abs(x)<.306*size)
        forearms = (abs(x)>.286*size)&(y < hip+.31*size)&(y>hip-.29*size)
        self.legs = {s:triangles[lower&(sign*x>0)]for s,sign in (("L",1),("R",-1))}
        self.hands = triangles[forearms]
        core=y<joints["head"][1]+.03*size
        self.fold_faces=triangles[core]
        self.fold_zone=np.full(len(self.fold_faces),"other",dtype="<U12")
        center=surface[self.fold_faces].mean(1)
        self.fold_zone[(abs(center[:,0])<.26*size)&
                       (abs(center[:,1]-hip)<.25*size)]="hip"
        for side in ("l","r"):
            distance=np.linalg.norm(center-joints["calf_"+side],axis=1)
            region=lower[core] & (np.sign(joints["calf_"+side][0])*center[:,0]>0.)
            in_knee=region & (distance<.299*size)
            self.fold_zone[in_knee]="knee/"+side
            need(np.any(in_knee),"무릎 뒤 표면이 비었습니다.")
        # 치마 밑단 아래도 긴 양말과 토시가 이어진다. 지정한 의상과 두 발끝까지 대조한다.
        self.seam = triangles[(y<hip+.07*size)&(abs(x)<.285*size)]
        self.sleeves={}
        for name,v in (sleeves or {}).items():
            arm=arm_faces(surface,triangles,joints,*v)
            self.sleeves[name]=(arm,asset.surface(name)[1])
        self.cloth = {}
        for panel in skirts:
            p, f = asset.surface(panel)
            self.cloth[panel] = f[p[f].mean(1)[:,1] < hip+.153*size]
            need(len(self.cloth[panel]),panel+"에 확인할 하의 면이 없습니다.")
        delta = np.stack([surface[f]-surface[np.roll(f,1,axis=1)]for f in [triangles]])[0]
        lengths = np.linalg.norm(delta,axis=2)
        self.loops = {}
        for part in ("thigh","calf","upperarm","lowerarm"):
            near = np.minimum.reduce([np.linalg.norm(surface[triangles].mean(1)-joints[part+"_"+s],axis=1)
                                       for s in ("l","r")]) < .155*size
            self.loops[part] = ((lengths>.0015)&near[:,None])
        self.distance = lengths
        self._indices={}

    def tree(self,points,faces,*,dynamic=None):
        index,order=pose_batch.tree_indices(self._indices,faces,dynamic)
        return BVHTree.FromPolygons(points[index].tolist(),order,all_triangles=True)

    def folded(self,body,*,locations=False):
        """목 아래에서 서로 다른 비인접 면이 만난 수를 중복 없이 센다."""
        faces=self.fold_faces
        keys=("hip","knee/l","knee/r","other")
        skin=self.tree(body,faces)
        pairs=np.array([(i,j) for i,j in skin.overlap(skin) if i<j],int).reshape(-1,2)
        if len(pairs):
            a,b=pairs.T
            shared=self.seam_ids[faces[a]][:,:,None]==self.seam_ids[faces[b]][:,None,:]
            pairs=pairs[~shared.any(axis=(1,2))]
        a,b=pairs.T
        labels=np.where(self.fold_zone[a]==self.fold_zone[b],self.fold_zone[a],"other")
        if locations:
            return {k:faces[pairs[labels==k].ravel()] for k in keys}
        return {k:int(np.sum(labels==k)) for k in keys}

    def run(self, parts, *, shared=None):
        def layer_tree(name,faces):
            tree=self.tree(parts[name],faces)
            if shared is not None:shared(name,faces,tree)
            return tree
        body = parts[self.body]
        l, r = (self.tree(body,f)for f in self.legs.values())
        lap, hands = self.tree(body,self.seam), self.tree(body,self.hands)
        contacts = l.overlap(r)
        # 같은 사각망의 봉제선에서 내보낼 때 법선·색 때문에 갈라진 정점은 별도로 센다.
        common = sum(bool(np.any(self.seam_ids[self.legs["L"][i],None] ==
                                  self.seam_ids[self.legs["R"][j]][None,:]))for i,j in contacts)
        x = {"legs":len(contacts)-common, "shared_seam":common}
        x.update(self.folded(body))
        for name, faces in self.cloth.items():
            hem = layer_tree(name,faces)
            x["lap/"+name] = len(hem.overlap(lap))
            x["arm/"+name] = len(hem.overlap(hands))
        for name,(skin_faces,layer) in self.sleeves.items():
            x["sleeve/"+name]=len(self.tree(body,skin_faces).overlap(layer_tree(name,layer)))
        lengths = np.linalg.norm(body[self.faces]-body[np.roll(self.faces,1,axis=1)],axis=2)
        change = {part:np.round(np.percentile(lengths[m]/self.distance[m],[1,99]),4).tolist()
                  for part,m in self.loops.items()}
        return x,change


def _xyz(value):
    return np.asarray(value)[[0,2,1]]*[1.,1.,-1.]


def _measure(clip, rows, n, scale):
    h = np.asarray([r["hip_mm"][1] for r in rows])
    z = np.asarray([r["floor_mm"] for r in rows])
    rot = np.asarray([r["bend"] for r in rows])
    lateral = np.array([r["knee_width_mm"]for r in rows])
    dx = np.array([r["step_mm"] for r in rows])
    contact = z<1.6
    air = np.where(~np.any(contact,axis=1))[0]
    double = np.where(contact.all(1))[0]
    mirror = np.asarray([r["arm_step_mm"] for r in rows])
    tests = {"duration":len(rows)==n+1, "floor":z.min()>=-1.6,
             "knees":np.min(lateral)>.063*scale,
             "flex":np.max(rot)>21.,
             "settled":rows[-1]["return_mm"]<.15}
    if clip not in LENGTHS:
        tests["flex"]=bool(np.ptp(mirror)>1. or np.ptp(rot)>.1 or np.ptp(h)>.1)
    if clip in ("Walk","Run"):
        tests.update(swing=dx.min()<-.23*scale and dx.max()>.23*scale,
                     reverse=mirror[dx.argmax()]<0 and mirror[dx.argmin()]>0,
                     contacts=(len(air)>0 and len(double)==0 if clip=="Run" else len(double)>0 and not len(air)))
    if clip=="SitStand":
        tests.update(feet=bool(contact.all()), drop=h[0]-h.min()>.33*scale,
                     seat=np.min(rot[n//2])>67., pause=np.ptp(h[35:46])<1.)
    if clip=="Jump":
        tests.update(flight=len(air)>=6, takeoff=h.max()-h[0]>.15*scale, landing=bool(contact[-1].all()),
                     cushion=float(np.min(rot[28]))>37.)
    if clip=="Shuffle":
        pivot = np.array([o["toe_turn"] for o in rows])[48:]
        tests.update(alternating=z[:48,0].max()>.16*scale and z[:48,1].max()>.16*scale,
                     side=np.ptp([o['hip_mm'][0] for o in rows[48:]])>.14*scale,
                     pivot=np.ptp(pivot,axis=0).min()>18.)
    warnings = {}
    for k in rows[0]["cuts"]:
        a = [r["cuts"][k] for r in rows]
        warnings[k] = dict(peak=max(a),frames=[i+1 for i,v in enumerate(a) if v],
                           first_peak=a.index(max(a))+1)
    return dict(tests={k:bool(v) for k,v in tests.items()}, minimum_foot_mm=float(z.min()),
                peak_knee_deg=float(np.max(rot)), minimum_knee_width_mm=float(lateral.min()),
                hip_travel_mm=float(np.ptp(h)),air_frames=(air+1).tolist(),
                support_frames=(double+1).tolist(),contacts=warnings)

def check(folder, native, exchange, out, labels=None, quick=False, bands_only=False):
    glb = pose_batch.ReviewAsset(exchange)
    plan = read(folder,"plan.json")
    cfg = read(folder,"appearance.json")
    ground = cfg["grounding"]
    from scripts.fullbody import roles
    labels_by_role=roles(plan,cfg)
    body=labels_by_role['body_skin']
    surfaces=list(dict.fromkeys((body,labels_by_role['face_skin'])))
    skirts = read(folder,"clothing.json")["garment"]
    soles = sorted(ground["parts"])
    nodes = {n["name"]:i for i,n in enumerate(glb.nodes) if n.get("name") in BONES}
    need(set(BONES)==set(nodes),"전신 동작 본 누락 "+str(set(BONES)-set(nodes)))
    def joints(m):
        return {b:m[i][:3,3]for b,i in nodes.items()}
    base = joints(glb.matrices)
    bpy.ops.wm.open_mainfile(filepath=str(native),load_ui=False,use_scripts=False)
    sc=bpy.context.scene
    need(abs(sc.render.fps/sc.render.fps_base-24.)<1.e-6,"동작 속도 불일치")
    rig = next(o for o in sc.objects if o.type=="ARMATURE")
    parts = {o.get("d3d_part",o.name):o for o in sc.objects if o.type=="MESH"}
    additions=json.loads(rig.get("DrapeWatch","[]"))
    need(isinstance(additions,list) and all(k in glb.parts and k in parts and k!=body for k in additions),
         "추가 겉단의 편집본·교환본 부품 확인 실패")
    skirts=list(dict.fromkeys([*skirts,*additions]))
    sleeves=json.loads(rig.get("SleeveWatch","{}"))
    need(isinstance(sleeves,dict) and all(k in glb.parts and k in parts and k not in skirts for k in sleeves),
         "소매 관찰 부품이 누락되거나 하의와 중복됩니다.")
    equipment=json.loads(rig.get("EquipmentClearance","[]"))
    from tools.geometry.posture_cloth import clearance_parts
    protected,links=clearance_parts(equipment)
    need(all(k in parts and k in glb.parts for k in protected),"외장 간격 확인 부품이 누락됐습니다.")
    from tools.geometry.stitch import Seams
    stitches=json.loads(rig.get("StitchWatch","[]"))
    counts={name:len(ob.data.vertices)for name,ob in parts.items()}
    native_seams=Seams(stitches,counts)
    shells=json.loads(rig.get("ShellWatch","{}")) if not bands_only else {}
    need(isinstance(shells,dict) and set(shells)<=set(parts) and set(shells)<=set(glb.parts),
         "윤곽 방향을 대조할 부품이 양쪽 형식에 있어야 합니다.")
    watched=list(dict.fromkeys([*surfaces,*skirts,*soles,*sleeves,*protected,*native_seams.names,*shells]))
    geo=Tests(glb,body,skirts,base,sleeves)
    foot_groups = pose_batch.sole_groups(glb,soles,base)
    clips = {}
    modes = glb.doc.get("animations",[])
    alias = [c.get("name")for c in modes]
    need(len(alias)==len(set(alias)) and set(LENGTHS)<=set(alias),"교환본의 고유한 동작 이름을 확인하세요.")
    profile=limb_guard.Profile(glb,body,attached=surfaces[1:])
    gaze=yoga_check.Tracking(glb,plan,read(folder,"source/optics.json"))
    active=None
    if labels_by_role.get("motion")=="active":
        from tools.review import active_pose
        hello=read(folder,"source/optics.json")["clip"]
        from scripts import active_proof
        native_actions=active_proof.native(sc,rig,hello)
        glb_actions=active_proof.exchange(glb,hello)
        schedule=active_proof.compare(native_actions,glb_actions,hello)
        active=active_pose.Landmarks(glb,labels_by_role,plan,hello)
    obs=dict(OBSERVE)
    if active:
        obs[hello]=[0,12,17,21,25,29,42,51,63,68,79,96]
    obs["Yoga"]=sorted({0,yoga.TOTAL,213,226,262,272,300,305,312,319,337,347,359}
                       |{p["frame"]-1 for p in yoga.marks()})
    timeline=dict(LENGTHS)
    for c in read(folder,"joints.json")["clips"]:
        if c["name"] not in LENGTHS:
            timeline[c["name"]]=c["samples"]-1
    for name in set(alias)-timeline.keys():
        item=modes[alias.index(name)]
        t=[glb.array(s["input"]).ravel()for s in item["samplers"]]
        timeline[name]=round((max(float(d[-1])for d in t)-min(float(d[0])for d in t))*24)
    for name,n in timeline.items():
        if name not in obs:
            obs[name]=[0,n//4,n//2,3*n//4,n]
    report = dict(version=2, stations=profile.count, axes=profile.base, asset=glb.sha, native=sha(native), fps=24, watched=watched, panels=skirts, sleeves=sleeves, equipment=equipment,
                  scope="좌우 다리 사이와 목 아래 피부 전체의 비인접 면, 하체·아래팔과 등록 하의, 별도 지정한 팔과 소매, 등록한 장비와 원단의 실제 삼각형 겹침. 재질·가림과 접촉 의도는 직접 판독.",
                  actions=alias, movements=clips, quick=quick)
    if active:
        report["stored"]=dict(native=native_actions,glb=glb_actions,schedule=schedule)
    maps = {}
    adjacent = exchange.parent if exchange.parent.name!="exchange" else exchange.parent.parent
    details = adjacent/"appearance/mapping.npz"
    if details.is_file():
        with np.load(details,allow_pickle=False) as source:
            for n in watched:
                key=n+"__vertex"
                if key in source:
                    maps[n]=source[key]
    # 추가 겉감은 기본 외관 촬영의 등록 부품에 없을 수 있다. 동일한 정점·삼각형·UV
    # 대응과 스킨 가중치 검사를 적용하고, 읽기 전용으로 사용한 원본 대응표는 유지한다.
    names={**read(folder,"clothing.json").get("aliases",{}),**read(folder,"joints.json").get("aliases",{})}
    extra={}
    for n in watched:
        if n not in maps:
            packet=probe.combine(glb,n)
            match,_,details=probe.mapping(parts[n],packet,"native",names,glb.doc["asset"].get("generator",""))
            need(details["passed"] and len(match.origin)==len(packet[0]),"동작 부품의 대응 실패 "+n)
            maps[n]=match.origin
            extra[n]=int(len(match.origin))
    report["additional_mappings"]=extra
    barefoot=None
    if not (quick or bands_only) and "sole_surfaces" in plan.get("integration",{}).get("footwear",{}):
        from tools.review.wardrobe import OpenSole
        barefoot=OpenSole(glb,parts,Native(parts),plan,ground,report)
    glb_seams=Seams(stitches,counts,maps)
    geo.seam_ids=maps[body]
    contour=json.loads(rig.get("ContourWatch","null"))
    separation=Clearance(equipment,glb,maps,contour=contour)
    joined=pose_batch.SameFrame(geo,separation)
    # 옷 속의 또 다른 원단과 점퍼는 편집본에서도 실제 삼각형을 매 프레임 검사한다.
    layers=[group for group in equipment if group.get("after") or group.get("self") or group.get("native")]
    lining=Clearance(layers,Native(parts),contour=contour) if layers else None
    if contour is not None:
        need(lining is not None and lining.contour,"편집본과 교환본 모두 윤곽 대조가 필요합니다.")
        report["contour_watch"]=dict(native=lining.contour,glb=separation.contour)
    rigid=json.loads(rig.get("HardwareWatch","{}"))
    need(set(rigid)<=set(protected),"필수 버클과 장비 검사 목록을 확인하세요.")
    hardware_glb=Hardware(rigid,glb,maps)
    rigid_rest={n:probe.convert(np.asarray([parts[n].matrix_world@v.co for v in parts[n].data.vertices]))
                for n in rigid}
    hardware_native=Hardware(rigid,rigid_rest)
    # 첫 요가 프레임은 중립이다. 걷기와 달리기 첫 자세를 기준으로 삼지 않는다.
    home_start,_=_play(rig,parts,"Yoga")
    sc.frame_set(int(home_start))
    bpy.context.view_layer.update()
    def native_skin(deps):
        return {n:probe.convert(probe.coords(parts[n],deps)) for n in surfaces}

    def stack(buffers):
        return np.vstack([buffers[n] for n in surfaces]) if len(surfaces)>1 else buffers[body]

    neutral=native_skin(bpy.context.evaluated_depsgraph_get())
    direction=None
    if shells:
        from tools.review.shell_side import Monitor
        direction=Monitor(shells,Native(parts),glb,maps)
    offset=0; ranges={}; ids=[]
    for n in surfaces:
        ranges[n]=(offset,len(neutral[n]))
        ids.append(maps[n]+offset)
        offset+=len(neutral[n])
    bands=limb_guard.MotionBands(read(folder,"joints.json"),body,stack(neutral),
              np.vstack([glb.surface(n)[0] for n in surfaces]),np.concatenate(ids),ranges=ranges)
    if len(surfaces)>1:
        from tools.review.join_checks import LinkMotion
        collar=LinkMotion(plan,cfg,glb,maps)
    else:
        collar=None
    scalp=None
    if not quick and not bands_only and (folder/"source/nape.json").is_file():
        from tools.review.hairline import Tracker
        watch=json.loads(rig.get("HairlineWatch","{}"))
        names=watch.get("parts",[])
        fixed=set(watch.get("attached",[]))
        need(isinstance(names,list) and names and fixed<=set(names) and len(names)==len(set(names)),
             "모발 끝과 뒷목을 비교할 부품을 조립 리그에 등록하세요.")
        scalp=Tracker(glb,read(folder,"source/nape.json"),names)
    for label, count in timeline.items():
        if labels and label not in labels:
            continue
        index = alias.index(label)
        clip = modes[index]
        times = [glb.array(s["input"]).ravel() for s in clip["samplers"]]
        lo,hi = float(min(k.min()for k in times)),float(max(k.max()for k in times))
        start,end = _play(rig,parts,label)
        need(abs(hi-lo-count/24.)<.0001 and end-start==count,label+" 주기 불일치")
        rows = []
        native_seams.clear()
        glb_seams.clear()
        hardware_native.clear()
        hardware_glb.clear()
        bands.start(label)
        if direction is not None:
            direction.start()
        if collar is not None:collar.start()
        routes=None if bands_only else ShapeRoutes(parts,glb,label)
        peak_bone, peak_skin = 0.,0.
        selected = obs[label] if quick else range(count+1)
        for fi in selected:
            seconds = min(hi,lo+fi/24.)
            view = motion.state(glb,{"animation":index,"seconds":seconds})
            coords = joints(view[0])
            batch=pose_batch.Frame(glb,view)
            samples={n:batch.surface(n) for n in (surfaces if bands_only else watched)}
            if scalp is not None and label=="Yoga" and fi+1 in scalp.frames:
                scalp.observe(fi+1,batch)
            sc.frame_set(int(start+fi))
            bpy.context.view_layer.update()
            graph=bpy.context.evaluated_depsgraph_get()
            original=native_skin(graph)
            def local_points(name):
                if name not in original:
                    original[name]=probe.convert(probe.coords(parts[name],graph))
                return original[name]
            posed=stack(samples)
            bands.sample(fi+1,stack(original),posed)
            if collar is not None:collar.sample(fi+1,original,samples)
            if bands_only:
                continue
            routes.sample(fi+1,view[1])
            if direction is not None:
                direction.sample(fi+1,local_points,samples)
            if stitches:
                seams_now={k:local_points(k)for k in native_seams.names}
                native_seams.inspect(seams_now,fi+1)
                glb_seams.inspect(samples,fi+1)
            if rigid:
                hardware_native.inspect({n:local_points(n)for n in rigid},fi+1)
                hardware_glb.inspect(samples,fi+1)
            wall=profile.sample(posed,view[0])
            if label=="Yoga":
                gaze.record(fi+1,*view)
            if not fi:
                home = {n:p.copy()for n,p in samples.items()}
            bend = []
            yaw = []
            for side in ("_l","_r"):
                p = coords["calf"+side]
                foot = coords["foot"+side]
                bend.append(_angle(p-coords["thigh"+side],foot-p))
                d = coords["ball"+side]-foot
                yaw.append(math.degrees(math.atan2(d[0],d[2])))
            hits,local=joined.run(samples)
            if lining:
                worn={n:local_points(n)for n in lining.faces}
                hits.update(("native/"+k,value)for k,value in lining.test(geo,worn))
            floor = pose_batch.sole_heights(foot_groups,samples)
            compare = None
            if fi in obs[label]:
                dep = rig.evaluated_get(graph)
                bones = {b:_xyz(dep.matrix_world@dep.pose.bones[b].head)for b in BONES}
                error = {b:float(np.linalg.norm(coords[b]-v))*1000 for b,v in bones.items()}
                native_error = {}
                for n in watched:
                    raw = local_points(n)
                    spread = np.linalg.norm(samples[n]-raw[maps[n]],axis=1).max()
                    native_error[n] = float(spread*1000)
                compare = dict(bone_mm=round(max(error.values()),5),bone=max(error,key=error.get),
                               geometry_mm={n:round(v,5)for n,v in native_error.items()})
                peak_bone = max(peak_bone,max(error.values()))
                peak_skin = max(peak_skin,max(native_error.values()))
            error = max(np.linalg.norm(v-home[k],axis=1).max()for k,v in samples.items())
            rows.append(dict(frame=int(start+fi),seconds=round(seconds,7),
                             hip_mm=np.round(coords["pelvis"]*1000.,4).tolist(),
                             floor_mm=np.round((np.array(floor)-ground.get("plane_m",0))*1000,4).tolist(),
                             knee_width_mm=round(float(coords["calf_l"][0]-coords["calf_r"][0])*1000.,4),
                             bend=np.round(bend,3).tolist(), toe_turn=np.round(yaw,3).tolist(),
                             step_mm=round(float(coords["foot_l"][2]-coords["foot_r"][2])*1000.,4),
                             arm_step_mm=round(float(coords["hand_l"][2]-coords["hand_r"][2])*1000.,4),
                             cuts=hits, stretch=local, profile=wall, sample=compare, return_mm=round(float(error)*1000.,5)))
            if active and label in {active.hello,"Yoga"}:
                rows[-1]["landmarks"]=active.sample(view[0])
            if barefoot is not None:
                barefoot.sample(view,rows[-1])
        result=bands.result()
        if bands_only:
            clips[label]=result
            continue
        detail = _measure(label,rows,count,geo.length*1.e3) if not quick else {}
        if barefoot is not None:
            barefoot.finish(label,rows,detail)
        detail["posed_bands"]=result
        if direction is not None:
            detail["shell_orientation"]=direction.result(len(rows))
            if not quick:detail["tests"]["shell_orientation"]=detail["shell_orientation"]["passed"]
        if collar is not None:
            detail["neck_join"]=collar.summary(len(rows))
            if not quick:detail["tests"]["neck_join"]=detail["neck_join"]["passed"]
        detail["shape_tracks"]=routes.result()
        detail.update(frames=rows,checkpoints=len(obs[label]),timing=[lo,hi],
                      comparison="vertices",
                      max_joint_mm=round(peak_bone,5),max_mesh_mm=round(peak_skin,5))
        detail["limbs"]=limb_guard.compress(rows)
        if not quick:
            low=min((v["thin"]["ratio"],k)for k,v in detail["limbs"].items()if v["thin"])
            narrow=[k for k,v in detail["limbs"].items()if v["escape"]]
            if stitches:
                detail["stitches"]={"native":native_seams.outcome(),"glb":glb_seams.outcome()}
                detail["tests"]["stitches"]=all(v["passed"] and v["frames"]==count+1
                                                    for v in detail["stitches"].values())
            if rigid:
                detail["hardware"]={"native":hardware_native.outcome(),"glb":hardware_glb.outcome()}
                detail["tests"]["hardware"]=all(x["frames"]==count+1 and x["passed"]
                                                  for x in detail["hardware"].values())
            if active and label in {active.hello,"Yoga"}:
                series=active_pose.verify(rows,labels_by_role["activity"],greeting=label==active.hello)
                detail["performance"]=series
                detail["tests"]["performance"]=series["passed"]
            detail["tests"]["bands"]=result["passed"]
            detail["tests"]["shape_tracks"]=detail["shape_tracks"]["passed"] and routes.samples==count+1
            detail["tests"]["inside"]=not narrow
            detail["tests"]["folds"]=all(not detail["contacts"]["knee/"+s]["peak"] for s in ("l","r"))
            detail["tests"]["skin"]=all(not detail["contacts"][area]["peak"] for area in ("hip","other"))
            detail["tests"]["width"]=bool(low[0]>=.64)
            if links:
                detail["tests"]["equipment"]=all(not detail["contacts"]["mount/"+a+"/"+b]["peak"]for a,b in links)
            if lining:
                detail["tests"]["inner"]=all(not detail["contacts"]["native/mount/"+a+"/"+b]["peak"]
                                             for a,b in lining.pairs)
            if label=="Yoga":
                report["yoga"]=gaze.result()
                detail["tests"].update(report["yoga"]["tests"])
            print("  중심선 이탈",narrow,"최소 지름 비율",low,flush=True)
        clips[label] = detail
        print("동작",label,detail['max_joint_mm'],detail['max_mesh_mm'],
              [k for k,v in detail.get("tests",{}).items()if not v],
              {k:(v['peak'],v['first_peak']) for k,v in detail.get("contacts",{}).items() if v["peak"] and k!="shared_seam"}, flush=True)
    if bands_only:
        result=dict(asset=glb.sha,native=sha(native),frames=bands.frame_count,
                    passed=set(clips)==set(timeline) and all(q["passed"]for q in clips.values()),
                    movements=clips)
        out.write_text(json.dumps(result,allow_nan=False),"utf8")
        return
    if scalp is not None:
        hairline=scalp.result()
        hairline['attached']=sorted(fixed)
        hairline['passed']=(all(hairline['fixed'].get(k,0)>0 for k in fixed) and
                            not any(k in fixed for f,k,d in hairline['alerts']))
        report['hairline']=hairline
        clips["Yoga"]["tests"]["nape_attachment"]=hairline['passed']
    report["conform"] = (not quick and set(clips)==set(timeline) and
                         all(all(x["tests"].values()) and x["max_joint_mm"]<.12 and x["max_mesh_mm"]<.3
                             for x in clips.values()))
    out.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")


if __name__=="__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    check(*(Path(p).resolve()for p in args[:4]),
          labels=[a for a in args[4:] if a in LENGTHS],quick="quick" in args[4:],bands_only="bands" in args[4:])
