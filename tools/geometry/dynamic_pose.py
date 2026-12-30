"""기존 동작 시간표를 유지하는 좌우 신전과 24 fps의 도약 인사. 각도는 도 단위."""
from dataclasses import replace
import math

from .strides import Arm, Foot, Gesture, ease, pulse, wave
from . import yoga

HOP_PEAKS=(21.,42.,63.)
LAST=96
X,Y,Z=(1.,0.,0.),(0.,1.,0.),(0.,0.,1.)


def plateau(x,a,b,c,d):
    return ease((x-a)/(b-a))*ease((d-x)/(d-c))


def air(t):
    """두 발의 체공은 포물선, 앞꿈치를 구르는 준비와 균형 복원은 별도 구간이다."""
    k=min(HOP_PEAKS,key=lambda f:abs(f-t))
    phase=(t-k)/4.
    return max(0.,1.-phase*phase)


def greeting(frame, cfg):
    t=frame
    if t<=0 or t>=LAST:return Gesture((Foot(),Foot()),(Arm(),Arm()))
    # 준비 굽힘, 이륙 직전 발끝 밀기, 착지 뒤 흡수를 분리한다.
    lift=air(t)
    prep=sum(pulse(t,x-15.,x-9.,x-4.) for x in HOP_PEAKS)
    settle=sum(pulse(t,x+4.,x+7.4,x+12.)for x in HOP_PEAKS)
    toes=sum(pulse(t,x-6.,x-4.,x)+pulse(t,x,x+4.,x+6.)for x in HOP_PEAKS)
    push=.047*toes
    crouch=.106*prep+.080*settle
    wave_time=plateau(t,7.,20.,69.,86.)
    spring=plateau(t,3.,15.,70.,89.)
    alternate=math.cos((t-HOP_PEAKS[0])*math.pi/21.)
    nod=plateau(t,71.,79.,81.,94.)
    feet=tuple(Foot(.02*lift,-.045*lift,lift*(cfg.get("hop_height",.158)+.071+.024*sign*alternate),
                    toes*11.5+lift*(15.+sign*3.*alternate),0.,1.)for sign in (1,-1))
    arms=tuple(Arm(forward=4.*wave_time) for _ in range(2))
    return Gesture(feet,arms,side=.018*wave_time*alternate,advance=-.35*crouch,
                   rise=push+cfg.get("hop_height",.158)*lift-crouch,
                   lean=13.*prep+8.*settle+14.*nod-3.*lift,turn=3.4*alternate*spring,
                   roll=-1.9*alternate*wave_time,counter=4.8*wave_time*alternate,glance=-4.6*alternate*wave_time,
                   energy=.10*spring,sway=1.65*(prep-settle)+2.0*lift)


def yoga_body(frame,base,cfg):
    mode,t=yoga.posture(frame)
    k=mode.key
    sign=-1 if k.endswith('_r') else 1
    if k.startswith('side_'):
        # 두 연속 구간 사이에는 발을 모으지 않는다. 양쪽 발을 차례로 내딛고 좌우로 무게를 옮긴다.
        u=t+(1 if sign<0 else 0)
        shift=cfg.get("side_shift",.177)
        width=cfg.get("side_width",.255)
        L=plateau(u,.0,.34,1.58,1.94)
        R=plateau(u,.12,.42,1.66,2.)
        left=plateau(u,.21,.50,.64,1.07)
        right=plateau(u,.93,1.36,1.50,1.79)
        bend=left-right
        span=left+right
        step_l=math.sin(math.pi*L)**2
        step_r=math.sin(math.pi*R)**2
        feet=(Foot(width*L,.032*L,step_l*.048,0.,37.*L),
              Foot(width*R,.032*R,step_r*.048,0.,-37.*R))
        return Gesture(feet,(Arm(),Arm()),side=shift*bend-.033*(step_l-step_r),
                       advance=.027*span,rise=-.084*max(L,R)-.026*span,lean=6.*span,
                       roll=6.*bend,turn=-3.*bend,counter=5.*bend,sway=-1.8*bend)
    w=yoga.blend(t)
    if k=='fold':return replace(base,lean=42.*w,rise=-.118*w,advance=-.147*w)
    if k=='chair':return replace(base,lean=24.*w,rise=-.315*w,advance=-.196*w)
    if k.startswith('twist_'):return replace(base,counter=23.5*sign*w)
    if k.startswith('warrior_'):
        return replace(base,rise=-.21*w,lean=5.4*w,counter=-19.*sign*w)
    if k.startswith('balance_'):return replace(base,lean=6.*w,roll=-6.*sign*w)
    return base


