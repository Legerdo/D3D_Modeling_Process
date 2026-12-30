"""연결할 두 표면의 원래 정점·면 대응을 남긴다. 위치 단위는 m, 위쪽은 Z."""
import numpy as np


def _check(ok, msg):
    if not ok:
        raise ValueError(msg)


def edge_pairs(faces):
    for row in faces:
        for a,b in zip(row, (*row[1:],row[0])):
            yield int(a),int(b)


def adjacent_row(faces, ring, previous):
    """사각 단면의 한쪽 이웃 고리를 원래 순서로 얻는다. 극점에서는 추측하지 않는다."""
    near = {int(i):set() for i in ring}
    for a,b in edge_pairs(faces):
        if a in near: near[a].add(b)
        if b in near: near[b].add(a)
    block=set(ring)|set(previous)
    candidates=[near[i]-block for i in ring]
    _check(all(len(v)==1 for v in candidates),"분기된 단면입니다. 고리를 직접 지정하세요.")
    result=[int(next(iter(v))) for v in candidates]
    _check(len(set(result))==len(ring),"같은 점에 두 단면이 만납니다.")
    return result


def split_rim(faces, keep):
    """남긴 부분과 잘라낸 부분이 정확히 한 번 만나는 폐곡선만 허용한다."""
    edges={}
    for fid,(row,preserve) in enumerate(zip(faces,keep,strict=True)):
        for a,b in edge_pairs([row]):
            ref=tuple(sorted((a,b)))
            edges.setdefault(ref,[]).append((bool(preserve),a,b))
    boundary={}
    for sharing in edges.values():
        if not (any(a[0] for a in sharing) and not all(a[0] for a in sharing)): continue
        _check(len(sharing)==2,"목 절단선에 세 면 이상이 만납니다.")
        (_,a,b),(_,c,d)=sorted(sharing,reverse=True)
        _check(a==d and b==c and a not in boundary,"목 절단선 방향 또는 분기 오류")
        boundary[a]=b
    _check(len(boundary)>=3 and set(boundary)==set(boundary.values()),"끊긴 목 경계")
    out=[min(boundary)]
    while boundary[out[-1]]!=out[0]:
        out.append(boundary[out[-1]])
    _check(len(out)==len(boundary),"목 경계가 둘 이상입니다.")
    return np.asarray(out,np.int64)


def crop(faces, keep, count):
    ring=split_rim(faces,keep)
    fi=np.flatnonzero(keep)
    used=np.unique(np.concatenate([np.asarray(faces[i]) for i in fi]))
    mapping=np.full(count,-1,dtype=np.int64)
    mapping[used]=np.arange(len(used))
    _check(mapping[ring].min()>=0 and used[-1]<count,"파생 정점 누락")
    return dict(used=used,face_ids=fi,ring=mapping[ring],
                faces=[mapping[np.asarray(faces[i],int)].tolist() for i in fi],mapping=mapping)


def torso(points, faces, neck, base):
    """절단 고리 아래의 연결 성분만 남긴다. 기준망 자체를 덮어쓰지 않는다."""
    ring=set(map(int,neck))
    _check(len(ring)==len(neck) and len(ring)>2 and base not in ring,"목 띠 등록 오류")
    graph=[set()for _ in points]
    for a,b in edge_pairs(faces):
        if a not in ring and b not in ring:
            graph[a].add(b)
            graph[b].add(a)
    live={base}
    stack=[base]
    while stack:
        nxt=graph[stack.pop()]-live
        stack.extend(nxt)
        live.update(nxt)
    keep=[any(i in live for i in q) for q in faces]
    result=crop(faces,keep,len(points))
    _check(set(result['used'][result['ring']])==ring,"목 기준점과 실제 절단 경계가 다릅니다.")
    return result


def port(points, faces, center, radius, height):
    """뒤통수 하부에 목 연결부를 낸다. 눈·입의 기존 경계는 보존한다."""
    center=np.asarray(center,float);radius=np.asarray(radius,float)
    _check(center.shape==radius.shape==(2,) and min(radius)>0,"목 타원 입력 오류")
    hit=(((points[:,:2]-center)/radius)**2).sum(1)<1.
    hit &= points[:,2]<height
    keep=[not hit[row].any() for row in faces]
    return crop(faces,keep,len(points))


