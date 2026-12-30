"""24 fps 동작의 양발 목표와 무게 이동. 좌우는 인물 기준이다."""
from dataclasses import dataclass
import math


# 구간 수다. 첫 프레임을 1로 두고 끝점을 한 번 더 저장한다.
LENGTHS = {"Walk": 28, "SitStand": 84, "Run": 18, "Jump": 42, "Shuffle": 96}
from . import yoga
PRIMARY = tuple(LENGTHS)
LENGTHS["Yoga"] = yoga.TOTAL
LABELS = {"Walk": "걷기", "SitStand": "앉았다 일어나기", "Run": "달리기",
          "Jump": "두 발 점프", "Shuffle": "셔플 · 러닝맨과 T스텝", "Yoga":"요가 테스트"}


def ease(t):
    x = min(max(0., t), 1.)
    return x*x*(3.-2.*x)


def side_angle(lateral,advance,config):
    """원래 중심으로 부드럽게 돌아오는 가동 장식의 전진·벌림 분담량이다."""
    lift,splay,ceiling=[config[k] for k in ("lift","splay","ceiling")]
    if not (0.<ceiling<90. and 0.<=lift<=ceiling and 0.<=splay<=90. and
            math.isfinite(lateral) and math.isfinite(advance)):
        raise ValueError("장식 회전량과 하체 방향을 확인하세요.")
    rear=config.get("rear",0.)
    if not 0.<=rear<=ceiling:
        raise ValueError("장식의 뒤쪽 회전량이 범위를 벗어납니다.")
    begin,end=config.get("lift_start",.24),config.get("lift_end",.79)
    if not 0.<=begin<end<=1.:
        raise ValueError("다리를 들 때 장비의 동작 구간을 확인하세요.")
    forward=lift*ease((advance-begin)/(end-begin))+rear*ease((-advance-.04)/.29)
    travel=max(0.,lateral-.035)
    open_side=travel*ease(travel/.07)
    return min(ceiling,forward+open_side*splay)


def wave(t):
    return math.sin(t*math.tau)


def pulse(t, start, top, end):
    if t <= top:
        return ease((t-start)/(top-start))
    return ease((end-t)/(end-top))


def profile(t, table):
    """기울기가 달라지는 구간마다 양쪽 접선을 제한한 보간을 쓴다."""
    def slope(i):
        if i < 0 or i+1 >= len(table):
            return 0.
        x, y = table[i]
        u, v = table[i+1]
        return (v-y)/(u-x)
    def tangent(i):
        a, b = slope(i-1), slope(i)
        return 2.*a*b/(a+b) if a*b > 0. else 0.
    for i, ((x,a),(y,b)) in enumerate(zip(table,table[1:])):
        if t <= y:
            u = max(0.,(t-x)/(y-x))
            return a+(b-a)*ease(u)+(y-x)*u*(1.-u)*((1.-u)*tangent(i)-u*tangent(i+1))
    return table[-1][1]


@dataclass(frozen=True)
class Foot:
    # 발목의 측방·전진·밑창 높이는 다리 길이에 대한 비율이다. 아래로 기울인 앞코가 양수다.
    side: float = 0.
    forward: float = 0.
    above: float = 0.
    pitch: float = 0.
    yaw: float = 0.
    pivot: float = 0.


@dataclass(frozen=True)
class Arm:
    forward: float = 0.
    curl: float = 0.
    spread: float = 0.
    hand: float = 0.
    inward: float = 0.


@dataclass(frozen=True)
class Gesture:
    feet: tuple[Foot, Foot]
    arms: tuple[Arm, Arm]
    side: float = 0.
    advance: float = 0.
    rise: float = 0.
    lean: float = 0.
    turn: float = 0.
    roll: float = 0.
    counter: float = 0.
    glance: float = 0.
    energy: float = 0.
    sway: float = 0.


def _walk(p):
    # 앞꿈치가 닿고 뒤꿈치가 다시 뜨기까지, 같은 지면 속도로 한 발을 뒤로 보낸다.
    if p <= .6:
        pitch = profile(p,[(0,-6.),(.105,0.),(.40,0.),(.50,6.5),(.60,20.)])
        return Foot(0.,.338-1.16*p,0.,pitch)
    f = (p-.6)/.4
    travel = profile(f,[(0.,-.358),(.073,-.374),(.50,-.003),(.93,.351),(1.,.338)])
    pitch = profile(f,[(0.,20.),(.17,25.),(.55,6.),(.92,-7.),(1.,-6.)])
    height = profile(f,[(0.,0.),(.317,.078),(.66,.050),(.88,.034),(1.,0.)])
    return Foot(.016*math.sin(math.pi*f)**2,travel,height,pitch)


