"""열린 점퍼의 밑단과 안쪽 주름을 자세에 맞춰 분리한다."""
import numpy as np

from .posture_cloth import _smooth,clearance_parts


def prepare(spec):
    """지퍼·시보리·주머니가 같은 몸판을 따르며 안팎 원단을 양쪽 형식에서 비교한다."""
    parts=spec.get("outer")
    inner=spec.get("skirts")
    fitting=spec["coat_room"]
    if not isinstance(fitting,dict):
        raise ValueError("점퍼의 범위·간격을 설정표로 지정하세요.")
    for names in (parts,inner):
        if not isinstance(names,list) or not names or not all(isinstance(n,str) and n for n in names):
            raise ValueError("비교할 점퍼와 안쪽 주름 부품이 필요합니다.")
    if not spec.get("relief") or len(set(parts+inner))!=len(parts+inner):
        raise ValueError("점퍼 밑단은 주름과 중복 없이 별도 동작 대상으로 등록하세요.")
    checks=fitting.get("contacts",[])
    if not isinstance(checks,list):
        raise ValueError("소맷단과 손 등 추가로 확인할 항목을 목록으로 지정하세요.")
    groups=[*spec.get("clearance_pairs",[]),
            dict(equipment=dict.fromkeys(parts,0),clear=inner+checks,native=True)]
    clearance_parts(groups)
    return dict(spec,clearance_pairs=groups)


def panels(points,center,length,settings):
    """몸통에 붙은 위쪽은 고정한다. 옆선과 뒤 중심을 지나면서 세 구역을 겹쳐 보간한다."""
    fields=("start","end","side","front","rear","lift")
    if (not isinstance(settings,dict) or not set(fields)<=set(settings)
            or set(settings)-set(fields)-{"contacts"}):
        raise ValueError("점퍼의 간격 설정과 기준 높이를 확인하세요.")
    start,end,side,front,rear,lift=[settings[k]for k in fields]
    if (not np.isfinite([start,end,side,front,rear,lift,length]).all() or end<=start or length<=0.
            or min(side,front,rear,lift)<0. or max(side,front,rear,lift)==0.):
        raise ValueError("다리 길이에 대한 점퍼의 높이와 이동량을 확인하세요.")
    x,y,h=((points-np.asarray(center))/length).T
    radius=np.maximum(np.hypot(x,y),.015)
    direction=-y/radius
    facing=_smooth(direction,-.24,.52)
    taper=_smooth(h,end,start)
    delta=np.column_stack([x/radius*side,y/radius*(rear+(front-rear)*facing),lift*facing])
    delta*=length*taper[:,None]
    a=_smooth(direction,.10,.62)
    b=_smooth(-direction,0.,.58)
    return [("HemFront",delta*a[:,None]),("HemBack",delta*b[:,None]),("HemSide",delta*(1.-a-b)[:,None])]


def drivers(poses,gain):
    """기립의 상체 기울임, 뒤로 차는 다리, 셔플과 상체 비틀기를 따로 반영한다."""
    lean,roll,turn=np.array([(g.lean,abs(g.roll),abs(g.counter))for g in poses]).T
    def peak(label):
        return np.maximum(gain[label+"_L"],gain[label+"_R"])
    kick=peak("Rear")
    flare=peak("Flare")
    bend=peak("Overcoat")
    fold=gain["SeatBack"]
    front=np.maximum.reduce([
        .41*_smooth(lean,.3,11.)+.64*fold*_smooth(lean,12.,25.),
        .31*flare+.16*bend+.12*_smooth(roll,1.,5.),
        .33*_smooth(roll,1.,5.)+.16*_smooth(turn,1.,14.)])
    rear=np.maximum(.97*kick,.48*fold)
    side=np.maximum.reduce([.47*flare,.52*_smooth(roll,.1,5.),.46*_smooth(turn,1.,15.),.30*bend,.41*rear])
    return dict(HemFront=np.minimum(1.,front),HemBack=rear,HemSide=side)