def smooth_cut(points, faces, ring, passes=6):
    """새 절단선 주위에만 계단 제거용 변위를 확산한다."""
    ring=np.asarray(ring)
    result=points.copy()
    a,b=np.asarray(list(edge_pairs(faces)),dtype=np.int64).T
    for i in range(passes):
        r=result[ring]
        result[ring]=.54*r+.23*(np.roll(r,1,0)+np.roll(r,-1,0))
    displacement=result-points
    count=np.maximum(1,np.bincount(a,minlength=len(points)))
    for i in range(5):
        updates=np.column_stack([np.bincount(a,weights=c[b],minlength=len(points))/count for c in displacement.T])
        updates[ring]=displacement[ring]
        displacement=.6*updates+.4*displacement
    return points+displacement


def _turn(ring):
    x,y=ring[:,:2].T
    return float(x@np.roll(y,-1)-y@np.roll(x,-1))


def _around(row,center):
    dist=row[:,:2]-center
    return np.arctan2(dist[:,1],dist[:,0])


def _arc(pos):
    seg=np.linalg.norm(np.diff(np.vstack([pos,pos[0]]),axis=0),axis=1)
    _check(seg.min()>1.e-9,"목 경계의 중복점")
    return np.r_[0.,np.cumsum(seg)/seg.sum()]


def _zip(a,b,al,bl):
    # 두 고리를 같은 위치에 접어 겹치지 않고, 호의 진행 순서대로 삼각형을 편다.
    i=j=0
    out=[]
    while i<len(a) or j<len(b):
        if j==len(b) or (i<len(a) and al[i+1]<=bl[j+1]):
            out.append([int(a[i]),int(a[(i+1)%len(a)]),int(b[j%len(b)])])
            i+=1
        else:
            out.append([int(a[i%len(a)]),int(b[(j+1)%len(b)]),int(b[j])])
            j+=1
    return out


def bridge(upper, ring, lower, steps, *, taper=.03):
    """고밀도 머리의 경계를 몸과 같은 수의 새 하단 고리로 연결한다.

    upper 경계는 남아 있는 머리 면의 진행 순서, lower는 몸 표면의 역순이다.
    반환된 rows[0]은 lower와 같은 위치·순서다. 상단에는 새로운 이음이 없다.
    """
    hi=upper[ring]
    lo=np.asarray(lower,float)
    n=len(lo)
    _check(steps>=4 and n>=6 and 0<=taper<.2,"목 세분 수 또는 폭 확인")
    _check(_turn(hi)>0 and _turn(lo)>0,"양쪽 연결선의 감김 방향을 확인하세요.")
    c=lo[:,:2].mean(axis=0)
    a0=_around(lo,c)[0]
    d=(_around(hi,c)-a0+np.pi)%(2*np.pi)-np.pi
    ring=np.roll(ring,-int(np.argmin(abs(d))))
    hi=upper[ring]
    # 기울어진 상단과 하단의 국소 밀도 차이는 부드러운 호 길이로 조정한다.
    trace=lambda y: y*np.array([1.,1.,.25])
    al=_arc(trace(lo));bl=_arc(trace(hi))
    goal=np.column_stack([np.interp(al[:-1],bl,np.r_[v,v[0]]) for v in hi.T])
    _check(np.min(goal[:,2]-lo[:,2])>.001,"목 안쪽에 역전된 높이가 있습니다.")
    time=np.linspace(0.,1.,steps+1)[:-1,None,None]
    pivot=(c+hi[:,:2].mean(axis=0))*.5
    mix=time**2*(.5+.5*time)
    verts=(1-time)*lo+time*goal
    verts[:,:,:2]=lo[:,:2]+mix*(goal[:,:2]-lo[:,:2])
    verts[:,:,:2]-=taper*np.sin(np.pi*time)*(verts[:,:,:2]-pivot)
    rows=np.arange(steps*n).reshape(steps,n)+len(upper)
    a=rows[:-1];b=rows[1:]
    faces=np.stack((a,np.roll(a,-1,1),np.roll(b,-1,1),b),axis=2).reshape(-1,4).tolist()
    faces+=_zip(rows[-1],ring,al,bl)
    _check(np.isfinite(verts).all() and np.allclose(verts[0],lower,atol=1.e-9),"목 기저면 손실")
    return verts.reshape(-1,3),faces,rows,ring