def _run(p):
    # 한 발의 접지를 반 주기보다 짧게 한다. 뒤꿈치를 접어 올린 뒤 무릎을 들고 끝에서 종아리를 뻗는다.
    travel = profile(p,[(0.,.331),(.084,.161),(.285,-.283),(.409,-.548),(.504,-.624),
                        (.65,-.312),(.782,.191),(.917,.443),(1.,.331)])
    pitch = profile(p,[(0.,1.),(.086,0.),(.17,0.),(.34,13.),(.46,33.),(.575,52.),
                       (.772,24.),(.925,1.),(1.,1.)])
    height = profile(p,[(0.,0.),(.354,0.),(.409,.031),(.506,.165),(.606,.264),
                        (.747,.235),(.852,.138),(.944,.043),(1.,0.)])
    return Foot(.018*math.sin(math.pi*p)**2,travel,height,pitch)


def gait(t, fast):
    p = t%1.
    feet = tuple((_run if fast else _walk)((p+d)%1.) for d in (0.,.5))
    swing = math.cos(math.tau*(p-.043))
    side = wave(p-.04)
    roll = wave(p+.112)
    if fast:
        arms = tuple(Arm(-16.-34.*s*swing,69.+s*12.*side,-10.-s*3.*side,-3.*s*swing,18.)
                     for s in (1,-1))
        lift = profile(p%.5, [(0.,-.047),(.153,-.113),(.29,-.066),(.42,.002),(.50,-.047)])
        return Gesture(feet, arms, .029*side, .028, lift, 11.+2.*wave(2.*p),
                       -5.3*swing, -3.3*roll, 9.6*swing, -1.9*side, 1., wave(2.*p-.17))
    arms = tuple(Arm(-3.-19.*s*swing,11.+s*5.*side,-10.-s*1.65*side,3.*s*side,5.)
                 for s in (1,-1))
    lift = -.041-.023*math.cos(math.tau*(p-.045)*2.)
    return Gesture(feet, arms, .043*side, 0., lift, 3.2+.74*wave(p*2.), -4.6*swing,
                   2.2*roll, 8.7*swing, -1.7*side, .52, wave(2*p-.20))


def sit(t):
    # 발을 둔 채 몸통이 먼저 기울고 골반이 뒤로 간다. 일어서기 전에도 한 번 더 앞쪽으로 기울인다.
    depth = ease((t-.075)/.310)-ease((t-.612)/.309)
    tilt = pulse(t,.003,.198,.398)+pulse(t,.566,.697,.98)
    reach = .5*depth+tilt
    return Gesture((Foot(),Foot()), (Arm(21.*depth+18.*tilt,40.*depth+7.*tilt,
                -7.*depth, -6.*reach, 12.*depth),)*2, 0., -.477*depth+.043*tilt,
                -.474*depth-.044*tilt, 7.5*depth+24.*tilt, 0., 0., 0., .7*depth, .6*depth, tilt)


def jump(t):
    # 두 발이 뜨는 구간은 10프레임이다. 공중에서 양 무릎을 가볍게 굽힌다.
    p = 42.*t
    crouch = pulse(p,1.,9.,14.)+.92*pulse(p,24.,28.,39.)
    spring = pulse(p,9.,14.,19.)+pulse(p,19.,24.,28.)
    time = min(1.,max(0.,(p-14.)/10.))
    air = 4.*time*(1.-time)
    extension = .051*spring+.316*air
    pitch = 14.*spring+21.*air
    foot = Foot(.038*air,-.073*air,air*(.383+.052*pulse(p,14.,20.5,24.)),pitch)
    drive = profile(p,[(0.,0.),(9.,-33.),(14.,39.),(19.,76.),(25.,51.),
                       (29.,31.),(36.,-7.),(42.,0.)])
    arm = Arm(drive,12.*crouch+16.*air,11.*crouch+16.*air,.17*drive,0.)
    return Gesture((foot, foot),(arm,arm),0.,-.126*crouch,
                   extension-.212*crouch,23.*crouch-3.*air,0.,0.,0.,0.,.78*air+.42*crouch,spring-air)

def _man(p, s):
    # 디딘 발이 뒤로 미끄러지는 동안 반대편 무릎을 먼저 든다.
    reach = profile(p,[(0,.267),(.255,-.05),(.50,-.306),(.74,-.109),(.88,.106),(1.,.267)])
    air = pulse(p,.503,.749,1.)
    scoop = pulse(p,.503,.632,.92)
    return Foot(.012*air, reach, .266*air, 26.*scoop+7.*air, 7.6*s*air)


