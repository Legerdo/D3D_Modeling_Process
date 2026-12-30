"""실제 부위에서만 치맛단·앞판이 허벅지를 타고 오르게 하는 동작별 보정 키."""
import numpy as np


def _smooth(t, lo, hi):
    q = np.clip((t-lo)/(hi-lo),0.,1.)
    return q*q*(3.-2.*q)


def balance_frames(selection):
    """소매가 허리를 지나는 의자 자세와 한 발 균형은 진입과 복귀를 한 프레임도 건너뛰지 않는다."""
    from . import yoga
    keys=set(selection)
    for mark in yoga.marks():
        if mark["id"] in ("balance_l","balance_r","chair","palms"):
            keys.update(range(mark["start"]-1,mark["end"]))
    return sorted(keys)


def clearance_parts(groups):
    """착장과 분리되어 보여야 하는 노출면과 내부 접합면을 구분한다."""
    if not isinstance(groups,list):
        raise ValueError("장비 검사에는 묶음 목록이 필요합니다.")
    selected={}
    pairs=[]
    for row in groups:
        if (not isinstance(row,dict) or set(row)-{"equipment","clear","outer","after","self","native"} or
                type(row.get("native",False))!=bool or not {"equipment","clear"}<=set(row) or
                not isinstance(row["equipment"],dict) or not row["equipment"] or
                not isinstance(row["clear"],list) or not row["clear"]):
            raise ValueError("외장과 상대 부품을 함께 지정하세요.")
        names=[*row["equipment"],*row["clear"]]
        if not all(isinstance(n,str) and n for n in names) or len(names)!=len(set(names)):
            raise ValueError("같은 장비가 중복되거나 이름이 비었습니다.")
        for name in names:
            end=row["equipment"].get(name,0)
            if type(end)!=int or end<0 or (name in selected and selected[name]!=end):
                raise ValueError("외장 정점 범위가 잘못됐거나 부품별로 달라집니다.")
            selected[name]=end
        after=row.get("after",{})
        solo=row.get("self",[])
        if (not isinstance(after,dict) or set(after)-set(row["equipment"]) or
                not isinstance(solo,list) or not all(isinstance(x,str) and x in row["equipment"] for x in solo)):
            raise ValueError("뒤쪽 원단과 자체 접힘을 검사할 부품을 지정하세요.")
        for key,first in after.items():
            if type(first)!=int or first<=0 or row["equipment"][key]!=0:
                raise ValueError("역면 끝과 원단 시작을 구분하세요.")
        outside=row.get("outer",{})
        if not isinstance(outside,dict)or set(outside)-set(row["equipment"]) or set(outside)&set(after):
            raise ValueError("겉면 검사할 끈을 먼저 등록하세요.")
        for name,limit in outside.items():
            if type(limit)!=int or limit<=0 or row["equipment"][name]!=0:
                raise ValueError("끈의 겉면과 안쪽 지지 범위를 분리하세요.")
        for guard in row["equipment"]:
            pairs.extend((guard,n)for n in row["clear"])
        for name in solo:
            if name in outside or name in after or row["equipment"][name]!=0:
                raise ValueError("자체 접힘은 연결된 원단 전체에서 검사하세요.")
            pairs.append((name,name))
    if len(pairs)!=len(set(pairs)):
        raise ValueError("같은 두 부품을 중복 검사합니다.")
    return selected,pairs


def separate_contacts(hits,faces,mapping=None):
    """UV 경계의 중복 정점을 원래 번호로 돌려 본 뒤, 꼭짓점을 공유하지 않는 쌍만 센다."""
    if not hits:
        return []
    p=np.asarray(hits,dtype=int).reshape(-1,2)
    p=p[p[:,0]<p[:,1]]
    ids=faces if mapping is None else mapping[faces]
    connected=(ids[p[:,0],:,None]==ids[p[:,1],None,:]).any((1,2))
    return p[~connected].tolist()