def _raise(solver,k,s,upper,fore,tilt=0.,forward=0.,palm=0.,turn=0.):
    """목이나 어깨를 원점으로 회전시키지 않고 각 본의 중립 방향에서 누적 자세를 만든다."""
    from .locomotion import rot
    from mathutils import Vector
    up=solver.head("upperarm_"+k)
    elbow=solver.head("lowerarm_"+k)
    wrist=solver.head("hand_"+k)
    def aim(original,degrees,yaw=0.):
        a=math.radians(degrees)
        target=Vector((s*math.sin(a),-forward,-math.cos(a))).normalized()
        return rot(Z,turn+yaw) @ rot(Y,tilt) @ original.normalized().rotation_difference(target)
    weight=ease((upper-21.)/95.)
    solver.additive("clavicle_"+k,rot(Y,-s*8.5*weight) @ rot(Z,-s*2.4*weight))
    solver.set("upperarm_"+k,aim(elbow-up,upper))
    solver.set("lowerarm_"+k,aim(wrist-elbow,fore))
    # 손바닥은 팔뚝과 같은 회전을 먼저 물려받는다. 수직축을 넘을 때 손목이 뒤집히지 않는다.
    solver.set("hand_"+k,rot(Y,-s*palm)@solver.delta["lowerarm_"+k])


def _arm(solver,k,s,weight,upper,fore,**opts):
    if weight<=0:return
    targets=[n+'_'+k for n in ('clavicle','upperarm','lowerarm','hand')]
    source=[solver.delta[n].copy() for n in targets]
    from .locomotion import rot
    # 큰 어깨 호를 짧은 역방향으로 뒤집지 않게 허리 경사를 나중에 합성한다.
    tilt=opts.pop("tilt",0.)
    _raise(solver,k,s,upper,fore,**opts)
    for n,q in zip(targets,source):
        aim=q.slerp(solver.delta[n],min(1.,weight))
        if tilt and not n.startswith("clavicle"):aim=rot(Y,tilt*weight)@aim
        solver.set(n,aim)


def stretch(solver,index):
    from .locomotion import rot
    mode,t=yoga.posture(index)
    k=mode.key
    w=yoga.blend(t)
    if k.startswith("side_"):
        # 몸통과 다리의 최대 도달 시점을 일치시킨다.
        u=t+(1 if k.endswith('r')else 0)
        left=plateau(u,.21,.50,.64,1.07)
        right=plateau(u,.93,1.36,1.50,1.79)
        bend=left-right
        strength=solver.cfg.get("side_reach",46.)
        for name,ratio in zip(("spine_01","spine_02","spine_03","neck_01","head"),(.39,.72,1.,.93,.78)):
            solver.set(name,rot(Y,strength*bend*ratio)@rot(X,6.*(left+right)))
        for key,s in (("l",1),("r",-1)):
            extended=right if s==1 else left
            low=left if s==1 else right
            # 지지하는 팔은 무릎 쪽, 반대 팔은 귀 바깥에서 머리 위로 뻗는다.
            _arm(solver,key,s,low,24.,12.,forward=.46)
            _arm(solver,key,s,extended,143.,156.,tilt=-s*strength*.92,forward=.23,palm=1.)
    elif k in ('chair','fold'):
        if k=='fold':
            solver.set("neck_01",rot(X,35.*w))
            solver.set("head",rot(X,27.*w))
        for side,s in (("l",1),("r",-1)):
            _arm(solver,side,s,w,126. if k=='chair' else 32.,144. if k=='chair' else 11.,forward=.47 if k=='chair' else .16)
    elif k.startswith('balance_'):
        for side,s in (("l",1),("r",-1)):
            _arm(solver,side,s,w,104.,119.,forward=.20)
    elif k.startswith('warrior_'):
        for side,s in (("l",1),("r",-1)):
            _arm(solver,side,s,w,123.,148.,forward=.18)


