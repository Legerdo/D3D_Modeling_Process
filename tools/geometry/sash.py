"""허리의 고리·단단한 메달·겹친 옷자락을 분리해 접는다. 계산은 골반 중심, 미터 단위다."""
import json
import numpy as np
from .posture_cloth import _smooth,clearance_parts


def rings(spec,points,belt):
    """열린 고리마다 시작 마개 중앙 하나를 허리띠에 같은 번호로 고정한다."""
    rows,steps,span=spec["rows"],spec["steps"],spec["span"]
    if (not all(type(v)==int for v in (rows,steps,span)) or not 2<=span<rows or steps<3
            or not isinstance(spec["pins"],list) or len(spec["pins"])<2):
        raise ValueError("고리 길이, 둘레 표본과 이행 구간을 확인하세요.")
    occupied=set()
    for start,target in spec["pins"]:
        end=start+rows*steps+2*(steps+1)
        if (type(start)!=int or type(target)!=int or not 0<=start<end<=len(points)
                or not 0<=target<len(belt) or occupied.intersection(range(start,end))):
            raise ValueError("허리띠의 봉제점과 서로 분리된 고리의 정점 범위를 확인하세요.")
        occupied.update(range(start,end))
        ix=np.arange(start,end)
        first=points[start:start+steps]
        center=start+(rows+1)*steps
        if (np.max(abs(points[center]-first.mean(0)))>1.e-6 or
                np.max(abs(points[center-steps:center]-first))>1.e-6):
            raise ValueError("고리의 첫 단면과 마개의 원래 번호가 다릅니다.")
        row=np.r_[np.arange(rows*steps)//steps,np.zeros(steps+1),np.full(steps+1,rows-1)]
        yield ix,_smooth(row,span,0.)[:,None],center,target


def fit_ribbon(points,belt,spec):
    """두 고리와 이웃한 깃을 누르는 천 끝만 재단한다. 금속의 위치와 크기는 고정한다."""
    p=np.asarray(points,float)
    b=np.asarray(belt,float)
    mid=np.asarray(spec["pivot_m"])
    if (p.ndim!=2 or p.shape[1]!=3 or b.ndim!=2 or b.shape[1]!=3 or mid.shape!=(3,)
            or not all(np.isfinite(a).all()for a in (p,b,mid))):
        raise ValueError("리본과 허리띠의 좌표를 확인하세요.")
    x,_,z=(p-mid).T
    tip=spec["tip"]
    side=spec["side"]
    if side not in (-1,1) or len(tip)!=5 or not (0<tip[0]<tip[1] and tip[2]>tip[3] and 0<tip[4]<.02):
        raise ValueError("리본 끝의 범위와 복귀 깊이를 확인하세요.")
    out=p.copy()
    out[:,2]+=tip[4]*_smooth(x*side,*tip[:2])*_smooth(z,*tip[2:4])
    for ix,fraction,base,target in rings(spec,p,b):
        out[ix]=p[ix]+fraction*(b[target]-p[base])
    return out


def prepare(spec):
    c=spec["sash"]
    band,bow,token,tie,shirt=[c[n]for n in ("band","bow","token","tie","shirt")]
    skirts=spec["skirts"]
    if not spec.get("relief") or not skirts or set(c["loft"])!=set(skirts):
        raise ValueError("허리와 함께 접을 주름 전부의 눌림 정도를 지정하세요.")
    if "sleeve_yield" in c and c["sleeve_yield"]["part"] not in skirts:
        raise ValueError("소매에 닿는 깃을 치마 겹 검사에 등록하세요.")
    groups=[*spec.get("clearance_pairs",[])]
    def add(parts,other):
        groups.append(dict(equipment=dict.fromkeys(parts,0),clear=other,native=True))
    add([bow,token],[spec["skin"],shirt,tie,*skirts])
    add([band],[spec["skin"],tie,token,*[key for key in skirts if key!=c["inner"]]])
    add([*c["guards"],tie],list(skirts))
    add([shirt],[spec["skin"]])
    clearance_parts(groups)
    pairs=[[target,start+(c["rings"]["rows"]+1)*c["rings"]["steps"]]for start,target in c["rings"]["pins"]]
    stitches=[*spec.get("stitches",[]),dict(anchor=band,piece=bow,pairs=pairs)]
    return dict(spec,clearance_pairs=groups,stitches=stitches)


def belt_motion(p):
    x,y,z=p.T
    f=_smooth(-y,.005,.091)*_smooth(z,.20,.11)
    lift=np.column_stack((np.sign(x)*_smooth(abs(x),.032,.085)*.004,-.0132*np.ones_like(x),.026*np.ones_like(x)))
    return {"SashLift":lift*f[:,None],"SashLean":np.array([0.,-.0036,.005])*f[:,None]}


def shift(p,mode,soft):
    x,_,z=p.T
    dx,dy,dz,close,narrow=mode
    delta=np.broadcast_to(np.array([dx,-dy,dz],float)/1000.,p.shape).copy()
    if soft:
        gap=np.maximum(0.,np.maximum(.115-z,z-.129))
        delta[:,2]+=gap*np.sign(.124-z)*close
        delta[:,0]-=(x+.054)*narrow
    return delta


def mount(ctx,solver,c):
    """금속은 단단하게 두고, 고리의 시작점을 허리띠에 꿰맨다."""
    from .flexion import _mesh
    from .garment_binding import set_weights
    from .face_volume import _changed
    rig=ctx.rig
    labels=[b.name for b in rig.data.bones if b.use_deform]
    mid=np.asarray(solver.home)
    items={}
    for key in ("band","bow","token","tie","shirt"):
        obj=ctx.objects[c[key]]
        if obj.data.shape_keys or not np.allclose(np.asarray(obj.matrix_world),np.eye(4),atol=1.e-6):
            raise ValueError("허리 장식은 공통 원점에서 기존 변형과 분리해 준비하세요.")
        _,p,w,_=_mesh(rig,obj,labels)
        items[key]=(obj,p,w)
    band,b,bw=items["band"]
    band_keys=belt_motion(b-mid)
    fitting=dict(c["rings"],side=c["side"],pivot_m=mid.tolist())
    clips={band.name:band_keys}
    for role in ("bow","token"):
        obj,p,original=items[role]
        soft=role=="bow"
        w=np.zeros_like(original)
        w[:,labels.index("pelvis")]=1.
        offsets={name:shift(p-mid,drive,soft)for name,drive in zip(
            ("SashMotion","SashSeat","SashLean"),c["modes"],strict=True)}
        if soft:
            sewn=fit_ribbon(p,b,fitting)
            _changed(obj,sewn-p)
            obj["SashFit"]=json.dumps(dict(band=band.name,shape=fitting),separators=(",",":"))
            offsets["SashLift"]=np.zeros_like(p)
            for ix,fraction,_,target in rings(fitting,p,b):
                w[ix]+=fraction*(bw[target]-w[ix])
                for name,delta in offsets.items():
                    delta[ix]*=1.-fraction
                    if name in band_keys:
                        delta[ix]+=fraction*band_keys[name][target]
        set_weights(obj,labels,original,w)
        clips[obj.name]=offsets
    tie,p,_=items["tie"]
    tip=_smooth((p-mid)[:,2],*c["free_end"][:2])
    clips[tie.name]={"SashLift":np.asarray(c["free_end"][2:])*tip[:,None]}
    shirt,p,_=items["shirt"]
    x,y,h=(p-mid).T
    guard=_smooth(abs(x),.064,.102)*_smooth(abs(x),.161,.120)
    guard*=_smooth(h,.264,.296)*_smooth(h,.369,.328)*_smooth(abs(y-.008),.082,.047)
    clips[shirt.name]={"Underarm_"+key:np.array([0.,0.,-c["drop_m"]])*(guard*(sign*x>0.))[:,None]
                       for key,sign in (("L",1.),("R",-1.))}
    # 리본과 함께 움직여도 금속은 찌그러지지 않도록 모든 정점을 하나의 강체로 확인한다.
    medal,pts,_=items["token"]
    hardware=json.loads(rig.get("HardwareWatch","{}"))
    hardware[medal.name]=[len(pts)]
    rig["HardwareWatch"]=json.dumps(hardware,ensure_ascii=False)
    return clips


def fold(p,c,name,shapes):
    """다리 장식이 있는 쪽에만 여유를 내고, 허리띠 쪽에서 세워지는 앞판은 낮춘다."""
    x,y,z=p.T
    wing=_smooth(c["side"]*x,.085,.163)*_smooth(z,.103,.006)*_smooth(y,.087,.016)
    skirt=_smooth(-y,.060,.135)*_smooth(abs(x),.168,.066)*_smooth(z,.108,.071)
    bridge=_smooth(c["side"]*x,.089,.056)
    for label,delta in shapes:
        if label=="SeatDrape":
            delta[:,2]-=skirt*(.26+.74*bridge)*c["pressure"][0]
        if label=="LeanDrape":
            delta[:,2]-=skirt*((.26+.74*bridge)*c["pressure"][1]+(.23+.77*bridge)*c["loft"][name])
    contact=c.get("sleeve_yield")
    if contact and name==contact["part"]:
        for k,s in (("L",1),("R",-1)):
            offset=cuff_tip(p,s,contact)
            if np.max(abs(offset))<=.0001:
                raise ValueError("손목이 지나는 쪽에 접힐 정점이 없습니다. "+k)
            shapes.append(("Cuff_"+k,offset))
    shapes.append(("PouchClear",np.asarray(c["pouch_shift"])*wing[:,None]))


def drivers(poses,gain,c):
    def get(name):
        return gain.get(name,np.zeros(len(poses)))
    side="R" if c["side"]<0 else "L"
    seat=get("SeatDrape")
    lean=get("LeanDrape")
    guard=np.maximum.reduce([
        _smooth(get("Advance_"+side),.12,.79),
        .81*_smooth(get("Room_"+side),.30,.93),
        _smooth(seat,.08,.81),
        .88*_smooth(get("Flare_"+side),.18,.83)])
    posture=np.array([[g.lean,abs(g.counter),abs(g.roll)]for g in poses])
    ready=np.maximum.reduce([get("Room_L"),get("Room_R"),_smooth(seat,0.,.44),
        _smooth(abs(posture[:,0]),1.5,14.),_smooth(posture[:,1],2.,15.),_smooth(posture[:,2],.75,4.)])
    fold=_smooth(np.maximum(get("Advance_L"),get("Advance_R")),.125,.68)
    rise=_smooth(np.maximum.reduce([fold*.64,seat,lean]),0.,.92)
    active=dict(SashLift=rise,SashMotion=ready,SashSeat=seat,SashLean=lean,PouchClear=guard)
    for i,k in enumerate(("L","R")):
        front=np.asarray([p.arms[i].forward for p in poses])
        shift=np.asarray([p.arms[i].spread for p in poses])
        active["Underarm_"+k]=(3.5*_smooth(front,5.,20.)+10.*_smooth(shift,5.,25.))/13.5
    return active


def cuff_tip(points,side,c):
    """손목이 지나갈 때 탄성이 있는 옆깃 끝만 안으로 휜다."""
    start,end=np.asarray(c["start_m"]),np.asarray(c["end_m"])
    depth=c["press_m"]
    if (start.shape!=(3,) or end.shape!=(3,) or side not in (-1,1)
            or not np.isfinite([start,end]).all() or np.any(end<=start) or start[0]<=0.
            or not 0.<depth<.5*(end[0]-start[0])):
        raise ValueError("옆깃은 같은 쪽에서 폭이 뒤집히지 않는 범위 안으로 접으세요.")
    w=_smooth(points*[side,1.,1.],start,end).prod(axis=1)
    return w[:,None]*np.array([-side*depth,0.,0.])


def cuff_pressure(points,rest,side,c):
    """기본 자세와 먼 손목은 그대로 두고, 접근한 쪽의 국소 이동량을 읽는다."""
    near=np.asarray(c["probe_m"])
    edge,inner=c["distance_m"]
    if (near.shape!=(3,) or not np.isfinite(near).all() or near[0]<=0 or side not in (-1,1)
            or not 0.<inner<edge or not 0.<c["travel_m"]<edge):
        raise ValueError("깃 끝의 위치, 손목 이동과 닿는 범위를 확인하세요.")
    distance=np.linalg.norm(points-near*[side,1.,1.],axis=1)
    travel=np.linalg.norm(points-rest,axis=1)
    return _smooth(travel,0.,c["travel_m"])*_smooth(distance,edge,inner)


def sleeve_drivers(rig,clip,c):
    from .garment_binding import arm_transforms
    portion=c["wrist"]
    if not 0.<portion<=1.:
        raise ValueError("팔꿈치와 손목 사이에 소매를 대표하는 점을 잡으세요.")
    bones=rig.data.bones
    origin=np.asarray(bones["pelvis"].head_local)
    motion=arm_transforms(rig,clip,["pelvis","lowerarm_l","lowerarm_r"])
    output={}
    for i,(k,s) in enumerate((("l",1),("r",-1)),1):
        hand=np.asarray(bones["hand_"+k].head_local)
        elbow=np.asarray(bones["lowerarm_"+k].head_local)
        point=portion*hand+(1.-portion)*elbow
        # 팔이 제자리여도 몸이 비틀리면 손목이 깃에 가까워진다. 골반 좌표계로 돌려서 비교한다.
        world=motion[:,i]@np.r_[point,1.]
        local=np.linalg.solve(motion[:,0,:,:3],(world-motion[:,0,:,3])[...,None])[...,0]-origin
        output["Cuff_"+k.upper()]=cuff_pressure(local,point-origin,s,c)
    return output


def greet(rig,objects,active,c):
    """일반 동작과 같은 식을 인사 원본에도 적용한다. 원래 본과 표정 곡선은 보존한다."""
    from .locomotion import _bag,_channel
    keys=objects[c["part"]].data.shape_keys
    if not active or not keys or not keys.animation_data or keys.animation_data.action:
        raise ValueError("인사용 옆깃 키와 활성 동작을 확인하세요.")
    start,end=map(int,active.frame_range)
    frames=np.arange(start,end+1)
    slot,bag=_bag(active,"KEY",keys.name)
    for name,wave in sleeve_drivers(rig,active,c).items():
        _channel(bag,keys.key_blocks[name].path_from_id("value"),0,frames,wave)
    keys.animation_data.action=active
    keys.animation_data.action_slot=slot