def exposed(faces,limit,mapping=None,*,after=False):
    if limit==0:
        return faces
    # 숫자는 내보낸 정점 수가 아닌, 제작 시 첫 번째 고정대 정점의 번호다.
    index=faces if mapping is None else mapping[faces]
    mask=index<limit
    keep=mask.all(axis=1)
    if (np.any(mask.any(axis=1)!=keep) or not np.any(keep) or np.all(keep)
            or len(np.unique(index[keep]))!=limit):
        raise ValueError("장착대 경계와 외장 삼각형을 확인하세요.")
    return faces[~keep if after else keep]


def layer_weights(existing,inside,gain):
    """겉판과 안쪽 옷의 겹치는 지점만 같은 관절 추종으로 옮긴다."""
    w=np.asarray(existing)
    target=np.asarray(inside)
    t=np.asarray(gain)
    if (w.ndim!=2 or w.shape!=target.shape or not np.issubdtype(w.dtype,np.floating)
            or any(not np.isfinite(x).all() or np.any(x<0.) for x in (w,target,t))
            or np.any(t>1.) or not np.allclose(w.sum(1),target.sum(1),atol=1.e-6)):
        raise ValueError("겉판과 안쪽 옷의 관절 분담 및 전환 비율을 확인하세요.")
    return (w+np.broadcast_to(t,(len(w),))[:,None]*(target-w)).astype(w.dtype)


def pair_hems(spec):
    """서로 닿으면 안 되는 안팎 두 겹의 타고 오르는 동작과 검사 대상을 연결한다."""
    pieces=list(spec.get("skirts",[]))
    groups=list(spec.get("clearance_pairs",[]))
    for row in spec.get("hem_layers",[]):
        if not isinstance(row,dict) or set(row)-{"outside","inside","fixed"}:
            raise ValueError("두 겹의 가동 목록을 확인하세요.")
        for key in ("inside","outside","fixed"):
            names=row.get(key,[])
            if (not isinstance(names,list) or (key!="fixed" and not names)
                    or not all(isinstance(n,str) and n for n in names)):
                raise ValueError("원단의 부품 이름을 지정하세요.")
        inner,outer,other=row["inside"],row["outside"],row.get("fixed",[])
        together=outer+inner+other
        if len(set(together))!=len(together) or set(outer+inner)&set(spec.get("outer",[])):
            raise ValueError("같은 옷을 중복 등록하거나 다른 움직임에 겹쳐 두었습니다.")
        pieces.extend(inner+outer)
        groups.append(dict(equipment={name:0 for name in outer},clear=inner+other))
    clearance_parts(groups)
    return dict(spec,skirts=list(dict.fromkeys(pieces)),clearance_pairs=groups)


def rear_room(depth, boundary, gain, width):
    """옷에 가까운 가닥을 더 밀어내며 같은 단면의 깊이 순서와 간격을 지킨다."""
    depth,boundary,gain=np.broadcast_arrays(depth,boundary,gain)
    if (not np.isfinite(width) or width<=0. or
            not all(np.isfinite(x).all() for x in (depth,boundary,gain)) or
            np.any((gain<0.) | (gain>=1.))):
        raise ValueError("뒤쪽 깊이와 경계, 0 이상 1 미만의 작용량과 양의 혼합 폭이 필요합니다.")
    offset=boundary-depth
    return depth+.5*gain*(offset+np.hypot(offset,width))