def protect_split(rest, restored, low, high, protect):
    """몸 복원과 신발 해제를 분리한다. 지정한 목 경계의 두 변위는 각각 0이다."""
    if not np.isfinite([low,high]).all() or not low<high:
        raise ValueError("신발 복원 높이 오류")
    delta=restored-rest
    protected=np.asarray(protect,int)
    if protected.size:
        _check(protected.min()>=0 and protected.max()<len(rest),"목 보호점 범위 오류")
        delta[protected]=0.
    vel=np.clip((high-rest[:,2])/(high-low),0,1)[:,None]
    foot=delta*vel**2*(3-2*vel)
    return rest+(delta-foot),rest+foot


def pack_cut(part, result, out):
    out.update({part+'_'+k:v for k,v in result.items() if k!='faces'})
    out[part+'_corners']=np.concatenate(result['faces'])
    out[part+'_counts']=np.array([len(f) for f in result['faces']],np.int32)


def build(body, base_faces, top, top_faces, ink, ink_faces, recipe):
    """지정한 목 고리 양쪽의 피부를 자르고 원래 면 및 새 연결 선을 기록한다."""
    lower=torso(body,base_faces,recipe['neck_ring'],recipe['below'])
    outer=lower['ring'][::-1]
    offset=np.asarray(recipe['translation_m'])
    out={'offset':offset,'body_seam':outer}
    pack_cut('trunk',lower,out)
    for label,coords,faces in [('crown',top,top_faces),('ink',ink,ink_faces)]:
        plan=recipe[label]
        cut=port(coords,faces,plan['center_m'],plan['radius_m'],plan['limit_m'])
        at=cut['ring']
        original=coords[cut['used']]
        xyz=smooth_cut(original,cut['faces'],at)
        if label=='ink':
            # 반대 면으로 그리는 외곽선이 목 위에 검은 고리로 드러나지 않게 끝을 안으로 접는다.
            depth=np.zeros(len(xyz));depth[at]=1.
            a,b=np.array(list(edge_pairs(cut['faces']))).T
            for _ in range(6):
                copy=depth.copy()
                np.maximum.at(copy,a,depth[b]*.76)
                np.maximum.at(copy,b,depth[a]*.76)
                depth=copy
            xyz[:,2]+=plan['recess_m']*depth
        else:
            source=body[lower['used'][outer]]
            new,extra,rows,anchor=bridge(xyz+offset,at,source,recipe['rows'],taper=recipe['taper'])
            out.update(joins=rows,border=anchor,extension=new)
            cut['faces'].extend(extra)
        out[label+'_move']=xyz-original
        pack_cut(label,cut,out)
    _check(np.allclose(body[out['trunk_used'][outer]],out['extension'][:len(outer)]),"기준 목과 접합면이 다릅니다.")
    return out


def strip_weights(weights, root_column, rows):
    """같은 몸쪽 가중치에서 출발해 머리 본으로 점차 이동한다."""
    w=np.asarray(weights,float)
    _check(w.ndim==2 and 0<=root_column<w.shape[1] and np.isfinite(w).all() and np.all(w>=0.)
           and np.allclose(w.sum(1),1.,atol=1.e-6),"목 가중치 오류")
    t=np.arange(rows,dtype=float)/rows
    h=t*t*(3.-2.*t)
    v=(1.-h[:,None,None])*w[None,:,:]
    v[:,:,root_column]+=h[:,None]
    # 내보내기에서 예고 없이 다섯 번째 가중치가 잘리는 것을 막는다.
    if v.shape[2]>4:
        ix=np.argsort(v,axis=2)[:,:,:-4]
        np.put_along_axis(v,ix,0.,axis=2)
    v/=v.sum(2,keepdims=True)
    _check(np.allclose(v[0],w,atol=2.e-6),"기저의 본이 4개를 넘습니다.")
    v[0]=w
    return v.reshape(-1,w.shape[1])
