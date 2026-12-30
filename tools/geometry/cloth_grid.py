"""의상의 정규 사각 격자 안에서만 선형 보간이 가능한 행과 열을 골라낸다."""
import numpy as np
from scripts.base import need


def grids(n,edges,minimum=500):
    """독립된 평면 격자만 선별한다. 고리·실밥·원통·혼합 위상은 그대로 둔다."""
    lo,hi=np.sort(edges,axis=1).T
    start=np.bincount(lo,minlength=n).cumsum()
    end=np.bincount(hi,minlength=n).cumsum()
    tails=np.r_[0,np.flatnonzero(start==end)+1]
    out=[]
    for a,b in zip(tails,tails[1:]):
        if b-a<minimum:continue
        selected=(a<=lo)&(lo<b)
        lengths=(hi-lo)[selected]
        step=np.unique(lengths)
        if len(step)!=2 or step[0]!=1 or (b-a)%step[-1]:continue
        width=int(step[-1])
        height=int((b-a)//width)
        if min(width,height)<5 or len(lengths)!=2*width*height-width-height:continue
        if np.any((lo[selected]-a)[lengths==1]%width==width-1):continue
        out.append((int(a),height,width))
    return out


def axis_bounds(values,first):
    """각 축 방향의 인접 두 점이 만드는 선분에서 중간 점까지의 직교 거리와 속성 차이."""
    src=values if first else values.swapaxes(0,1)
    left,p,right=src[:-2],src[1:-1],src[2:]
    v=right[:,:,:3]-left[:,:,:3]
    t=np.clip(((p[:,:,:3]-left[:,:,:3])*v).sum(2)/np.maximum(1.e-10,(v*v).sum(2)),0.,1.)
    error=p-(left+(right-left)*t[:,:,None])
    deviation=np.linalg.norm(error[:,:,:3],axis=2).max(1)*1000.
    color=np.max(abs(error[:,:,3:7]),axis=(1,2))
    w=np.max(abs(error[:,:,7:]),axis=(1,2))
    return np.column_stack([deviation,color,w])


def kept(bounds,limit):
    """각 축에서 연속하는 두 줄은 결코 한꺼번에 생략하지 않는다."""
    rel=(bounds/np.asarray(limit)).max(axis=1)
    keep=np.ones(len(rel)+2,bool)
    for i in range(len(rel)):
        if rel[i]<=1 and keep[i]:
            keep[i+1]=False
    return np.flatnonzero(keep)



def perimeter(start,h,w):
    idx=np.arange(start,start+h*w).reshape(h,w)
    return np.r_[idx[0],idx[1:,-1],idx[-1,-2::-1],idx[-2:0:-1,0]]


def weave(start,h,w,ys,xs):
    """남긴 격자끼리 사각면을 만든다. 재단선을 만나는 긴 변은 원래의 모든 점에 연결한다."""
    need(ys[0]==xs[0]==0 and ys[-1]==h-1 and xs[-1]==w-1 and
         all(np.all((np.diff(t)>0)&(np.diff(t)<=2))for t in (ys,xs)),"생략 금지 경계 또는 간격")
    for y0,y1 in zip(ys,ys[1:]):
        for x0,x1 in zip(xs,xs[1:]):
            a,b,c,d=(int(start+y*w+x)for y,x in ((y0,x0),(y0,x1),(y1,x1),(y1,x0)))
            top=y0==0 and x1-x0==2
            right=x1==w-1 and y1-y0==2
            bottom=y1==h-1 and x1-x0==2
            left=x0==0 and y1-y0==2
            if not (top or bottom or left or right):
                yield (a,b,c,d)
                continue
            ring=[a]
            if top:ring.append(a+1)
            ring.append(b)
            if right:ring.append(b+w)
            ring.append(c)
            if bottom:ring.append(d+1)
            ring.append(d)
            if left:ring.append(a+w)
            # 부채꼴의 중심이 분할한 변 위에 있으면 납작한 삼각형이 생긴다.
            base=(c if left else d)if top else (b if left else a)
            i=ring.index(base)
            ring=ring[i:]+ring[:i]
            for j in range(1,len(ring)-1):
                yield ring[0],ring[j],ring[j+1]


def center_fans(points,patch,threshold,width):
    """두 축을 동시에 성기게 할 때 꼬인 사각형의 양 대각선을 시험하고 중앙 점을 복구한다."""
    if threshold is None:return patch
    ids=[i for i,q in enumerate(patch)if len(q)==4 and sorted((abs(q[0]-q[1]),abs(q[1]-q[2])))==[2,2*width]]
    if not ids:return patch
    blocks=np.asarray([patch[i] for i in ids])
    mid=(blocks[:,0]+blocks[:,2])//2
    a=points[blocks,:3]
    norm=np.linalg.norm((a[:,:2]+a[:,2:])*.5-points[mid,None,:3],axis=2)
    restore={i:int(k)for i,k,test in zip(ids,mid,norm.max(1),strict=True)if test>threshold*.001}
    out=[]
    for i,q in enumerate(patch):
        if i not in restore:out.append(q)
        else:out.extend([(q[j-1],q[j],restore[i])for j in range(4)])
    return out


def regrid(source,faces,parts,limit,center=None):
    """네 귀퉁이와 외곽, 제외한 실밥의 점 번호를 보존하며 전체 메시용 대응표를 돌려준다."""
    need(np.isfinite(source).all() and len(limit)==3 and min(limit)>0 and np.isfinite(limit).all(),
         "위치·색상·본 허용량을 확인하세요.")
    n=len(source)
    ownership=np.full(n,-1,int)
    for j,(a,h,w)in enumerate(parts):
        lo=ownership[a:a+h*w]
        need(a>=0 and len(lo)==h*w and min(h,w)>=5 and np.all(lo<0),"겹치거나 비어 있는 격자")
        lo[:]=j
    pools=[{}for spec in parts]
    output=[]
    for face in faces:
        k=ownership[face[0]]
        if k<0:
            need(all(ownership[s]<0 for s in face),"경계를 공유한 옷감은 변경할 수 없습니다.")
            output.append(face)
            continue
        a,h,w=parts[k]
        t=min(face)
        need(len(face)==4 and all(ownership[s]==k for s in face)and t not in pools[k],
             "정규 사각 외부의 면이 들어왔습니다.")
        idx=face.index(t)
        cell=tuple(face[idx:]+face[:idx])
        expected=t,t+1,t+1+w,t+w
        need(cell==expected or cell==(t,t+w,t+1+w,t+1),"격자 순서 불일치")
        pools[k][t]=cell==expected
    bounds=[]
    for (a,h,w),pool in zip(parts,pools,strict=True):
        need(len(set(pool.values()))==1 and len(pool)==(h-1)*(w-1) and
             all((i-a)%w<w-1 for i in pool),"뒤집힌 면 또는 빠진 사각 격자")
        data=source[a:a+h*w].reshape(h,w,-1)
        ys,xs=(kept(axis_bounds(data,axis),limit) for axis in (True,False))
        forward=pool[a]
        patch=list(weave(a,h,w,ys,xs))
        patch=center_fans(source,patch,center,w)
        if not forward:patch=[q[::-1]for q in patch]
        output.extend(patch)
        bounds.append((a,h,w,patch))
    ids=np.unique(np.fromiter((j for f in output for j in f),dtype=np.int32))
    mapping=np.full(n,-1,np.int32)
    mapping[ids]=np.arange(len(ids))
    for a,h,w in parts:
        need(np.all(mapping[perimeter(a,h,w)]>=0),"외곽의 점이 사라졌습니다.")
    return ids, [tuple(int(mapping[j])for j in f)for f in output],bounds



def reshape(ob,limit=(.32,.05,.026),peak_mm=.6):
    """기저의 편집 격자를 재조립한다. 해제·가동 키나 정점 번호 의존성이 있는 옷에는 쓰지 않는다."""
    import bpy
    from mathutils.bvhtree import BVHTree
    from .transplant import vertices
    old=ob.data
    need(not old.shape_keys and old.users==1 and len(old.uv_layers)==1 and len(old.color_attributes)==1
         and len(old.materials)==1 and len(ob.vertex_groups)>0 and not old.keys()
         and all(p.use_smooth for p in old.polygons),"단일 재료·부드러운 정점색 원단의 기저 격자만 지원 "+ob.name)
    need(0.<peak_mm<=.75,"표면 재투영 허용값 확인")
    allowed={'position','sharp_face','sharp_edge','custom_normal',old.uv_layers.active.name,old.color_attributes.active_color.name}
    need(all(q.name.startswith(".")or q.name in allowed for q in old.attributes),
         "별도 메시 속성이 있는 옷은 기존 격자를 유지하세요.")
    n=len(old.vertices)
    p=vertices(old.vertices)
    colors=old.color_attributes.active_color
    need(colors.domain=="POINT" and colors.data_type=="BYTE_COLOR","바이트 정점색 필요")
    col=np.empty((n,4),'f4')
    colors.data.foreach_get('color_srgb',col.ravel())
    weights=np.zeros((n,len(ob.vertex_groups)),'f4')
    for v in old.vertices:
        for row in v.groups:weights[v.index,row.group]=row.weight
    loops=np.empty(len(old.loops),'i4')
    old.loops.foreach_get("vertex_index",loops)
    def point(data,width):
        a=np.empty((len(loops),width),'f4')
        data.foreach_get("vector",a.ravel())
        b=np.zeros((n,width),'f4')
        b[loops]=a
        need(np.array_equal(b[loops],a)and np.isfinite(a).all(),"단면 UV나 법선이 갈라진 옷 "+ob.name)
        return b
    uv=point(old.uv_layers.active.uv,2)
    normal=point(old.corner_normals,3)
    edges=np.empty((len(old.edges),2),'i4')
    old.edges.foreach_get("vertices",edges.ravel())
    parts=grids(n,edges)
    need(parts,"격자가 없습니다. "+ob.name)
    data=np.column_stack([p,col,weights])
    ids,faces,panels=regrid(data,[v.vertices[:]for v in old.polygons],parts,limit,peak_mm*.96)
    peak=0.
    for a,h,w,patch in panels:
        surface=BVHTree.FromPolygons(p[a:a+h*w].tolist(),[tuple(v-a for v in f)for f in patch])
        err=max(surface.find_nearest(t)[3] for t in p[a:a+h*w])*1000.
        peak=max(peak,err)
    need(peak<=peak_mm,"면 재투영 오차 초과 "+ob.name+" "+str(peak))
    color_name=colors.name
    mesh=bpy.data.meshes.new(old.name+".grid")
    mesh.from_pydata(p[ids].tolist(),[],faces,shade_flat=False)
    need(not mesh.validate(verbose=False)and len(mesh.vertices)==len(ids),"조정한 격자 구조 확인")
    mesh.update()
    mesh.materials.append(old.materials[0])
    corners=np.empty(len(mesh.loops),'i4')
    mesh.loops.foreach_get("vertex_index",corners)
    layer=mesh.uv_layers.new(name=old.uv_layers.active.name)
    layer.uv.foreach_set("vector",uv[ids[corners]].ravel())
    rgb=mesh.color_attributes.new(name=color_name,type="BYTE_COLOR",domain="POINT")
    rgb.data.foreach_set("color_srgb",col[ids].ravel())
    mesh.color_attributes.active_color=rgb
    mesh.normals_split_custom_set_from_vertices(normal[ids].tolist())
    labels=[(row.name,row.lock_weight)for row in ob.vertex_groups]
    ob.data=mesh
    if not ob.vertex_groups:
        for name,lock in labels:
            group=ob.vertex_groups.new(name=name)
            group.lock_weight=lock
    need([v.name for v in ob.vertex_groups]==[name for name,_ in labels],"원단의 본 번호 변경")
    for j,v in enumerate(ids):
        for q in np.flatnonzero(weights[v]>0.):
            ob.vertex_groups[int(q)].add([j],float(weights[v,q]),'REPLACE')
    mesh.update()
    need(np.array_equal(p[ids],vertices(mesh.vertices)) and len(mesh.color_attributes)==1,
         "원단의 남긴 좌표나 색 속성이 변경됐습니다.")
    # 대체한 복사본만 정리한다. 외부 파일이나 링크된 메시를 지우지 않는다.
    label=old.name
    need(old.users==0 and not old.library,"다른 오브젝트가 쓰는 옷감")
    bpy.data.meshes.remove(old)
    mesh.name=label
    report=dict(before=n,after=len(ids),panels=len(parts),peak_mm=round(peak,5))
    ob["PanelGrid"]=report
    return report