def share_back(weights, share, lower, upper_bone, lower_bone):
    """가닥의 원래 회전을 남기고 아래쪽일수록 등 지지로 옮긴다. 본을 자르기 전에 적용한다."""
    w=np.asarray(weights)
    if (w.ndim!=2 or not np.issubdtype(w.dtype,np.floating) or
            not np.isfinite(w).all() or np.any(w<0.) or
            not np.allclose(w.sum(axis=1),1.,rtol=1.e-5,atol=1.e-6) or
            upper_bone==lower_bone or not all(isinstance(k,(int,np.integer)) and 0<=k<w.shape[1]
                                               for k in (upper_bone,lower_bone))):
        raise ValueError("정규화된 원래 가중치와 서로 다른 두 등 지지 본이 필요합니다.")
    share,lower=(np.broadcast_to(k,(len(w),)) for k in (share,lower))
    if any(not np.isfinite(k).all() or np.any((k<0.) | (k>1.)) for k in (share,lower)):
        raise ValueError("지지 비율은 정점마다 0부터 1까지입니다.")
    result=w.copy()
    result*=1.-share[:,None]
    result[:,upper_bone]+=share*(1.-lower)
    result[:,lower_bone]+=share*lower
    return result


def elbow_sweep(upper, fore, relative):
    """가슴에서 본 팔꿈치의 후방 이동을 위팔 길이로 나눈다."""
    v=np.asarray(fore,float)-np.asarray(upper,float)
    length=np.linalg.norm(v)
    if not np.isfinite(length) or length<1.e-6 or not np.isfinite(relative).all():
        raise ValueError("위팔의 길이와 회전축이 필요합니다.")
    return float(((np.asarray(relative)@v)[1]-v[1])/length)


def swept_offsets(points, upper, fore, scale):
    """해당 어깨 뒤의 가닥만 열며 정수리와 반대쪽, 밑단은 고정한다."""
    upper=np.asarray(upper)
    size=np.linalg.norm(np.asarray(fore)-upper)
    if not np.isfinite(scale) or not 0.<scale<=1. or size<1.e-6 or abs(upper[0])<1.e-6:
        raise ValueError("위팔의 길이와 뒤로 보낼 가닥 폭을 확인하세요.")
    x,y,z=np.asarray(points).T
    u=(upper[2]-z)/size
    strength=_smooth(x/upper[0],.38,1.)*_smooth(y,upper[1],upper[1]+.28*size)
    strength*=_smooth(u,-.38,.33)*_smooth(u,1.84,.83)
    offset=np.zeros_like(points,dtype=float)
    offset[:,1]=scale*size*strength
    return offset


def add_sweep(ctx,solver,parts,setting):
    """기존 가닥과 바람 키를 보존한다. 새 옷감 키를 다른 표정 슬롯에 덮지 않는다."""
    from .locomotion import point_array
    names=setting["parts"]
    if (not isinstance(names,list) or not names or len(names)!=len(set(names))
            or not 0.<=setting["start"]<setting["full"]<=2.):
        raise ValueError("긴 가닥과 팔의 후방 이동 구간을 확인하세요.")
    for title in names:
        ob=ctx.objects[title]
        keys=ob.data.shape_keys
        if keys and (keys in parts or keys.get("DrapeAdded")):
            raise ValueError(title+"의 원단과 머리 설정이 중복됩니다.")
        p=point_array(ob)
        inv=np.asarray(ob.matrix_world.inverted())
        added=False
        for side in ("l","r"):
            delta=swept_offsets(p,solver.head("upperarm_"+side),
                                solver.head("lowerarm_"+side),setting["depth"])
            if np.max(delta[:,1])<.0001:
                continue
            if not keys:
                ob.shape_key_add(name="Basis",from_mix=False)
                keys=ob.data.shape_keys
                keys.name="Back."+title
            name="BackSweep_"+side.upper()
            if keys.key_blocks.get(name):
                raise ValueError(title+"에 같은 이름의 가닥 키가 있습니다.")
            block=ob.shape_key_add(name=name,from_mix=False)
            q=(p+delta)@inv[:3,:3].T+inv[:3,3]
            block.data.foreach_set("co",np.ascontiguousarray(q,"f4").ravel())
            block.value=0.
            added=True
        if not added:
            raise ValueError(title+"의 위치가 어깨 뒤와 맞지 않습니다.")
        keys["DrapeAdded"]=True
        parts.append(keys)


