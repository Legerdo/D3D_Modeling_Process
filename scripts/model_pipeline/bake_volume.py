"""선형 스키닝으로 전달할 동작에 한해 원래 Blender의 변형 차이를 표준 모프로 굽는다.

편집 원본을 저장한 이후의 내보내기용 메모리 사본에서만 호출한다.
사용자 임의 FK를 자동 보정하지 않으며, 정지와 관절 단독 시험은 따로 해야 한다.
"""
import bpy
import numpy as np


def vertices(ob):
    a=np.empty((len(ob.data.vertices),3),np.float32)
    ob.data.vertices.foreach_get("co",a.ravel())
    return a


class Motion:
    def __init__(self,ob,mod,rig,N):
        self.ob=ob
        self.rig=rig
        self.mod=mod
        self.bones=[rig.pose.bones[g.name] if g.name in rig.data.bones and rig.data.bones[g.name].use_deform else None for g in ob.vertex_groups]
        self.active=[]
        weights=[]
        for v in ob.data.vertices:
            entries=[(g.group,g.weight) for g in v.groups if self.bones[g.group] is not None and g.weight>1.e-7]
            if len(entries)<2:continue
            row=np.zeros(len(self.bones))
            for i,w in entries:row[i]=w
            self.active.append(v.index)
            weights.append(row/row.sum())
        self.active=np.asarray(self.active,np.int32)
        if len(weights):
            self.weights=np.vstack(weights)
            self.records=np.zeros((N,3*len(self.active)),np.float32)
            self.to_local=np.linalg.inv(np.asarray(ob.matrix_world))@np.asarray(rig.matrix_world)
            self.to_arm=np.linalg.inv(self.to_local)

    def capture(self,index,native,linear):
        diff=native-self.select(linear)
        if np.abs(diff).max()<.0000007:return
        transforms=np.stack([(self.to_local@np.asarray(b.matrix@b.bone.matrix_local.inverted())@self.to_arm)[:3,:3] if b is not None else np.eye(3) for b in self.bones])
        # 법선을 이용한 추정 대신 가중 행렬의 실제 역으로 목표를 메시의 휴식 공간에 옮긴다.
        mat=(self.weights@transforms.reshape(len(self.bones),9)).reshape((-1,3,3))
        singular=np.linalg.svd(mat,compute_uv=False)[:,-1]
        if singular.min()<.012:
            raise ValueError(self.ob.name+" 전달 행렬이 특이점에 가깝습니다. 관절 분배를 먼저 수정하세요.")
        delta=np.linalg.solve(mat,diff[:,:,None])[:,:,0]
        self.records[index]=delta.ravel()

    def select(self,dep):
        return vertices(self.ob.evaluated_get(dep))[self.active]

    def bake(self,frames,tolerance,max_rank):
        d=self.records
        original=float(np.linalg.norm(d.reshape(-1,3),axis=1).max()*1000)
        record={"mesh":self.ob.name,"samples":len(frames),"candidates":len(self.active),
                "before_bind_delta_mm":original,"targets":0,"residual_mm":original}
        if original<=tolerance:
            return record
        ob=self.ob
        if ob.data.shape_keys is None:
            ob.shape_key_add(name="Basis",from_mix=False)
        base=vertices(ob)
        # 시간 방향의 저차원 기저를 구한 다음 음수와 양수 키를 분리해 가중치를 0~1에 둔다.
        _,vectors=np.linalg.eigh(np.asarray(d@d.T,dtype=float))
        remainder=d.copy()
        for j,v in enumerate(vectors[:,::-1].T[:max_rank]):
            basis=v.astype(np.float32)@d
            for side in (-1,1):
                signs=np.maximum(0.,side*v)
                scale=signs.max()
                if scale<.000001:continue
                target=side*basis*float(scale)
                if np.abs(target).max()*1000<.001:continue
                label="Volume_%02d_"%(j+1)+("A" if side==1 else "B")
                k=ob.shape_key_add(name=label,from_mix=False)
                coords=base.copy()
                coords[self.active]+=target.reshape(-1,3)
                k.data.foreach_set("co",coords.ravel())
                weights=signs/scale
                for frame,amount in zip(frames,weights):
                    k.value=0. if amount<1.e-6 else float(amount)
                    k.keyframe_insert("value",frame=frame,group="Volume")
                k.value=0.
                remainder-=weights.astype(np.float32)[:,None]*target[None,:]
                record["targets"]+=1
            error=float(np.linalg.norm(remainder.reshape(-1,3),axis=1).max()*1000)
            record["residual_mm"]=error
            if error<tolerance:break
        ob.data.update()
        return record


def bake_volume(rig,parts,*,tolerance_mm=.055,max_rank=8):
    sc=bpy.context.scene
    if not bpy.app.background or rig.animation_data is None or not rig.animation_data.action:
        raise ValueError("백그라운드 프로세스에서 내보낼 실제 애니메이션을 선택하세요.")
    frames=range(sc.frame_start,sc.frame_end+1)
    sc.frame_set(frames[0])
    motions=[]
    for ob in parts:
        mod=next((m for m in ob.modifiers if m.type=="ARMATURE" and m.object==rig and m.use_deform_preserve_volume),None)
        if not mod or len(ob.vertex_groups)<2:continue
        if len(ob.modifiers)!=1:raise ValueError(ob.name+"의 추가 수식어를 먼저 검증하세요.")
        m=Motion(ob,mod,rig,len(frames))
        if m.active.size:motions.append(m)
    try:
        for i,f in enumerate(frames):
            for m in motions:m.mod.use_deform_preserve_volume=True
            sc.frame_set(f)
            bpy.context.view_layer.update()
            dep=bpy.context.evaluated_depsgraph_get()
            native=[m.select(dep) for m in motions]
            for m in motions:m.mod.use_deform_preserve_volume=False
            bpy.context.view_layer.update()
            dep=bpy.context.evaluated_depsgraph_get()
            for m,a in zip(motions,native):
                m.capture(i,a,dep)
            if i%16==0:print("BAKE",i,len(motions),flush=True)
    finally:
        sc.frame_set(frames[0])
        for m in motions:m.mod.use_deform_preserve_volume=False
        bpy.context.view_layer.update()
    records=[m.bake(frames,tolerance_mm,max_rank) for m in motions]
    sc.frame_set(frames[0])
    bpy.context.view_layer.update()
    return records