def hello_arms(solver,frame):
    from .locomotion import rot
    t=float(frame)
    w=plateau(t,5.,20.,69.,87.)
    nod=plateau(t,71.,79.,81.,94.)
    reach=air(t)
    for side,s in (("l",1),("r",-1)):
        lag=0. if s==1 else 1.8
        k=wave((t-lag-17)/14.)
        peak=plateau(t,14.,22.,68.,82.)
        _arm(solver,side,s,plateau(t,5.+lag,19.+lag,70.+lag,87.+lag),
              124.+10.*reach+3.*k,153.+13.*reach+12.*k,
              forward=.20+.035*k,palm=18.*wave((t-lag-19)/10.)*peak,turn=1.6*k)
        # 손바닥을 관찰자 쪽으로 보인다. 비틀림을 상완·팔뚝·손목에 나누고 손목에서만 꺾지 않는다.
        spin=plateau(t,7.+lag,19.+lag,69.+lag,87.+lag)*(-s)*(83.+4.*k)
        for part,child,rate in [('upperarm','lowerarm',.22),('lowerarm','hand',.76),('hand','middle_01',1.)]:
            n=part+'_'+side
            v=solver.head(child+'_'+side)-solver.head(n)
            solver.set(n,solver.delta[n]@rot(v.normalized(),spin*rate))
    solver.set('head',rot(Z,-6.*math.cos((t-21)*math.pi/21.)*w) @rot(X,15.*nod-5.*reach))
    for eye in solver.gaze["eyes"].values():
        solver.set(eye["bone"],solver.delta["head"])


def acting(t):
    """기준 자세에서 이륙 전과 착지 때 눈을 감고 공중에서는 웃으며 인사한다."""
    joy=plateau(t,4.,17.,68.,93.)
    blink=max(pulse(t,7.,11.,15.),pulse(t,27.,30.,33.),pulse(t,49.,52.,56.),plateau(t,72.,78.,81.,86.))
    return joy,blink,max(air(t)*.82,.24*joy)


def greeting_keys(ctx,clip,frames):
    """기존 의상 슬롯과 시선·눈꺼풀·입·눈썹의 실제 키를 하나의 인사 액션에 기록한다."""
    from .locomotion import _bag,_store,_channel
    from . import brows
    from scripts.gaze.contract import drive
    import numpy as np
    grid=ctx.plan['gaze']
    entry=ctx.plan.get("integration",{}).get("eyelids",{})
    samples=[acting(int(f)-1)for f in frames]
    data={}
    for i,(joy,shut,opening) in enumerate(samples):
        def write(part,key,amount):
            data.setdefault(part,{}).setdefault(key,np.zeros(len(frames)))[i]=float(amount)
        for part,values in drive(grid,0.,0.,shut)[2].items():
            for name,w in values.items():write(part,name,w)
        for role,t in [('smile',joy*.94),('open',opening)]:
            for part,keys in ctx.plan['form']['expressions'].get(role,{}).items():
                for key in keys:write(part,key,t)
        for side,definition in entry.items():
            name=definition['brow']
            def mark(k):
                return 'Rest' if k==0 else ('Up' if k>0 else 'Down')+str(abs(k))
            tbl=[(f'Brow_In{mark(a)}_Tail{mark(b)}_{side}',a/2,b/2)
                 for a in range(-2,3)for b in range(-2,3)if a or b]
            for key,w in brows.weights(tbl,.28*joy+.18*air(i),.34*joy,2).items():
                write(name,key,w)
        for part,routes in grid['lids'].items():
            for side,route in routes.items():
                count=len(route['blink'])
                name="JoyFold_"+side
                if name in ctx.objects[part].data.shape_keys.key_blocks:
                    write(part,name,joy*.94*max(0.,count*shut-(count-1)))
    for name,rows in data.items():
        keys=ctx.objects[name].data.shape_keys
        use=[(k,values)for k,values in rows.items()if np.any(values>1.e-8)]
        if not use:continue
        if keys.animation_data is None:keys.name='Expression.'+name
        slot=next((a for a in clip.slots if a.target_id_type=='KEY' and a.name_display==keys.name),None)
        if slot is None:
            slot,bag=_bag(clip,"KEY",keys.name)
            _store(keys,clip,slot)
        else:
            bag=clip.layers[0].strips[0].channelbag(slot)
        for key,values in use:
            _channel(bag,keys.key_blocks[key].path_from_id("value"),0,frames,values)


def activate(ctx,clip):
    """현재 시연 한 편만 활성화하고 다른 동작의 슬롯과 분리한다."""
    for data in [ctx.rig]+[m.data.shape_keys for m in ctx.objects.values() if m.data.shape_keys]:
        ad=data.animation_data
        if not ad:continue
        matches=[(track,strip.action_slot)for track in ad.nla_tracks for strip in track.strips if strip.action==clip]
        if len(matches)>1:raise ValueError("인사 슬롯이 두 번 연결됐습니다. "+data.name)
        if not matches:continue
        track,slot=matches[0]
        ad.action=clip
        ad.action_slot=slot
        ad.nla_tracks.remove(track)
    if ctx.rig.animation_data.action!=clip:raise ValueError('인사 액션 활성화 실패')
