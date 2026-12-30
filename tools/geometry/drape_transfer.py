"""단독 회전에 맞춘 옷감이 착석용 보정과 중복되어 허리 위까지 뒤집히는 것을 막는다."""
import numpy as np


def correction(points, pivots, rotations, weights, retained):
    """골반 좌표에서 이미 고른 목표점에 추가되는 허벅지 회전 몫만 역산한다."""
    if not 0.<=retained<=1.:
        raise ValueError("착석의 추가 회전 추종 비율이 유효하지 않습니다.")
    if not (np.isfinite(weights).all() and (weights>=0).all() and (weights.sum(1)<=1.0001).all()):
        raise ValueError("양쪽 허벅지의 가중치를 확인하세요.")
    count=len(points)
    jac=np.broadcast_to(np.eye(3),(count,3,3)).copy()
    transfer=np.zeros_like(points,dtype=float)
    for pivot,r,w in zip(pivots,rotations,weights.T,strict=True):
        delta=r-np.eye(3)
        jac+=w[:,None,None]*delta
        transfer+=w[:,None]*((points-pivot)@delta.T)
    if np.abs(np.linalg.det(jac)).min()<.07:
        raise ValueError("접힘에서 옷의 단면이 지나치게 눌립니다. 재단과 본 배분을 조정하세요.")
    return (retained-1.)*np.linalg.solve(jac,transfer[...,None])[...,0]


def compress_offsets(offsets,tolerance):
    """중립에서 시작하는 위치 차를 소수의 형태로 줄인다. 각 키의 가중치는 0~1이다."""
    if not 0<tolerance<=.003:
        raise ValueError("주름 압축 오차는 0~3mm 안에서 정하세요.")
    count=len(offsets)
    history=np.asarray(offsets,dtype="f4").reshape(count,-1)
    if not np.isfinite(history).all() or np.abs(history[[0,-1]]).max()>.00001:
        raise ValueError("착석의 양 끝이 중립 자세와 다릅니다.")
    history[[0,-1]]=0.
    basis=history.astype(float)
    _,U=np.linalg.eigh(basis@basis.T)
    remaining=history.copy()
    for coeff in U.T[::-1]:
        if np.max(np.linalg.norm(remaining.reshape(count,-1,3),axis=2))<=tolerance:
            return
        coeff=coeff.copy()
        coeff[[0,-1]]=0.
        shape=coeff@basis
        remaining-=coeff[:,None]*shape
        for sign in (1.,-1.):
            wave=np.maximum(0.,sign*coeff)
            peak=wave.max()
            if peak>1.e-6:
                yield wave/peak,shape.reshape(-1,3)*(sign*peak)
    if np.max(np.linalg.norm(remaining.reshape(count,-1,3),axis=2))>tolerance:
        raise ValueError("착석 주름의 정점 오차가 목표보다 큽니다.")


def apply(solver,keys,weights,spec):
    """옷 한 겹의 실제 표면과 가중치를 읽어 자세 사이의 변위를 편집 가능한 키로 저장한다."""
    ob=solver.seat_layers[keys.name]
    labels=["thigh_l","thigh_r"]
    arm_local=np.asarray(solver.rig.matrix_world.inverted()@ob.matrix_world)
    back=np.linalg.inv(arm_local[:3,:3])
    ranges={g.index:labels.index(g.name)for g in ob.vertex_groups if g.name in labels}
    parts=np.zeros((len(ob.data.vertices),2))
    for vertex in ob.data.vertices:
        for g in vertex.groups:
            if g.group in ranges:
                parts[vertex.index,ranges[g.group]]=g.weight
    ids=np.flatnonzero(parts.sum(1)>1.e-6)
    if not len(ids):
        return
    base=keys.key_blocks[0]
    def coords(block):
        a=np.empty((len(block.data),3),dtype="f4")
        block.data.foreach_get("co",a.ravel())
        return a
    rest=coords(base)
    neutral=rest[ids]@arm_local[:3,:3].T+arm_local[:3,3]
    shifts=[]
    for key in list(keys.key_blocks)[1:]:
        gain=weights.get(key.name)
        if gain is not None and np.max(gain)>0:
            delta=(coords(key)[ids]-rest[ids])@arm_local[:3,:3].T
            shifts.append((delta,gain))
    pivots=np.array([solver.head(name)for name in labels])
    out=np.zeros((len(solver.seated),len(ids),3),dtype="f4")
    for frame,angles in enumerate(solver.seated):
        point=neutral.copy()
        for delta,factor in shifts:
            point+=delta*factor[frame]
        out[frame]=correction(point,pivots,angles,parts[ids],spec["seated_follow"])@back.T
    curves={}
    for i,(envelope,keyslice)in enumerate(compress_offsets(out,spec.get("fold_error_m",.0012)),1):
        block=ob.shape_key_add(name=f"LapEase_{i:02}",from_mix=False)
        updated=rest.copy()
        updated[ids]+=keyslice
        block.data.foreach_set("co",updated.ravel())
        block.value=0.
        curves[block.name]=envelope
    return curves
