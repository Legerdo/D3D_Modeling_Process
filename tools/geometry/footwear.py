"""신발을 해제했을 때에만 쓰는 좌우 발 받침. 높이 단위는 미터, 표시값은 mm다."""
import numpy as np

from scripts.base import need


def solve(at_rest,lowered,raised,shoe_mm,plane_m):
    """같은 프레임의 실제 밑창 지지를 따른다. 공중에서는 오프셋을 부드럽게 풀어 준다."""
    pts=np.array(at_rest,float)[:,1]-plane_m
    source=float(pts.min())
    weight=float(np.clip(1.-max(shoe_mm,0.)/36.,0.,1.))
    weight=weight*weight*(3.-2.*weight)
    target=source+(max(0.,shoe_mm)*.001-source)*weight
    if abs(target-source)<.00010:return (0.,0.),source*1000.
    down=target<source
    # 먼저 방향을 정하면 지지에 쓰지 않는 반대쪽과 체공 중 양방향의 표본을 생략할 수 있다.
    chosen=lowered if down else raised
    if callable(chosen):
        chosen=chosen()
    delta=chosen[:,1]-plane_m-pts
    moving=delta<-1.e-8 if down else delta>1.e-8
    need(moving.any() and np.isfinite(delta).all(),"발 받침 보정에서 유효한 높이를 찾지 못했습니다.")
    ratios=(target-pts[moving])/delta[moving]
    rate=float(ratios.min()if down else ratios.max())
    need(-1.e-6<=rate<=1.000001,"신발·양말의 높이 보정 범위를 초과했습니다.")
    rate=float(np.clip(rate,0.,1.))
    after=float(np.min(pts+delta*rate))
    need(abs(after-target)<.00001,"다른 접촉점이 발바닥 높이를 결정합니다.")
    return ((rate,0.) if down else (0.,rate)),after*1000.


def evaluate(g,part,view,extra,*,transform=None):
    matrices,weights=view
    items=g.parts[part]
    node=items[0].node
    active=weights.get(str(node),items[0].weights)
    labels=dict(zip(items[0].targets,active,strict=True))
    labels.update(extra)
    if transform is None:
        transform=g.transform_for(node,matrices)
    return np.vstack([g.sample(item,labels,matrices=transform,normals=False)[0]for item in items])


def supports(g,spec):
    """발목에서 끝나는 원단은 지면에 닿지 않는다. 좌우 발을 기저에서 한 번만 나눈다."""
    result={}
    if "sole_surfaces" not in spec:
        for side in "LR":
            targets=[n for n in spec["socks"] if "SoleLower_"+side in g.parts[n][0].targets]
            need(len(targets)==1 and "SoleRaise_"+side in g.parts[targets[0]][0].targets,
                 "양말과 발 받침의 좌우 일치 확인 "+side)
            result[side]=[(targets[0],slice(None))]
        return result
    names=spec["sole_surfaces"]
    need(isinstance(names,list) and names and len(set(names))==len(names) and
         set(names)<=set(spec["affected"]) and not set(names)&(set(spec["hide"])|set(spec["socks"])),
         "신발 해제 후 노출되는 피부와 윤곽을 지정하세요.")
    rest={n:g.surface(n)[0] for n in names}
    lower,upper=spec["transition_m"]
    for side,sign in (("L",1),("R",-1)):
        selected=[]
        for name,p in rest.items():
            labels=g.parts[name][0].targets
            need({"SoleLower_"+side,"SoleRaise_"+side,"ShoeOff"}<=set(labels),
                 "발바닥 조정 채널을 확인하세요. "+name)
            ids=np.flatnonzero((p[:,0]*sign>0.) & (p[:,1]<upper))
            need(len(ids)>=3 and p[ids,1].min()<lower,"기저에서 좌우 발바닥을 찾을 수 없습니다. "+name)
            selected.append((name,ids))
        result[side]=selected
    return result


def contact_points(g, selection, view, overrides, transforms=None, samples=None):
    """같은 시점·같은 모프일 때만 좌우에서 한 피부를 함께 읽는다."""
    if transforms is None:transforms={}
    if samples is None:samples={}
    pieces=[]
    for name,indices in selection:
        if name not in samples:
            if name not in transforms:
                transforms[name]=g.transform_for(g.parts[name][0].node,view[0])
            samples[name]=evaluate(g,name,view,overrides,transform=transforms[name])
        pieces.append(samples[name][indices])
    return pieces[0] if len(pieces)==1 else np.vstack(pieces)


def adjust(g,role,view,floor,plane_m,*,selection=None):
    corrections={};measured=[];source=[]
    if selection is None:selection=supports(g,role)
    transforms={};home_points={}
    for side,shoe_mm in zip("LR",floor,strict=True):
        low='SoleLower_'+side
        high='SoleRaise_'+side
        def pose(keys):
            return contact_points(g,selection[side],view,{'ShoeOff':1.,**keys},transforms,
                                  None if keys else home_points)
        home=pose({})
        source.append(float((home[:,1].min()-plane_m)*1000.))
        rates,mm=solve(home,lambda:pose({low:1.}),lambda:pose({high:1.}),shoe_mm,plane_m)
        corrections[low],corrections[high]=rates
        measured.append(round(mm,4))
    return dict(original_mm=np.round(source,4).tolist(),after_mm=measured,weights=corrections)


def confirm(samples,threshold):
    need(samples and all('shoes_off'in q for q in samples),"신발 해제 시각의 표본 누락")
    ground=np.array([r["floor_mm"]for r in samples])
    before=np.array([r['shoes_off']['original_mm']for r in samples])
    after=np.array([r['shoes_off']['after_mm']for r in samples])
    loaded=ground<=1.6
    need(loaded.any() and np.isfinite([ground,before,after]).all(),"측정할 지지 프레임 누락")
    flags=np.abs(after[loaded]-np.maximum(0.,ground[loaded]))>threshold
    return dict(frames=len(samples),planted=int(loaded.sum()),
                before_max_mm=round(float(abs(before[loaded]).max()),4),
                after_max_mm=round(float(abs(after[loaded]).max()),4),
                minimum_mm=round(float(after.min()),4),
                passed=bool(not flags.any() and after.min()>=-threshold))
