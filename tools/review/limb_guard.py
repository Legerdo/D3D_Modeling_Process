"""전신의 본 중심선이 피부 안에 있는지 확인하고 관절에서 떨어진 부위의 두께도 잰다."""
import math
import numpy as np


class DraftBands:
    """같은 정점 고리의 실측은 공유하되, 부위별 상한과 하한은 독립적으로 적용한다."""

    def __init__(self,profile,body,native,*,ranges=None):
        from scripts.model_pipeline.joint_math import limits_for,band_stats
        ranges=ranges if ranges is not None else {body:(0,len(native))}
        # 통상 검사의 Probe.clip과 동일하다. 별도 목록을 생략한 기존 인사는 전 단면을 사용한다.
        self.active={row["name"]:row.get("bands",list(profile["bands"]))for row in profile["clips"]}
        self.indices={}
        self.canonical={}
        self.reference={}
        self.limits={}
        groups_by_id={}
        for name in sorted({key for names in self.active.values() for key in names}):
            band=profile["bands"][name]
            groups=[]
            for v in band["sections"]:
                if v["mesh"] not in ranges:
                    raise ValueError(name+"은 지정한 전신 피부에서 확인할 수 없습니다.")
                if "indices" in v:
                    rows=np.asarray(v["indices"],dtype=int)
                else:
                    count=v["count"]
                    rows=v.get("start",0)+np.asarray(v["rows"],int)[:,None]*v.get("stride",count)+np.arange(count)
                offset,limit=ranges[v["mesh"]]
                if rows.ndim!=2 or not rows.size or rows.min()<0 or rows.max()>=limit:
                    raise ValueError(name+"의 단면에 필요한 정점이 없습니다.")
                groups.append(rows+offset)
            ids=np.vstack(groups)
            key=groups_by_id.setdefault((ids.shape,ids.tobytes()),name)
            if key==name:
                self.indices[key]=ids
                self.reference[key]=band_stats(native[ids])
            self.canonical[name]=key
            self.limits[name]=limits_for(profile,band)

    def failures(self,label,points):
        from scripts.model_pipeline.joint_math import band_stats,compare_band
        if not self.active.get(label):
            raise ValueError(label+"에 가동 단면을 지정하세요.")
        measured={}
        for title in self.active[label]:
            key=self.canonical[title]
            if key not in measured:
                measured[key]=band_stats(points[self.indices[key]])
            row=compare_band(self.reference[key],measured[key],self.limits[title])
            if row["flags"]:
                yield title,row


