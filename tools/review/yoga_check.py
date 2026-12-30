"""직교 정면의 양안 방향과 눈썹 반응, 손바닥 뒤집기 및 전신 복귀를 실제 교환 파일에서 확인한다."""
from math import degrees
import numpy as np
from scripts.base import need
from tools.geometry.yoga import marks, TOTAL


def _normalize(v):
    size=np.linalg.norm(v)
    need(size>1.e-9,"영벡터인 동작 기준점")
    return v/size


def _error(v):
    return float(degrees(np.arccos(np.clip(v[2],-1.,1.))))


def hand_residual(rest, moved, wrist, digits):
    """손의 좌표계로 되돌린 마디 위치 오차와 손가락 회전 오차. 펴 둔 손에만 쓴다."""
    revert=np.linalg.inv(moved[wrist]) @ np.stack([moved[j] for j in digits])
    home=np.linalg.inv(rest[wrist]) @ np.stack([rest[j] for j in digits])
    offset=np.linalg.norm(revert[:,:3,3]-home[:,:3,3],axis=1)
    # 끝마디 자체의 회전만 잘못되는 경우를 위치 오차와 별도로 확인한다.
    delta=np.linalg.solve(home[:,:3,:3],revert[:,:3,:3])
    identity=np.eye(3)
    error=np.linalg.norm(delta-identity,axis=(1,2))
    angle=np.degrees(2.*np.arcsin(np.clip(error/np.sqrt(8.),0.,1.)))
    return float(offset.max()*1000.),float(angle.max())


def brow_travel(samples):
    """머리의 회전을 제외한 실제 안쪽 높이와 양꼬리의 상대 반응을 mm로 확인한다."""
    aim=np.array([p["aim"][:2] for p in samples])
    basis=np.column_stack([aim,np.ones(len(samples))])
    result={}
    for s,sign in (("L",1.),("R",-1.)):
        heights=np.array([p["eyes"][s]["brow_mm"] for p in samples])
        coeff=np.linalg.lstsq(basis,heights,rcond=None)[0]
        result[s]=dict(inner_mm=round(float(coeff[1,0]*np.ptp(aim[:,1])),5),
                       tail_mm=round(float(sign*coeff[0,1]*np.ptp(aim[:,0])),5))
    return result


