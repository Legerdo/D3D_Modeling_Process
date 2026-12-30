"""관절 단독 시험을 보완하는 정지·전환 자세. 24 fps, 인물의 좌우와 미터 좌표를 쓴다."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Position:
    key: str
    title: str
    angle: int
    duration: int


# 각 구간은 준비 자세에서 출발해 잠시 멈추고 원자세로 돌아온다.
PROGRAM = (
    Position("bow","목 숙이기",90,32), Position("extend","목 젖히기",-90,32),
    Position("tilt_l","목 왼쪽 기울임",0,32), Position("tilt_r","목 오른쪽 기울임",0,32),
    Position("look_l","목 왼쪽 회전",0,32), Position("look_r","목 오른쪽 회전",0,32),
    Position("focus","정면 응시 유지",0,96),
    Position("palms","팔 벌려 손바닥 뒤집기",0,76),
    Position("elbows","팔꿈치와 손목 굽히기",40,40),
    Position("side_l","왼쪽 옆구리 늘이기",0,40),Position("side_r","오른쪽 옆구리 늘이기",0,40),
    Position("twist_l","몸통 왼쪽 비틀기",30,40), Position("twist_r","몸통 오른쪽 비틀기",-30,40),
    Position("chair","의자 자세",75,48),Position("fold","앞으로 접기",90,44),
    Position("warrior_l","왼발 앞 런지와 전사 자세",40,52),Position("warrior_r","오른발 앞 런지와 전사 자세",-40,52),
    Position("balance_l","왼발로 균형 잡기",25,48),Position("balance_r","오른발로 균형 잡기",-25,48),
    Position("toe","뒤꿈치 들어 올리기",90,40),Position("ankle","발끝 들고 돌리기",-30,48),
)
TOTAL=sum(p.duration for p in PROGRAM)


def posture(index):
    if not 0<=index<=TOTAL:
        raise ValueError("요가 구간을 벗어난 프레임")
    for item in PROGRAM:
        if index<=item.duration:
            return item,index/item.duration
        index-=item.duration
    raise ValueError("요가 시간표 오류")


def marks():
    start=0
    for item in PROGRAM:
        yield dict(id=item.key,label=item.title,frame=start+int(item.duration*.5)+1,
                   start=start+1,end=start+item.duration+1,angle=item.angle)
        start+=item.duration


def fade(x):
    x=max(0.,min(1.,x))
    return x*x*(3.-2.*x)


def blend(t,k=.34):
    return fade(t/k)*fade((1.-t)/k)


def focus_path(t, yaw_max, pitch_max):
    """양안이 먼저 정면을 향하고, 시선을 유지하는 구간 안에서만 고개를 움직인다."""
    lock=blend(t,.10)
    path=blend((t-.12)/.76,.26)
    u=(t-.12)/.76
    y=yaw_max*path*math.cos((u-.25)*math.pi*2.)
    p=pitch_max*path*math.sin((u-.085)*math.pi)
    return y,p,lock


def focus_roll(t,lock):
    return 1.8*math.sin(2*math.pi*t)*lock


def eye_angles(iris,target,lock):
    """머리 기준 정면을 향하도록 원래 홍채 방향에서 수평·수직 순서로 돌린다."""
    x,y,z=iris
    radius=math.hypot(x,y)
    if radius<=1.e-8 or abs(target[0])>radius+1.e-6:
        raise ValueError("홍채 수평축으로 도달할 수 없는 응시 방향")
    yaw=math.asin(max(-1.,min(1.,target[0]/radius)))-math.atan2(x,-y)
    after=x*math.sin(yaw)+y*math.cos(yaw)
    pitch=math.atan2(target[2],-target[1])-math.atan2(z,-after)
    return math.degrees(yaw)*lock,math.degrees(pitch)*lock


def focus_demand(iris,sweep,nod):
    """머리의 Rz Rx Ry 역회전에서 구한 두 눈의 전체 동작 요구량을 남긴다."""
    duration=next(p.duration for p in PROGRAM if p.key=="focus")
    for i in range(duration+1):
        t=i/duration
        yaw,pitch,lock=focus_path(t,sweep,nod)
        a,b,c=map(math.radians,(yaw,pitch,focus_roll(t,lock)))
        x=-math.sin(a)
        y=-math.cos(a)*math.cos(b)
        z=math.cos(a)*math.sin(b)
        ray=(x*math.cos(c)-z*math.sin(c),y,x*math.sin(c)+z*math.cos(c))
        for axis in iris:
            yield eye_angles(axis,ray,lock)


def focus_range(iris,limits,sweep,nod):
    """좌우로 돌리며 숙일 때 기울임이 요구하는 회전까지 합쳐 응시 컷만 보정한다."""
    iris=tuple(iris)
    if len(iris)!=2 or min(sweep,nod)<=0.:
        raise ValueError("양쪽 눈의 중립과 정면 응시 범위를 확인하세요.")
    def valid(scale):
        h,v=sweep*scale,nod*scale
        return all(-limits["left"]+.001<=x<=limits["right"]-.001 and
                   -limits["down"]+.001<=y<=limits["up"]-.001
                   for x,y in focus_demand(iris,h,v))
    if valid(1.):
        return sweep,nod
    if not valid(0.):
        raise ValueError("중립 자세에서 정면을 볼 수 없습니다.")
    low,high=0.,1.
    for _ in range(18):
        mid=(low+high)*.5
        if valid(mid):
            low=mid
        else:
            high=mid
    if low==0.:
        raise ValueError("정면 주시 중 움직일 여유가 없습니다.")
    return sweep*low,nod*low


def body(index,*,rear_heel=10.):
    from .strides import Foot, Arm, Gesture

    mode,t=posture(index)
    kind=mode.key
    w=blend(t)
    s=-1 if kind.endswith("_r") else 1
    neutral=(Foot(),Foot())
    palms=(Arm(),Arm())
    if kind=="elbows":
        arms=tuple(Arm(4.*w,62.*w,12.*w,19.*w,6.*w) for _ in (1,-1))
        return Gesture(neutral,arms,energy=.38*w)
    if kind.startswith("side_"):
        arms=tuple(Arm(3.*w,10.*w, (6. if sign==s else 36.)*w,-6.*w) for sign in (1,-1))
        return Gesture(neutral,arms,side=-s*.023*w,rise=-.008*w,roll=4.5*s*w)
    if kind.startswith("twist_"):
        return Gesture(neutral,palms,rise=-.011*w,turn=6.*s*w,counter=17.5*s*w)
    if kind=="chair":
        return Gesture(neutral,(Arm(49.*w,11.*w,2.*w,-6.*w),)*2,
                       advance=-.18*w,rise=-.285*w,lean=19.*w)
    if kind=="fold":
        return Gesture(neutral,(Arm(17.*w,9.*w,5.*w,2.*w),)*2,
                       advance=-.122*w,rise=-.081*w,lean=26.*w)
    if kind.startswith("warrior_"):
        if not 0.<rear_heel<60.:
            raise ValueError("런지 뒤꿈치 각도를 확인하세요.")
        feet=tuple(Foot(.09*w,(.321 if sign==s else -.385)*w,0.,
                        (0. if sign==s else rear_heel)*w, (5. if sign==s else 17.)*w*sign)
                   for sign in (1,-1))
        return Gesture(feet,palms,side=s*.032*w,advance=.065*w,rise=-.179*w,
                       lean=3.5*w,turn=-s*4.*w,counter=-s*14.*w)
    if kind.startswith("balance_"):
        feet=tuple(Foot() if sign==s else Foot(.127*w,.025*w,.307*w,21.*w,-s*19.*w)
                   for sign in (1,-1))
        return Gesture(feet,(Arm(4.*w,12.*w,27.*w,-6.*w),)*2,
                       side=s*.106*w,rise=-.033*w,lean=3.*w,roll=-3.*s*w)
    if kind=="toe":
        return Gesture((Foot(pitch=12.*w,pivot=1.),)*2,(Arm(5.*w,5.*w,31.*w),)*2,
                       advance=.034*w,rise=.041*w)
    if kind=="ankle":
        a=math.sin(math.pi*2.*t)
        return Gesture((Foot(.018*w,.133*w,.102*w,-12.*w,9.*w*a),Foot()),
                       (Arm(3.*w,7.*w,22.*w),)*2,
                       side=-.089*w,rise=-.017*w)
    return Gesture(neutral,palms)

def neck_profile(profile, lateral_deg):
    """목 옆 기울기의 독립 검사축만 비어 있는 인물에 작업자가 정한 좌우 시료를 추가한다."""
    if not isinstance(lateral_deg,(int,float)) or not math.isfinite(lateral_deg) or not 0<lateral_deg<90:
        raise ValueError("목 옆 기울기의 유한한 검사각이 필요합니다.")
    existing=profile["joints"]["neck_01"]["axes"]
    present=[max(abs(x) for x in line["vector"]) for line in existing]
    if any(not s>0. for s in present):
        raise ValueError("기존 목 검사축에 영벡터가 있습니다.")
    if not any(abs(row["vector"][1])/s>.96 for s,row in zip(present,existing,strict=True)):
        d=float(lateral_deg)
        existing.append(dict(id="NeckSideTilt",vector=[0,1,0],limit=[-d,d],sample=[-d,-d*.5,0,d*.5,d]))
    return profile
