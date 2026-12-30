"""선발 전에 좌우 허벅지의 가중치 후보를 비교한다. 판정은 조립본에서 별도로 한다."""
import numpy as np
from mathutils import Quaternion

from scripts.appearance.glb import GLB
from scripts.base import need, read
from scripts.model_pipeline.joint_math import band_stats,compare_band

from tools.geometry.articulation import transitions
from tools.geometry.locomotion import Stride,point_array
from tools.geometry.strides import gesture
from .assets import delivery


class Arch:
    """양발 뿌리와 앞꿈치 축을 피부 안에서 추적한다. 신발 외피는 기준으로 쓰지 않는다."""

    def __init__(self,solver,ob,points):
        from .limb_guard import Profile
        self.ready={}
        self.summary={}
        self.skipped=[]
        ob.data.calc_loop_triangles()
        faces=np.asarray([t.vertices[:]for t in ob.data.loop_triangles],dtype=int)
        names={g.index:g.name for g in ob.vertex_groups}
        for side in ("l","r"):
            ankle,tip=["foot_"+side,"ball_"+side]
            calf="calf_"+side
            if not all(k in solver.bones for k in (calf,ankle,tip)):
                self.skipped.append(ankle)
                continue
            root=np.asarray(solver.head(ankle))
            toe=np.asarray(solver.head(tip))
            length=np.linalg.norm(solver.head(calf)-solver.head(ankle))
            near=(points[:,2]<root[2]+.65*length)&(points[:,0]*(1 if side=="l"else -1)>0.)
            tri=faces[near[faces].all(1)]
            ids=np.unique(tri)
            if not len(ids):
                self.skipped.append(ankle)
                continue
            wt=np.array([sum(m.weight for m in ob.data.vertices[int(i)].groups
                            if names[m.group] in (ankle,tip))for i in ids])
            # 이 예측에서는 발가락의 독립 움직임을 넣지 않는다. 정식 검사는 조립한 전신에서 한다.
            class FootProfile(Profile):
                def __init__(self):
                    self.labels={ankle:(tip,9)}
                    self.nodes={ankle:0,tip:1}
                    self.faces=np.searchsorted(ids,tri).tolist()
                    rest=[np.eye(4),np.eye(4)]
                    rest[1][:3,3]=toe-root
                    self.base=self.measure(points[ids]-root,rest)
            self.ready[side]=(FootProfile(),points[ids]-root,wt[:,None],toe-root)
            self.summary[side]=dict(frames=0,escape=[],thin=None)

    def measure(self,solver,name,frame):
        for side,(cfg,base,wt,ray)in self.ready.items():
            ankle="foot_"+side
            lower=np.asarray(solver.delta["calf_"+side].to_matrix())
            upper=np.asarray(solver.delta[ankle].to_matrix())
            coords=(base@lower.T)*(1.-wt)+(base@upper.T)*wt
            axes=[np.eye(4),np.eye(4)]
            axes[1][:3,3]=upper@ray
            data=cfg.sample(coords,axes)[ankle]
            row=self.summary[side]
            row["frames"]+=1
            if not data["inside"]:
                row["escape"].append([name,frame])
            if data["chord"] and (not row["thin"]or data["chord"][0]<row["thin"]["ratio"]):
                ratio,index,mm,rest=data["chord"]
                row["thin"]=dict(ratio=ratio,station=index,mm=mm,rest=rest,clip=name,frame=frame)