def plait_angles(root, elbow, wrist, sign, options):
    """가슴에 대한 묶음점·팔꿈치·손목 변위(상완 길이 단위)로 긴 머리의 방향을 정한다."""
    if sign not in (-1,1):
        raise ValueError("긴 머리의 방향은 좌우 부호로 지정하세요.")
    offsets=np.asarray((root,elbow,wrist),dtype=float)
    if offsets.shape!=(3,3) or not np.isfinite(offsets).all():
        raise ValueError("가슴 기준의 묶음점과 팔 위치를 확인하세요.")
    root,elbow,wrist=offsets
    ahead=max(0.,-root[1])
    reach=max(0.,.82*elbow[1]+.18*wrist[1])
    start=min(1.,np.linalg.norm(root)*2.+np.linalg.norm(elbow)*.95)
    angle=np.arctan(ahead*options.get("yaw",.89)+reach*options.get("back",.68)+.085*start)
    roll=np.arctan(root[0]*options.get("side",.37)
                   -sign*(options.get("wide",.24)*(ahead+.4*reach)+.061*start))
    return float(angle),float(roll)


def gravity_level(drop,start,full):
    """기준 부착물에서 본 머리 끝의 하강 거리로 옆가닥의 복귀를 부드럽게 연결한다."""
    if not np.isfinite((drop,start,full)).all() or not 0.<=start<full:
        raise ValueError("머리카락과 등·어깨 장치의 하강 구간을 지정하세요.")
    t=min(1.,max(0.,(drop-start)/(full-start)))
    return t*t*(3.-2.*t)


def _placed(solver,bone):
    if not bone.parent:
        return bone.head_local.copy()
    return _placed(solver,bone.parent)+solver.world(bone.parent)@(bone.head_local-bone.parent.head_local)


def clearance_turn(solver,items):
    """머리 끝을 날개와 장식의 움직이는 축에서 따로 검사해 필요한 만큼만 든다."""
    from mathutils import Vector,Quaternion
    from math import radians
    for key,config in items.items():
        active=solver.bones[key]
        target=Vector(config["tip_m"])
        if target.length<.001 or not config["mounts"]:
            raise ValueError("머리 끝의 위치와 상대 장치 목록을 확인하세요.")
        rest=active.head_local+target
        delta=solver.world(active)
        now=_placed(solver,active)+delta@target
        top=0.
        for name,start,stop,scale in config["mounts"]:
            if name==key or not 0.<scale<=4.:
                raise ValueError("머리와 따로 움직이는 장치의 회전 분담을 확인하세요.")
            ref=solver.bones[name]
            relative=solver.world(ref).inverted()@(now-_placed(solver,ref))+ref.head_local
            top=max(top,gravity_level(rest.z-relative.z,start,stop)*scale)
        x,y=config["angles"]
        tilt=Quaternion((1.,0.,0.),radians(x*top))
        swing=Quaternion((0.,1.,0.),radians(y*top))
        solver.set(key,delta@tilt@swing)