class Tracking:
    def __init__(self, asset, plan, optics):
        self.g=asset
        self.meta=plan["gaze"]
        self.nodes={v["name"]:i for i,v in enumerate(asset.nodes) if v.get("name")}
        self.calibration={}
        self.arched={}
        self.fixed_brow = None if optics.get("brow") else optics.get("fixed_brow_reason")
        need(optics.get("brow") or self.fixed_brow, "눈썹 제어 또는 고정 이유가 필요합니다.")
        self.roles={}
        self.marks={p["id"]:p for p in marks()}
        for s,eye in self.meta["eyes"].items():
            anchor=self.nodes[eye["bone"]]
            center=asset.matrices[anchor][:3,3]
            points=asset.surface(eye["part"])[0]
            dist=np.linalg.norm(points[:,:2]-eye["iris_xz_m"],axis=1)
            idx=np.argmin(np.where(points[:,2]>center[2],dist,np.inf))
            need(points[idx,2]>center[2] and dist[idx]<2.e-5,eye["part"]+"의 홍채 표식 확인")
            self.calibration[s]=anchor,_normalize(points[idx]-center),eye["part"],int(idx)
            if not self.fixed_brow:
                name=optics["brow"]+s
                brow=asset.parts[name][0]
                ref=asset.surface(name)[0]
                width=np.abs(ref[:,0])
                need(float(np.ptp(width))>1.e-5,"눈썹 폭이 부족합니다.")
                along=(width-width.min())/np.ptp(width)
                self.arched[s]=(str(brow.node),name,ref,along)
            from scripts.fullbody import eye_part
            lid=asset.parts[eye_part(optics,s)][0]
            self.roles[s]=(str(lid.node),list(lid.targets))
        self.locked=[]
        self.palms=[]
        self.digits={s:[self.nodes[f"{k}_0{i}_{s}"] for k in ("thumb","index","middle","ring","pinky")
                        for i in (1,2,3)] for s in ("l","r")}
        self.hand_errors=[]
        self.hand_frames={i for key,mark in self.marks.items()
                          if key.startswith(("palms","warrior_","twist_"))
                          for i in range(mark["start"],mark["end"]+1)}
        self.neck=[]
        self.events=[]

    def record(self, i, matrices, weights):
        n=self.nodes
        def rotation(key):
            index=n[key]
            return matrices[index][:3,:3]@np.linalg.inv(self.g.matrices[index][:3,:3])
        def pos(key):
            return matrices[n[key]][:3,3]
        skull=rotation("head")
        if i in (x["frame"] for x in self.marks.values()):
            spine=rotation("spine_03")
            hips=rotation("pelvis")
            self.events.append(dict(frame=i,head_deg=float(degrees(np.arccos(
                np.clip((np.trace(skull)-1.)*.5,-1.,1.)))),
                turn_deg=float(degrees(np.arccos(np.clip((np.trace(hips.T@spine)-1.)*.5,-1.,1.))))))
        for key in ("bow","extend","tilt_l","tilt_r","look_l","look_r"):
            if i==self.marks[key]["frame"]:
                # GLB 좌표 기준. 고개를 숙이면 앞쪽 벡터의 높이가 줄어든다.
                normal=skull[:,2]
                active=float((normal[1] if key in ("bow","extend")else
                              skull[0,1] if key.startswith("tilt")else normal[0]))
                self.neck.append(dict(frame=i,id=key,
                    degrees=round(float(degrees(np.arcsin(np.clip(active,-1.,1.)))),4)))
        if self.marks["focus"]["start"]+10<=i<=self.marks["focus"]["end"]-10:
            head=n["head"]
            back=self.g.matrices[head]@np.linalg.inv(matrices[head])
            item=dict(frame=i,head_degrees=_error(_normalize(skull[:,2])),eyes={},
                      aim=_normalize(back[:3,2]).tolist())
            def points_on(name):
                return np.vstack([self.g.sample(p,dict(zip(p.targets,weights.get(str(p.node),[]))),
                                  matrices=self.g.transform_for(p.node,matrices),normals=False)[0]
                                  for p in self.g.parts[name]])
            for s, (bone,ref,part,idx) in self.calibration.items():
                rot=matrices[bone][:3,:3]@np.linalg.inv(self.g.matrices[bone][:3,:3])
                # 실물 정점과 회전축을 따로 확인한다. 본에 가중치가 없는 홍채도 검출한다.
                pupil=_normalize(points_on(part)[idx]-matrices[bone][:3,3])
                heights=amount_brow=None
                if not self.fixed_brow:
                    brow,brow_part,reference,along=self.arched[s]
                    current=points_on(brow_part)
                    dy=(current@back[1,:3]+back[1,3]-reference[:,1])*1000
                    heights=[round(float(dy[k].mean()),6) for k in (along<.2,along>.8)]
                    amount_brow=float(max(map(abs,weights[brow])))
                lids,labels=self.roles[s]
                v=weights[lids]
                track=self.meta["lids"][next(k for k,route in self.meta["lids"].items()
                       if str(self.g.parts[k][0].node)==lids)][s]
                amount=sum(abs(v[labels.index(track[name])]) for name in ("up","down"))
                item["eyes"][s]=dict(degrees=round(_error(pupil),6),
                            bone_error_deg=round(_error(_normalize(rot@ref)),6),
                            brow_mm=heights,eyebrow=amount_brow,
                            lid=float(amount),ray=pupil.tolist())
            self.locked.append(item)
        if i in self.hand_frames:
            for s,parts in self.digits.items():
                distance,angle=hand_residual(self.g.matrices,matrices,n["hand_"+s],parts)
                self.hand_errors.append(dict(frame=i,side=s,mm=distance,deg=angle))
        p=self.marks["palms"]
        if p["start"]<=i<=p["end"]:
            frame=dict(frame=i,heights=[],turn=[])
            for s,sign in (("l",1),("r",-1)):
                def finger(k):
                    return pos(k+"_"+s)
                v=_normalize(finger("middle_01")-finger("hand"))
                side=finger("index_01")-finger("pinky_01")
                normal=sign*_normalize(np.cross(v,side))
                frame["heights"].append(float(normal[1]))
                frame["turn"].append(float(sign*v[0]))
            self.palms.append(frame)

    def result(self):
        need(len(self.events)==len(self.marks) and len(self.neck)==6 and self.locked and self.palms,
             "동작 검사 표본 누락")
        focus=self.marks["focus"]
        palms=self.marks["palms"]
        need([p["frame"] for p in self.locked]==list(range(focus["start"]+10,focus["end"]-9))
             and [p["frame"] for p in self.palms]==list(range(palms["start"],palms["end"]+1))
             and [(p["frame"],p["side"]) for p in self.hand_errors]==[
                  (f,s) for f in sorted(self.hand_frames) for s in self.digits],
             "정면 응시·양손의 모든 프레임이 시간 순서대로 필요합니다.")
        high=max(r["head_degrees"] for r in self.locked)
        errors={s:max(r["eyes"][s]["degrees"]for r in self.locked)for s in ("L","R")}
        brows={s:max(r["eyes"][s]["eyebrow"]for r in self.locked)for s in self.arched}
        lids={s:max(r["eyes"][s]["lid"]for r in self.locked)for s in ("L","R")}
        middle=next(q for q in self.palms if q["frame"]==self.marks["palms"]["frame"])
        past=next(q for q in self.palms if q["frame"]==self.marks["palms"]["start"]+17)
        turn=max(r["turn_deg"] for r in self.events)
        fingers=dict(count=len(self.hand_errors),joints=sum(map(len,self.digits.values())),
                     position=max(self.hand_errors,key=lambda v:v["mm"]),
                     rotation=max(self.hand_errors,key=lambda v:v["deg"]))
        response={} if self.fixed_brow else brow_travel(self.locked)
        bone_error=max(r["eyes"][s]["bone_error_deg"] for s in ("L","R") for r in self.locked)
        tests=dict(aim=bone_error<.15,
                   fingers=fingers["position"]["mm"]<.1 and fingers["rotation"]["deg"]<.1,
                   eyes=max(errors.values())<.15 and high>3.,
                   lids=min(lids.values())>.05,
                   palms=min(middle["heights"])>.968 and min(middle["turn"])>.945 and max(past["heights"])<.6,
                   trunk=turn>9.,
                   neck=all(row["degrees"]*sign>2. for row,sign in zip(self.neck,(-1,1,1,-1,1,-1),strict=True)))
        if not self.fixed_brow:
            need(set(brows)==set(response)=={"L","R"}, "양쪽 눈썹의 실제 변위가 필요합니다.")
            tests.update(brow=min(brows.values())>.025,compensation=all(min(q.values())>.005 for q in response.values()))
        return dict(tests=tests,brow_motion=response,fixed_brow_reason=self.fixed_brow,
                    bone_error_deg=bone_error,fingers=fingers,neck=self.neck,locked_frames=len(self.locked),
                    max_error_deg=errors,peak_head_deg=high,peak_brow=brows,peak_lid=lids,
                    before=past,palms=middle,torso_deg=turn,positions=list(self.marks.values()),
                    focus=self.locked, palm_turn=self.palms)
