"""소매와 몸판의 점 수가 서로 다른 경우 실제 가장자리를 맞물려 잇는다."""
import numpy as np

from scripts.base import need
from .neck import _arc,_zip
from .knit_sole import smooth


def spread(top,bottom,count,amount):
    """서로 다른 길이의 두 단면을 호 길이에 따라 잇는다. 높이의 역전은 허용하지 않는다."""
    a=_arc(bottom)
    b=_arc(top)
    at=np.column_stack([np.interp(a[:-1],b,np.r_[q,q[0]])for q in top.T])
    need(count>2 and 0.<=amount<.7 and np.min(at[:,2]-bottom[:,2])>.002,
         "소맷산, 몸판 진동과 연결 단수를 확인하세요.")
    band=np.arange(1,count+1,dtype=float)/count
    t=band[:,None,None]
    result=(1.-t)*at+t*bottom
    away=bottom[:,:2]-np.mean(bottom[:,:2],axis=0)
    result[:,:,:2]+=np.sin(t*np.pi)*away*amount
    return result


def bind_weights(anchor,piece,pairs):
    """가동 전후 연결점을 실제로 같은 본에 붙인다."""
    groups={g.name:g for g in piece.vertex_groups}
    lookup={g.index:g.name for g in anchor.vertex_groups}
    for src,dst in pairs:
        target=piece.data.vertices[dst]
        for i in [g.group for g in target.groups]:
            piece.vertex_groups[i].remove([dst])
        for row in anchor.data.vertices[src].groups:
            if row.weight<=0.:continue
            name=lookup[row.group]
            group=groups.get(name)
            if group is None:
                group=piece.vertex_groups.new(name=name)
                groups[name]=group
            group.add([dst],row.weight,"REPLACE")
    piece.data.update()


def join(anchor,piece,spec):
    """겉판과 외곽을 각각 잇고 새 고리의 점 대장을 돌려준다."""
    import bmesh
    from .transplant import vertices
    from .knit_sole import boundaries
    main=anchor.data
    part=piece.data
    need(not part.shape_keys and not main.shape_keys, "봉합은 가동 키보다 먼저 작업하세요.")
    H=vertices(main.vertices).astype(float)
    V=vertices(part.vertices).astype(float)
    total=len(V)
    size, ink, sign=spec['width'],spec['reverse'],spec['side']
    rows, lift=spec.get('rows',10),spec.get('lift',.08)
    need(0<rows*size<ink and 2*ink<=total,"소매의 끝 열 번호 오류")
    skin=spec['arm']
    border=[r for r in boundaries(main)if len(r)==skin and H[r,0].mean()*sign>0.]
    need(len(border)==2,"진동의 겉감과 외곽 고리를 확인하세요.")
    arm=sorted(border,key=lambda w:w.min())[0]
    arm=np.roll(arm,-int(np.argmin(np.linalg.norm(H[arm]-V[0],axis=1))))
    first=np.arange(size) if sign>0 else (-np.arange(size))%size
    outer=spread(H[arm],V[rows*size+first],rows+1,lift)[:-1]
    oldnormal=np.empty((len(part.loops),3),'f4')
    part.corner_normals.foreach_get("vector",oldnormal.ravel())
    # 테두리 역면의 줄은 겉에 일치시키되, 안쪽에서 보이는 봉제선 굵기를 보존한다.
    idx=np.arange(rows)[:,None]*size+first
    ink_direction=V[idx+ink]-V[idx]
    delta=H[arm+spec["outer"]]-H[arm]
    field=np.column_stack([np.interp(_arc(V[rows*size+first])[:-1],_arc(H[arm]),np.r_[q,q[0]]) for q in delta.T])
    w=smooth(np.arange(1,rows+1)/(rows+1))[:,None,None]
    V[idx]=outer
    V[idx+ink]=outer+w*ink_direction+(1.-w)*field
    part.vertices.foreach_set("co",np.ascontiguousarray(V,'f4').ravel())
    part.update()
    bm=bmesh.new()
    pairs=[]
    try:
        bm.from_mesh(part)
        bm.verts.ensure_lookup_table()
        uv=bm.loops.layers.uv.active
        rgb=bm.verts.layers.color.active
        need(uv is not None and rgb is not None,"소매의 UV와 색이 필요합니다.")
        anchor_colors=main.color_attributes.active_color.data
        for f in bm.faces:
            for v in f.loops:
                v[uv].uv[1]*=.964
        alpha=_arc(V[first]);beta=_arc(H[arm])
        for layer,addition in enumerate((0,ink)):
            top=arm+layer*spec['outer']
            bottom=first+addition
            pins=total+layer*skin+np.arange(skin)
            for src,dst in zip(top,pins):
                p=bm.verts.new(H[src].tolist())
                p[rgb]=anchor_colors[int(src)].color_srgb[:]
                pairs.append([int(src),int(dst)])
            bm.verts.index_update()
            bm.verts.ensure_lookup_table()
            loc={int(n):(float(x),.965+layer*.017)for n,x in zip(bottom,alpha)}
            loc.update({int(n):(float(x),.981+layer*.017)for n,x in zip(pins,beta)})
            for seq in _zip(bottom,pins,alpha,beta):
                use=seq[::-1] if layer else seq
                tri=bm.faces.new([bm.verts[i] for i in use])
                tri.smooth=True
                crosses=max(loc[v][0] for v in use)-min(loc[v][0] for v in use)>.5
                for l in tri.loops:
                    x,y=loc[l.vert.index]
                    l[uv].uv=(x+(1. if crosses and x<=.5 else 0.),y)
        bm.to_mesh(part)
    finally:
        bm.free()
    part.update()
    points=vertices(part.vertices)
    need(len(points)==total+skin*2 and np.max(abs(points[:total]-V))<.000001,
         "소매 봉합에서 기존 정점 순서 변경")
    normals=np.empty((len(part.loops),3),'f4')
    part.corner_normals.foreach_get("vector",normals.ravel())
    ids=np.empty(len(part.loops),'i4')
    part.loops.foreach_get("vertex_index",ids)
    use=ids[:len(oldnormal)]%ink>=rows*size
    normals[:len(oldnormal)][use]=oldnormal[use]
    part.normals_split_custom_set(normals.tolist())
    part.update()
    bind_weights(anchor,piece,pairs)
    return dict(anchor=anchor.name,piece=piece.name,pairs=pairs)


def check_motion(ctx,rows):
    """가동 중 같은 모프 및 본이 적용되는지 실제 접합 열을 확인한다."""
    from .transplant import vertices
    for chain in rows:
        anchor,piece=[ctx.objects[chain[k]]for k in ("anchor","piece")]
        bind_weights(anchor,piece,chain["pairs"])
        a,b=np.array(chain['pairs']).T
        def motion(o,keys):
            ks=o.data.shape_keys.key_blocks
            center=vertices(ks[0].data)[keys]
            return {k.name:vertices(k.data)[keys]-center for k in list(ks)[1:]}
        src=motion(anchor,a)
        dst=motion(piece,b)
        for name in set(src)|set(dst):
            diff=src.get(name,0.)-dst.get(name,0.)
            need(np.max(abs(diff))<.00001,"원단의 가동점이 서로 어긋납니다. "+piece.name+"/"+name+" "+str(np.max(abs(diff))*1000.))