class MotionBands(DraftBands):
    """피부에 등록한 실제 단면을 모든 프레임의 보정 키와 함께 잰다."""

    def __init__(self,profile,body,native,glb,origin,*,ranges=None):
        from scripts.model_pipeline.joint_math import band_stats
        super().__init__(profile,body,native,ranges=ranges)
        self.geometry={}
        self.frame_count=0
        self.rest={}
        source=np.asarray(origin,int).reshape(-1)
        if (not len(source) or len(glb)!=len(source) or source.min()<0 or source.max()>=len(native)):
            raise ValueError("교환본의 정점 대응 범위를 확인하세요.")
        inverse=np.full(len(native),-1,dtype=int)
        inverse[source]=np.arange(len(glb))
        for name,ids in self.indices.items():
            other=inverse[ids]
            if np.any(other<0):
                raise ValueError(name+"의 원래 단면에 대응하지 않는 정점이 있습니다.")
            self.geometry[name]=ids,other
            self.rest[name]=(self.reference[name],band_stats(glb[other]))

    def start(self,label):
        if not self.active.get(label):
            raise ValueError(label+"에 가동 단면을 지정하세요.")
        self.current=self.active[label]
        self.record=dict(frames=0,passed=True,failures={},bands={},max_mm=0.)

    def sample(self,frame,native,glb):
        from scripts.model_pipeline.joint_math import band_stats,compare_band
        r=self.record
        r["frames"]+=1
        self.frame_count+=1
        measured={}
        for title in self.current:
            key=self.canonical[title]
            if key not in measured:
                first,second=self.geometry[key]
                a,b=native[first],glb[second]
                measured[key]=(float(np.linalg.norm(a-b,axis=2).max())*1000.,(band_stats(a),band_stats(b)))
            error,statistics=measured[key]
            r["max_mm"]=max(error,r["max_mm"])
            if error>.3:
                r["passed"]=False
                r["failures"].setdefault(title+"/mapping",dict(frame=frame,mm=round(error,5)))
            band=r["bands"].setdefault(title,{})
            for mode,values,reference in zip(("native","glb"),statistics,self.rest[key],strict=True):
                x=compare_band(reference,values,self.limits[title])
                if x["flags"]:
                    r["passed"]=False
                    r["failures"].setdefault(title+"/"+mode,dict(frame=frame,flags=x["flags"]))
                row=band.setdefault(mode,{})
                for k,f in (("width","width_min"),("area","area_min"),("min","volume_ratio"),("max","volume_ratio")):
                    if k not in row or (x[f]>row[k][0] if k=="max" else x[f]<row[k][0]):
                        row[k]=[x[f],frame]

    def result(self):
        r=self.record
        if not r["frames"]:
            raise ValueError("가동 중 검사한 단면이 없습니다.")
        r["max_mm"]=round(r["max_mm"],6)
        for band in r["bands"].values():
            for mode in band.values():
                for values in mode.values():
                    values[0]=round(values[0],6)
        return r


def segments():
    result={}
    for trunk,child in (("pelvis","spine_01"),("spine_01","spine_02"),("spine_02","spine_03"),
                        ("spine_03","neck_01"),("neck_01","head")):
        result[trunk]=(child,5)
    for side in ("l","r"):
        for root,end,n in (("thigh","calf",21),("calf","foot",21),("foot","ball",9),
                           ("clavicle","upperarm",9),("upperarm","lowerarm",21),("lowerarm","hand",21)):
            result[root+"_"+side]=(end+"_"+side,n)
    return result


def enclosed(tree, point):
    """오목한 접힘과 경계의 단일 면 법선만으로 바깥이라고 단정하지 않는다."""
    inside=0
    for axis in ((.78,.59,.11),(-.62,.13,.8),(.08,.82,-.47)):
        start=point.tolist()
        for count in range(64):
            hit=tree.ray_cast(start,axis)[0]
            if hit is None:
                inside+=count%2
                break
            start=(np.asarray(hit)+np.asarray(axis)*.012).tolist()
        else:
            raise ValueError("겹친 피부의 안팎을 구별할 수 없습니다.")
    return inside>=2


def _directions(start,end):
    v=end-start
    v=v/np.linalg.norm(v)
    tag=np.eye(3)[np.argmin(abs(v))]
    a=np.cross(v,tag)
    a/=np.linalg.norm(a)
    b=np.cross(v,a)
    return [tuple(a*math.sin(k*math.pi/6)+b*math.cos(k*math.pi/6)) for k in range(12)]


def _points(labels, coords):
    for name,(end,count)in labels.items():
        start,stop=coords[name],coords[end]
        yield name,(start+np.linspace(0.,1.,count)[:,None]*(stop-start))*1000.


def _diameter(tree,origin,rays):
    stations=[tree.ray_cast(origin,axis)[3] for axis in rays]
    if any(d is None for d in stations):
        return None
    return min(a+b for a,b in zip(stations[:6],stations[6:],strict=True))


