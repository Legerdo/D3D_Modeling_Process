"""가동 구면의 앞뒤 원판과 이동하는 눈꺼풀 띠의 코너를 전개한다."""
import numpy as np


def globe(points,triangles,segments):
    """홍채의 중심·끝과 구의 뒷점을 보존하고 눈의 측면 고리 하나에서만 끊는다."""
    count,residual=divmod(len(points)-2,segments)
    if residual or count<3 or triangles.ndim!=2 or triangles.shape[1]!=3:
        raise ValueError("안구의 양극과 고리 수를 확인하세요.")
    last=count*segments
    p=points[:last].reshape(count,segments,3).astype(float)
    mid=(points[last]+points[last+1])*.5
    forward=points[last]-points[last+1]
    split=int(np.argmin(np.abs(np.mean((p-mid)@forward,axis=1))))
    if split==0 or split==count-1:
        raise ValueError("안구의 중간 고리가 없습니다.")
    seq=np.concatenate((np.tile(points[last],(1,segments,1)),p,
                        np.tile(points[last+1],(1,segments,1))))
    length=np.linalg.norm(np.diff(seq,axis=0),axis=2).mean(1).cumsum()
    if not (np.diff(length)>0).all():
        raise ValueError("안구의 전개 간격이 겹칩니다.")
    angle=np.arange(segments)*np.pi*2./segments
    disk=np.column_stack([np.cos(angle),np.sin(angle)])
    result=np.empty((*triangles.shape,2),float)
    row=np.arange(len(points))//segments
    row[-2:]=[-1,count]
    for face,offset in ((True,.25),(False,.75)):
        part=(row[triangles]<=split).all(1) if face else (row[triangles]>=split).all(1)
        if np.any((row[triangles].min(1)<split)&(row[triangles].max(1)>split)):
            raise ValueError("안구 분리선에서 떨어진 삼각형이 있습니다.")
        radius=length[:-1]/length[split] if face else (length[-1]-length[:-1])/(length[-1]-length[split])
        uv=.238*radius[:,None,None]*disk[None,:,:]
        if not face:
            uv[...,0]*=-1
        chart=np.vstack([uv.reshape(-1,2),np.zeros((2,2))])+[offset,.5]
        result[part]=chart[triangles[part]]
    return result


def ribbons(quads):
    """안쪽과 바깥쪽을 잇는 폐곡선은 끝점의 UV만 분리하고 각 띠를 다른 칸에 둔다."""
    if quads.ndim!=2 or quads.shape[1]!=4 or not len(quads):
        raise ValueError("눈꺼풀의 사각 연결이 필요합니다.")
    high=np.maximum.accumulate(quads.max(1))
    starts=np.flatnonzero(np.r_[True,quads[1:].min(1)>high[:-1]])
    result=np.empty((*quads.shape,2),float)
    for i,(a,b)in enumerate(zip(starts,[*starts[1:],len(quads)],strict=True)):
        q=quads[a:b]
        q=q-q.min()
        width=int(np.ptp(q[0]))-1
        if width<2 or (int(q.max())+1)%width:
            raise ValueError("눈꺼풀의 가로 표본 수를 확인하세요.")
        rows=(int(q.max())+1)//width
        wrap=len(q)==(rows-1)*width
        cols=width if wrap else width-1
        if len(q)!=cols*(rows-1) or rows<2:
            raise ValueError("눈꺼풀 띠에서 면이 빠졌습니다.")
        across=q%width
        if wrap:
            at_end=np.ptp(across,axis=1)>1
            across[at_end[:,None]&(across==0)]=width
        if np.any(np.ptp(across,axis=1)!=1) or np.any(np.ptp(q//width,axis=1)!=1):
            raise ValueError("눈꺼풀 코너의 순서를 확인하세요.")
        result[a:b,:,0]=.008+.984*across/cols
        result[a:b,:,1]=(i+.056+.888*(q//width)/(rows-1))/len(starts)
    return result


def assign(ctx,cfg,segments=120):
    for side in ("L","R"):
        for tag in ("eye","rim","lash","fold"):
            if not cfg.get(tag):
                continue
            key=cfg[tag]+side
            mesh=ctx.objects[key].data
            if mesh.uv_layers.active:
                continue
            rows=3 if tag=="eye" else 4
            if len(mesh.polygons)*rows!=len(mesh.loops):
                raise ValueError(key+" 전개할 표면의 위상이 바뀌었습니다.")
            faces=np.empty((len(mesh.polygons),rows),dtype="i4")
            mesh.loops.foreach_get("vertex_index",faces.ravel())
            if tag=="eye":
                p=np.empty((len(mesh.vertices),3),dtype="f4")
                mesh.vertices.foreach_get("co",p.ravel())
                values=globe(p,faces,segments)
            else:
                values=ribbons(faces)
            if not (np.isfinite(values).all() and values.min()>=0. and values.max()<=1.):
                raise ValueError(key+"의 전개 좌표가 범위를 벗어났습니다.")
            layer=mesh.uv_layers.new(name="Iris" if tag=="eye" else "Lids")
            layer.uv.foreach_set("vector",np.asarray(values,dtype="f4").ravel())
            mesh.update()