def trail(solver, options):
    """머리에 고정한 뿌리의 위치와 마디 길이는 보존하고 아래쪽의 기울기를 되돌린다."""
    from mathutils import Quaternion
    chains=options["chains"]
    follow=options.get("follow",.20)
    recover=options.get("recover",.68)
    if not 0.<=follow<=1. or not 0.<=recover<=1. or not chains or set(chains)-{"l","r"}:
        raise ValueError("긴 머리의 좌우 본·추종량·복귀량을 확인하세요.")
    chest=solver.bones["spine_03"]
    orientation=solver.world(chest)
    origin=_placed(solver,chest)
    for side,names in chains.items():
        if not isinstance(names,list) or len(names)<3 or len(set(names))!=len(names):
            raise ValueError("옆머리는 뿌리부터 세 마디 이상 이어서 등록하세요.")
        bones=[solver.bones[n] for n in names]
        if bones[0].parent!=solver.bones["head"] or any(b.parent!=a for a,b in zip(bones,bones[1:])):
            raise ValueError("머리에서 시작하는 본의 연결 순서를 확인하세요.")
        arm=solver.bones["upperarm_"+side]
        elbow=solver.bones["lowerarm_"+side]
        span=(arm.head_local-elbow.head_local).length
        if span<.0001:
            raise ValueError("상완 길이가 너무 짧습니다.")
        def movement(b):
            return (orientation.inverted()@(_placed(solver,b)-origin)+chest.head_local-b.head_local)/span
        pitch,roll=plait_angles(movement(bones[0]),movement(elbow),movement(solver.bones["hand_"+side]),
                                1 if side=="l" else -1,options)
        sway=[Quaternion().slerp(solver.world(b.parent).inverted()@solver.world(b),follow) for b in bones]
        target=Quaternion((1.,0.,0.),pitch)@Quaternion((0.,1.,0.),roll)
        for i,(n,lag) in enumerate(zip(names,sway,strict=True)):
            if i in (len(names)//2,len(names)//2+1):
                weight=.51 if i==len(names)//2 else .49
                target=Quaternion((1.,0.,0.),-weight*pitch*recover)@target
            target=target@lag
            solver.set(n,orientation@target)


def panels(points, center, length, spec):
    """골반 기준 단면으로 바꾸고, 앞 중심과 양옆의 기울기를 분리한다."""
    p = (points - np.asarray(center)) / length
    x, y, z = p.T
    depth = -y
    reach = np.hypot(x,y)
    forward = depth/np.maximum(.01,reach)
    crease = spec.get("crease",.188)
    hinge = spec.get("hinge",.179)
    tilt = spec.get("tilt",62.)
    fabric = _smooth(z,crease+.034,crease-.107)
    drape = _smooth(forward,-.084,.757)
    across = _smooth(x,-.195,.195)
    def turn(side, value, name):
        # 허리는 고정하고 아래로 갈수록 허벅지의 기울기를 따라간다.
        sidefade = np.where(side>0,across,1.-across) if side else np.ones_like(y)
        bend = np.radians(value)*drape*fabric*sidefade
        u = hinge*(.72+.28*np.maximum(0.,forward))
        a = np.cos(bend)
        b = np.sin(bend)
        front = u+(depth-u)*a-(z-crease)*b
        raised = crease+(depth-u)*b+(z-crease)*a
        if name=="SeatDrape" and "lap_fold" in spec:
            # 양쪽 넓적다리 위의 지점은 두고 그 사이의 앞 주름만 내려뜨린다.
            hem=_smooth(z,-.046,-.184)
            raised-=spec["lap_fold"]*np.exp(-np.square(x/.077))*hem*drape
            # 좌판 쪽 끝단은 눌린 뒤 골반 뒤쪽에 완만하게 쌓인다.
            raised+=spec.get("back_fold",.043)*_smooth(-forward,.075,.84)*hem
        # 무릎을 지난 자락은 끝으로 갈수록 다시 아래로 늘어진다.
        t = _smooth(front,.49,.662)
        dz = np.maximum(0.,front-.49)
        front -= .21*t*dz
        raised -= .54*t*dz
        outside = x*(1.+b*.145*(1.-np.maximum(0.,forward)**4))
        delta = np.stack((outside-x,depth-front,raised-z),axis=1)
        return name,delta*length
    strain = _smooth(forward,.03,.62)*fabric*_smooth(z,-.39,-.11)
    brace = np.column_stack((.12*x,-.008*np.ones_like(z),np.full_like(x,.088)))
    def reach_side(side):
        # 한쪽 무릎을 옆으로 들면 앞판만 올라가도 바깥 주름의 속면이 허벅지에 닿는다.
        at_side=_smooth(side*x,.022,.232)*_smooth(forward,-.38,.61)
        gain=fabric*at_side*spec.get("balance",1.)
        shift=np.column_stack((np.full_like(x,.081*side),np.full_like(x,-.048),np.full_like(x,.078)))
        return length*gain[:,None]*shift
    return [("LeanDrape",length*strain[:,None]*brace*spec.get("rise_support",1.)),turn(0,tilt,"SeatDrape"),
            ("Balance_L",reach_side(1)),("Balance_R",reach_side(-1)),
            turn(1,spec.get("knee",33.),"Advance_L"),
            turn(-1,spec.get("knee",33.),"Advance_R")]


def relief(points,center,length,spec,*,outer):
    """비대칭 보행에서 주름의 바깥과 뒷면을 확보하고 위에 겹친 겉옷도 함께 연다."""
    x,y,z=((points-np.asarray(center))/length).T
    c=spec["relief"]
    radial=-y/np.maximum(.02,np.hypot(x,y))
    front=_smooth(radial,-.16,.68)
    side=_smooth(x,-.16,.16)
    edge=(1.-_smooth(z,.01,.405)) if outer else (1.-_smooth(z,-.055,.164))
    halves=[]
    for sign,s in ((1,"L"),(-1,"R")):
        a=(side if sign>0 else 1.-side)*edge
        if outer:
            # 기립을 시작할 때 안쪽 상의가 먼저 앞으로 접혀도 지퍼가 다리에 박히지 않게 한다.
            forward=a*front
            d=np.column_stack((x*a*.225,-.103*forward,.182*forward))
            halves.append(("Overcoat_"+s,length*d*c.get("coat",1.)))
        elif c.get("wind",1.)>0.:
            # 한쪽 다리만 전진하면 주름을 옆으로 여는 동시에 무릎 쪽 면을 앞으로 보낸다.
            d=np.column_stack((.142*x,-.071*front,.057*front))
            halves.append(("Room_"+s,length*(d*a[:,None])*c.get("wind",1.)))
        if not outer:
            d=np.column_stack((.127*x,.158*_smooth(-radial,-.32,.68),.009*(1.-front)))
            halves.append(("Rear_"+s,length*d*a[:,None]*c.get("rear",1.)))
        # T스텝에서는 무릎의 전진보다 옆 벌림이 크다. 골반 기준 가로 변위로 바깥 주름을 민다.
        near_side=edge*_smooth(sign*x,.015,.212)
        motion=np.column_stack((np.full_like(x,sign*.095),-.028*front,.016*front))
        halves.append(("Flare_"+s,length*near_side[:,None]*motion*c.get("flare",1.)*(.66 if outer else 1.)))
    if not outer:
        t=(1.-front)*(1.-_smooth(z,.034,.191))
        d=np.column_stack((.035*x*t,.041*t,.012*t))
        halves.append(("SeatBack",length*d*c.get("seatback",1.)))
    return halves


def shoulder_panels(points,solver,amount):
    """팔을 앞으로 들어 올릴 때 진동선의 위팔 앞쪽에 작은 여유를 낸다."""
    result=[]
    for side,sign in (("l",1.),("r",-1.)):
        root=np.asarray(solver.head("upperarm_"+side))
        size=np.linalg.norm(np.asarray(solver.head("lowerarm_"+side))-root)
        center=root+np.array([.018*sign,-.264,.144])*size
        radius=np.linalg.norm((points-center)/(size*np.array([.39,.46,.51])),axis=1)
        along=1.-_smooth(radius,.12,1.)
        d=amount*size*np.array([sign*.062,-.057,.009])
        result.append(("Armhole_"+side.upper(),along[:,None]*d))
    return result


def separate_keys(existing,allow,new_names):
    """수동 가동 키와 동작별 원단 보정을 한 슬롯에서 중복 제어하지 않는다."""
    original=set(existing)
    valid=set(allow)
    if not original<=valid or original.intersection(new_names):
        raise ValueError("먼저 만든 원단 키와 새 동작 키가 겹치거나 수동 등록이 빠졌습니다.")
    return sorted(original)


def attach(ctx, solver, spec):
    from .locomotion import point_array

    shapes = []
    skirts=spec.get("skirts",[])
    coat=spec.get("outer",[])
    if (coat and not spec.get("relief")) or set(skirts)&set(coat):
        raise ValueError("겉옷 보정 그룹과 허리 아래의 주름은 구분해 지정하세요.")
    shoulders=spec.get("armhole_parts",[])
    mounts={}
    if spec.get("sash"):
        from .sash import mount
        mounts=mount(ctx,solver,spec["sash"])
    if spec.get("shoulder_fit"):
        from .shoulder_ease import mount as shoulder_fit
        for key,deltas in shoulder_fit(ctx,solver,spec["shoulder_fit"]).items():
            mounts.setdefault(key,{}).update(deltas)
    for title in dict.fromkeys([*skirts,*coat,*shoulders,*mounts]):
        obj = ctx.objects[title]
        prior=obj.data.shape_keys
        manual=[b.name for b in list(prior.key_blocks)[1:]] if prior else []
        if prior and prior.animation_data and prior.animation_data.action:
            raise ValueError(title+"에는 활성 동작이 있습니다. 별도로 대응하세요.")
        p = point_array(obj)
        inv = np.asarray(obj.matrix_world.inverted())
        samples=panels(p,solver.home,solver.length,spec) if title in skirts else []
        if title in mounts:
            samples+=list(mounts[title].items())
        if spec.get("sash") and title in skirts:
            from .sash import fold
            fold(p-np.asarray(solver.home),spec["sash"],title,samples)
        if spec.get("relief") and (title in skirts or title in coat):
            samples+=relief(p,solver.home,solver.length,spec,outer=title in coat)
        if title in coat and spec.get("coat_room"):
            from .overcoat import panels as overcoat_panels
            samples+=overcoat_panels(p,solver.home,solver.length,spec["coat_room"])
        if title in shoulders:
            samples+=shoulder_panels(p,solver,spec.get("armhole",1.))
        used = [(key,dp) for key,dp in samples if np.max(np.linalg.norm(dp,axis=1))>.0001]
        if not used:
            continue
        separate_keys(manual,spec.get("manual_cloth",[]),[label for label,_ in used])
        if not prior:
            obj.shape_key_add(name="Basis",from_mix=False)
        for key,dp in used:
            block = obj.shape_key_add(name=key,from_mix=False)
            q = (p+dp)@inv[:3,:3].T + inv[:3,3]
            block.data.foreach_set("co",np.ascontiguousarray(q,"f4").ravel())
            block.value = 0.
        keys = obj.data.shape_keys
        keys.name = "Cloth."+title
        if manual:
            keys["KeptClothKeys"]="\n".join(manual)
        obj["하단 보정"] = "무릎 방향과 착석 높이에 맞춘 앞자락. 동적 천 시뮬레이션은 별도."
        if title in spec.get("shoulder_fit",{}).get("layers",[]):
            obj["어깨 보정"]="앞으로 드는 팔과 쇄골의 움직임에 따라 국소 여유를 준다."
        if title in skirts and "seated_follow" in spec:
            solver.seat_layers[keys.name]=obj
        shapes.append(keys)
    if spec.get("back_sweep"):
        add_sweep(ctx,solver,shapes,spec["back_sweep"])
    return shapes


def bake(clip, name, keys, frames, hip_angles, spec, lateral=None, solver=None):
    from .locomotion import _bag,_channel,_store

    amount = np.maximum(0.,hip_angles)
    if name == "SitStand":
        lift = np.clip(np.max(amount,axis=1)/spec.get("seated",82.),0.,1.)
        from .strides import gesture
        lean = np.array([gesture(name,i).lean for i in range(len(frames))])
        gain = {"SeatDrape":lift, "LeanDrape":lift*_smooth(lean,7.,28.)}
    else:
        regular = np.clip((amount-10.)/54.,0.,1.)**1.13
        gain = {"Advance_L":regular[:,0],"Advance_R":regular[:,1]}
    if name=="Yoga":
        from .yoga import blend, posture
        events=[posture(i)for i in range(len(frames))]
        for k,stance in (("Balance_L","balance_r"),("Balance_R","balance_l")):
            gain[k]=np.asarray([blend(t) if pos.key==stance else 0. for pos,t in events])
    if spec.get("relief"):
        c=spec["relief"]
        for i,side in enumerate(("L","R")):
            a=hip_angles[:,i]
            if lateral is None or lateral.shape!=hip_angles.shape:
                raise ValueError("좌우 허벅지 벌림 표본을 확인하세요.")
            gain["Flare_"+side]=_smooth(lateral[:,i],.025,c.get("side_at",.247))
            gain["Overcoat_"+side]=_smooth(a,1.,c.get("coat_at",68.))
            gain["Room_"+side]=_smooth(a,1.,c.get("wind_at",47.)) if name!="SitStand"else np.zeros(len(frames))
            gain["Rear_"+side]=_smooth(-a,1.,c.get("rear_at",29.))
        gain["SeatBack"]=_smooth(amount.min(axis=1),21.,67.)
    if spec.get("sash"):
        from .sash import drivers as sash_drivers
        from .strides import gesture
        gain.update(sash_drivers([gesture(name,i)for i in range(len(frames))],gain,spec["sash"]))
        if "sleeve_yield" in spec["sash"]:
            from .sash import sleeve_drivers
            gain.update(sleeve_drivers(solver.rig,clip,spec["sash"]["sleeve_yield"]))
    if spec.get("shoulder_fit"):
        from .shoulder_ease import drivers as shoulder_drivers
        gain.update(shoulder_drivers(solver.rig,clip,spec["shoulder_fit"]))
    if spec.get("coat_room"):
        from .strides import gesture
        from .overcoat import drivers
        gain.update(drivers([gesture(name,i)for i in range(len(frames))],gain))
    if spec.get("armhole_parts"):
        from .strides import gesture
        poses=[gesture(name,i) for i in range(len(frames))]
        for i,side in enumerate(("L","R")):
            drive=np.asarray([v.arms[i].forward for v in poses])
            gain["Armhole_"+side]=_smooth(drive,33.,70.)
    if spec.get("back_sweep"):
        st=spec["back_sweep"]
        sweep=np.asarray(solver.elbows)
        if sweep.shape!=hip_angles.shape:
            raise ValueError("머리와 팔의 프레임 수가 다릅니다.")
        for index,side in enumerate(("L","R")):
            gain["BackSweep_"+side]=_smooth(sweep[:,index],st["start"],st["full"])
    for mesh in keys:
        use=gain
        if name=="SitStand" and "seated_follow" in spec and mesh.name in solver.seat_layers:
            from .drape_transfer import apply
            use=dict(gain)
            use.update(apply(solver,mesh,gain,spec) or {})
        take = [(b,use.get(b.name,np.zeros(len(frames)))) for b in list(mesh.key_blocks)[1:]]
        if mesh.get("KeptClothKeys"):
            manual=mesh["KeptClothKeys"].splitlines()
            take=[(b,v) for b,v in take if b.name not in manual]
        if mesh.get("DrapeAdded"):
            take=[(b,v) for b,v in take if b.name in ("BackSweep_L","BackSweep_R")]
        if not take:
            continue
        slot, bag = _bag(clip,"KEY",mesh.name)
        for block,values in take:
            _channel(bag,block.path_from_id("value"),0,frames,values)
        _store(mesh,clip,slot)