def lower_preview(solver,body,ob,points,tables):
    """조립 전 현재 소체의 무릎과 발목을 본만 썼을 때와 굽힘 보정을 더한 때로 나눠 예측한다."""
    from tools.geometry import flexion
    from scripts.model_pipeline.joint_math import limits_for
    samples={}
    skipped=[]
    group_names={x.index:x.name for x in ob.vertex_groups}
    for side in "lr":
        pivots=[np.asarray(solver.head(j+"_"+side))for j in ("thigh","calf","foot")]
        for kind in ("calf","foot"):
            bone=kind+"_"+side
            names=(["thigh","calf","Support_calf"] if kind=="calf" else ["calf","foot"])
            bones=[n+"_"+side for n in names]
            for title in tables["joints"][bone].get("bands",[]):
                band=tables["bands"][title]
                rows=band["sections"]
                if not all(r["mesh"]==body and "indices" in r for r in rows):
                    skipped.append(title)
                    continue
                rings=np.vstack([np.asarray(r["indices"])for r in rows])
                weight=np.zeros((rings.size,len(bones)))
                for i,v in enumerate(rings.ravel()):
                    for g in ob.data.vertices[int(v)].groups:
                        name=group_names.get(g.group)
                        if name in bones:
                            weight[i,bones.index(name)]=g.weight
                if np.any(abs(weight.sum(1)-1.)>2.e-5):
                    skipped.append(title)
                    continue
                p=points[rings.ravel()]
                ratio=float(solver.rig.pose.bones["Support_calf_"+side]["중간 회전"])
                corrections=({a:flexion.offsets(p,weight,pivots,side,a,ratio)
                              for a in flexion.STOPS[1:]} if kind=="calf" else {})
                samples[title]=(p,rings.shape,weight,limits_for(tables,band),kind,side,pivots,
                                band_stats(points[rings]),corrections,ratio)
    poses={"Run":range(1,20),"SitStand":[14,23,42,47,54,57,61],
           "Jump":[8,10,16,20,28,31],"Walk":[7,15,21,25],
           "Shuffle":[4,7,13,15,18,19,20,35,55,67,79,91],
           "Yoga":[589,635,683,735,777,785,833,877,921]}
    arch=Arch(solver,ob,points)
    grouped={}
    for action,frames in poses.items():
        for fi in frames:
            solver.delta={}
            solver.lower(gesture(action,fi-1,rear_heel=solver.cfg.get("rear_heel",10.)))
            arch.measure(solver,action,fi)
            for title,values in samples.items():
                p,shape,w,limits,kind,s,pivots,ref,adjust,ratio=values
                left,knee,ankle=pivots
                origin=knee if kind=="calf" else ankle
                upper="thigh_" if kind=="calf"else "calf_"
                q=solver.delta[upper+s].inverted()@solver.delta[kind+"_"+s]
                rotation=np.asarray(q.to_matrix())
                matrices=[np.eye(3),rotation]
                moved=np.zeros_like(p)
                delta=None
                if kind=="calf":
                    up=left-knee
                    shin=ankle-knee
                    size=min(np.linalg.norm(up),np.linalg.norm(shin))
                    up/=np.linalg.norm(up)
                    shin/=np.linalg.norm(shin)
                    amt=max(0.,1.-q.w**2)
                    stretch=np.eye(3)+.095*amt*(np.eye(3)-np.outer(shin,shin))
                    matrices.append(np.asarray(Quaternion().slerp(q,ratio).to_matrix())@stretch)
                    moved=w[:,2:3]*((rotation@shin+up)*(.065*size*amt))
                    angle=float(np.degrees(2.*np.arccos(np.clip(abs(q.w),0.,1.))))
                    delta=sum(f*adjust[k] for k,f in flexion.channel(angle).items())
                linear=(w@np.asarray(matrices).reshape(len(matrices),9)).reshape(-1,3,3)
                for level in (["rig","fold"] if delta is not None else ["rig"]):
                    cloud=p-origin
                    if level=="fold":
                        cloud=cloud+delta
                    z=(linear@cloud[...,None])[...,0]+moved
                    check=compare_band(ref,band_stats(z.reshape(*shape,3)),limits)
                    grouped.setdefault(kind+"_"+level,[]).append((action,fi,title,check))
    summary={}
    for label,results in grouped.items():
        def extreme(key,fn):
            action,fi,title,data=fn(results,key=lambda row:row[-1][key])
            return [round(data[key],6),title,action,fi]
        summary[label]=dict(frames=len(results),failures=sum(bool(x[-1]["flags"])for x in results),
                            low=extreme("volume_ratio",min),high=extreme("volume_ratio",max),
                            width=extreme("width_min",min),area=extreme("area_min",min))
    return dict(guide="각 동작에서 지정한 무릎·발목 표본의 추정값이다. 다른 본이나 옷이 걸린 단면은 정식 조립에서 판독한다.",
                skipped=skipped,bands=summary,arch=arch.summary,arch_skipped=arch.skipped)