def _tap(t, side):
    # 뒤꿈치·앞꿈치를 축으로 번갈아 틀고, 옆에서 반대쪽 발끝을 두 번 찍는다.
    spin = 23.*math.sin(t*math.tau)
    raised = math.sin(t*math.tau)**2
    turn = -side*spin
    support = Foot(.036*raised,0.,0.,-4.2*raised,turn,-1. if t<.5 else 1.)
    tapping = Foot(.185*raised,.081*math.sin(t*math.tau),.144*raised,
                   13.*raised,side*(11.*raised))
    return (support,tapping) if side>0 else (tapping,support)


def shuffle(t):
    frame = t*96.
    bob = math.sin(math.pi*frame/6.)**2
    if frame < 48.:
        drive = ease(frame/6.)*ease((48.-frame)/6.)
        beat = (frame/24.)%1.
        feet = []
        for s,p in ((1,beat),(-1,(beat+.5)%1.)):
            leg = _man(p,s)
            feet.append(Foot(*(n*drive for n in (leg.side,leg.forward,leg.above,leg.pitch,leg.yaw))))
        side = .072*wave(beat)
        turn = -6.1*math.cos(beat*math.tau)
        move = math.cos(math.tau*(beat-.05))
        bounce = .5+.5*math.cos(2.*math.tau*beat)
        arm = tuple(Arm((-12.-s*26.*move)*drive,
                        (48.+s*13.*wave(beat))*drive,
                        (-3.-s*3.*move)*drive,-s*11.*move*drive,13.*drive) for s in (1,-1))
    else:
        phase = (frame-48.)/24.
        s = 1. if phase<1. else -1.
        f = phase%1.
        drive = ease(f/.114)*ease((1.-f)/.114)
        feet = _tap(f, s)
        side = s*(.071+.049*math.sin(f*math.tau)**2)
        turn = -s*11.*wave(f)
        move = s*math.cos(f*math.tau)
        bounce = 1.-math.sin(f*math.tau)**2
        arm = tuple(Arm((-6.+v*18.*move)*drive,(31.+v*16.*move)*drive,
                        (9.+v*s*6.)*drive,v*11.*move*drive,15.*drive) for v in (1,-1))
    return Gesture(tuple(feet),arm,drive*side,0.,-(.046+.052*bounce)*drive,
                   (6.+3.*bob)*drive,turn*drive,-side*66.*drive,-turn*1.8*drive,
                   -turn*.38*drive,.81*drive,bob*drive)


def gesture(name, index, *,rear_heel=10.):
    total=LENGTHS[name]
    if not 0 <= index <= total:
        raise ValueError("동작 프레임이 범위를 벗어납니다.")
    if name=="Yoga":
        return yoga.body(index,rear_heel=rear_heel)
    t = (index % total) / total
    if name in ("Walk","Run"):
        return gait(t,name=="Run")
    return {"SitStand":sit, "Jump":jump, "Shuffle":shuffle}[name](t)

def register(profile):
    """잠금 전에 원래 클립 목록 뒤에 새 동작의 시점과 전신 검사 단면을 등록한다."""
    joints = ("pelvis","thigh_l","thigh_r","calf_l","calf_r","foot_l","foot_r",
              "upperarm_l","upperarm_r","lowerarm_l","lowerarm_r")
    sections = []
    for bone in joints:
        item = profile["joints"].get(bone,{})
        if not item.get("bands"):
            raise ValueError(bone+"의 실제 지지 단면이 필요합니다.")
        sections.extend(item["bands"])
    sections = list(dict.fromkeys(sections))
    if not set(sections) <= profile["bands"].keys():
        raise ValueError("동작에 등록하는 단면의 실제 정점 번호를 먼저 지정하세요.")
    names = set(LENGTHS)
    reserved = {k.casefold() for k in names}
    table = profile.get("clips",[])
    if any((row.get(k) or "").casefold() in reserved for row in table
           for k in ("id","name","native","glb")):
        raise ValueError("기존 동작 이름과 겹칩니다. 중복 등록하지 마세요.")
    if profile.get("fps",24)!=24:
        raise ValueError("전신 동작은 24 fps 기준입니다.")
    yoga_sections=sections.copy()
    for key in ("neck_01","head","clavicle_l","clavicle_r","spine_01","spine_02","spine_03","hand_l","hand_r"):
        more=profile["joints"][key].get("bands",[])
        yoga_sections.extend(z for z in more if z not in yoga_sections)
    for name,count in LENGTHS.items():
        profile.setdefault("clips",[]).append(dict(id=name,name=name,samples=count+1,
            cycle=name not in ("Walk","Run"),bands=yoga_sections.copy() if name=="Yoga" else sections.copy()))
    return profile