class Profile:
    """미터 입력과 mm 기록. 정점 두 고리만으로는 걸러지지 않는 뼈축 이탈을 찾는다."""
    def __init__(self, asset, body, *, attached=()):
        pts,tri=asset.surface(body)
        for name in attached:
            more,faces=asset.surface(name)
            tri=np.vstack([tri,faces+len(pts)])
            pts=np.vstack([pts,more])
        self.faces=tri.tolist()
        self.labels=segments()
        names=set(self.labels)|{b for b,n in self.labels.values()}
        self.nodes={n.get("name"):k for k,n in enumerate(asset.nodes) if n.get("name")in names}
        if names-set(self.nodes):
            raise ValueError("전신 축 판독 본 누락 "+str(names-set(self.nodes)))
        self.base=self.measure(pts,asset.matrices)
        self.count=sum(s[1]for s in self.labels.values())

    def measure(self, xyz, matrices):
        centers={k:matrices[i][:3,3]for k,i in self.nodes.items()}
        return self.measure_positions(xyz,centers)

    def measure_positions(self,xyz,centers):
        from mathutils.bvhtree import BVHTree
        tree=BVHTree.FromPolygons((xyz*1.e3).tolist(),self.faces,all_triangles=True)
        record={}
        for name,points in _points(self.labels,centers):
            rows=[]
            rays=_directions(points[0],points[-1])
            for j,point in enumerate(points):
                source=point.tolist()
                near,normal,_,distance=tree.find_nearest(source)
                if distance is None:
                    raise ValueError(name+"의 지지면 누락")
                if (np.asarray(near)-point)@np.asarray(normal)<0. or distance<5.:
                    if not enclosed(tree,point):
                        distance=-distance
                diameter=_diameter(tree,source,rays) if distance>0 and (j%2==0 or j==len(points)-1) else None
                rows.append((float(distance),diameter))
            record[name]=rows
        return record

    def sample(self, xyz, matrices):
        return summarize(self.base,self.measure(xyz,matrices))


def summarize(base, measurement):
    """가장 얇은 쪽의 여유와 서로 마주 보는 두 광선의 합을 각각 보존한다."""
    result={}
    if set(base)!=set(measurement):
        raise ValueError("검사한 구간이 중립과 다릅니다.")
    for name,series in measurement.items():
        gaps=[]; widths=[]
        for i,((d0,w0),(d,w))in enumerate(zip(base[name],series,strict=True)):
            if d0>=3.:
                gaps.append([round(d/d0,5),i,round(d,3),round(d0,3)])
            if w0 is not None and w0>5. and w is not None:
                widths.append([round(w/w0,5),i,round(w,3),round(w0,3)])
        if not gaps:
            raise ValueError(name+"에서 중립의 유효한 기준점이 없습니다.")
        result[name]=dict(edge=min(gaps),chord=min(widths) if widths else None,
                          inside=min(x[2] for x in gaps)>0)
    return result


def compress(rows):
    result={}
    for row in rows:
        for name,check in row["profile"].items():
            item=result.setdefault(name,dict(escape=[],near=None,thin=None))
            if not check["inside"]:
                item["escape"].append(row["frame"])
            for source,target in (("edge","near"),("chord","thin")):
                if check[source] and (item[target] is None or check[source][0]<item[target]["ratio"]):
                    val,index,mm,normal=check[source]
                    item[target]=dict(frame=row["frame"],ratio=val,station=index,mm=mm,rest_mm=normal)
    return result


class FittedProfile(Profile):
    """원단 압박과 신발 높이를 적용한 마지막 편집 자세에서 같은 229개 지점을 확인한다."""
    def __init__(self,points,faces,centers):
        self.faces=faces.tolist()
        self.labels=segments()
        self.names=sorted(set(self.labels)|{k for k,n in self.labels.values()})
        self.base=self.measure_positions(points,centers)

    def inspect(self,points,centers):
        return summarize(self.base,self.measure_positions(points,centers))


def first_flags(limbs):
    """기준을 벗어나면 재현할 부위·순서 및 프레임을 출력한다."""
    result={}
    for k,v in limbs.items():
        narrow=v["thin"] and v["thin"]["ratio"]<.64
        if v["escape"] or narrow:
            result[k]=dict(first_escape=next(iter(v["escape"]),None),thin=v["thin"],near=v["near"])
    return result