def check(ctx,folder,reference):
    """같은 인물의 이전 신발을 발 지지점으로만 사용한다. 동작·시점과 가중치는 현재 초안에서 읽는다."""
    previous,_,_,old=delivery(reference)
    def evidence(p):
        return [a["sha256"]for a in read(p,"reference_manifest.json")["sources"]]
    need(previous.parent==folder.parent and previous!=folder and evidence(previous)==evidence(folder),
         "같은 인물과 원화의 신발 참고 작업이 필요합니다.")
    meta=read(folder,"appearance.json")
    ground=meta["grounding"]
    g=GLB(old)
    names=ground["parts"]
    need(all(n in g.parts for n in names),"기준 신발이 달라졌습니다.")
    soles=np.vstack([g.surface(n)[0]for n in names])[:,[0,2,1]]*[1.,-1.,1.]
    solver=Stride(ctx,{},ground,reference_points=soles)
    from scripts.fullbody import body as body_part
    body=body_part(folder)
    ob=ctx.objects[body]
    inv=np.asarray(ctx.rig.matrix_world.inverted())
    points=point_array(ob)@inv[:3,:3].T+inv[:3,3]
    tables=read(folder,"joints.json")
    groups={g.index:g.name for g in ob.vertex_groups}
    samples={}
    for s in "lr":
        leg="thigh_"+s
        for name in tables["joints"][leg]["bands"]:
            src=tables["bands"][name]
            need(all(b["mesh"]==body for b in src["sections"]),"한 소체에 속한 두 단면이 필요합니다.")
            grid=np.vstack([np.array(b["indices"])for b in src["sections"]])
            ids=grid.ravel()
            expected={"pelvis","thigh_l","thigh_r","Support_thigh_l","Support_thigh_r"}
            weights={b:np.zeros((len(ids),1))for b in expected}
            for i,index in enumerate(ids):
                for assignment in ob.data.vertices[int(index)].groups:
                    key=groups[assignment.group]
                    if key in weights:weights[key][i,0]=assignment.weight
            need(np.allclose(np.sum(list(weights.values()),axis=0),1.,atol=.00002),
                 "허벅지 단면에 다른 가동부가 연결돼 있습니다. 전신 조립에서 확인하세요.")
            samples[name]=(points[ids],grid.shape,weights,band_stats(points[grid]))
    registered=ctx.rig.get("HipSupportTransfer",0.)
    rates=[0.] if registered else [0.,.12,.24,.36,.48]
    frames={"SitStand":[19,42,54,55,58,63],"Run":[6,9,15],"Jump":[10,29],
            "Shuffle":[7,19,67,79],"Yoga":[589,635,683,735,785,833]}
    results={rate:[]for rate in rates}
    for label,keys in frames.items():
        for frame in keys:
            solver.delta={}
            solver.lower(gesture(label,frame-1))
            rel=solver.delta["pelvis"].inverted()
            rotations={}
            for src,dst,fraction in transitions():
                if src.startswith("thigh_"):
                    q=rel@solver.delta[src]
                    for bone,delta in ((src,q),(dst,Quaternion().slerp(q,fraction))):
                        rotations[bone]=np.asarray(solver.head(src)),np.asarray(delta.to_matrix())
            for name,(v,shape,w,base)in samples.items():
                local=v.copy()
                edit=np.zeros_like(local)
                for bone,(pivot,rotation) in rotations.items():
                    motion=(v-pivot)@(rotation.T-np.eye(3))
                    local+=motion*w[bone]
                    if bone.startswith("thigh_"):
                        edit+=motion*(w["pelvis"]*w[bone])
                for rate in rates:
                    after=(local+rate*edit).reshape(*shape,3)
                    result=compare_band(base,band_stats(after),tables["limits"])
                    results[rate].append((label,frame,name,result))
    rows=[]
    for rate,values in results.items():
        def extremum(key,func):
            label,frame,part,v=func(values,key=lambda row:row[-1][key])
            return [round(float(v[key]),5),part,label,frame]
        rows.append(dict(transfer=float(registered)+rate,
                         smallest=extremum("volume_ratio",min),largest=extremum("volume_ratio",max),
                         width=extremum("width_min",min),area=extremum("area_min",min),
                         alerts=sum(bool(v["flags"])for _,_,_,v in values)))
    return dict(stage="선발 전 제한된 허벅지 단면 예측. 승인 근거는 실제 조립과 전 구간 결과",
                reference=reference,body=body,probes=len(values),options=rows,
                lower=lower_preview(solver,body,ob,points,tables))
