"""가림과 면 교차를 제외한 안구의 보수적 투영 검사. 같은 높이의 피부 외곽을 쓴다."""
import numpy as np

from scripts.base import need
from scripts.gaze import states,contract
from . import face_section,gaze_cross


def limit(centers,radii,heights,angles):
    """시선 회전축을 중심으로 정지 메시를 감싼 외접구는 각도에 따라 크기가 변하지 않는다."""
    centers=np.asarray(centers,float)
    radii=np.asarray(radii,float)
    heights=np.asarray(heights,float)
    angles=np.asarray(angles,float)
    need(centers.shape==(2,3) and radii.shape==(2,) and (radii>0).all()
         and np.isfinite(centers).all() and np.isfinite(radii).all(),"양쪽 안구의 회전 중심과 반경 확인")
    theta=np.radians(np.abs(angles))
    rays=np.column_stack((np.where(angles<0,1.,-1.)*np.cos(theta),np.zeros(len(angles)),np.sin(theta)))
    spread=radii[:,None]**2-(heights[None,:]-centers[:,1,None])**2
    width=np.where(spread>=-1.e-8,np.sqrt(np.maximum(0.,spread)),-np.inf)
    return np.max((rays@centers.T)[:,:,None]+width[None,:,:],axis=1)


def peak(margin,angles,heights,mid):
    need(np.isfinite(margin).all() and margin.shape==(len(angles),len(heights)),"안구 지지선의 빈 표본")
    a,b=np.unravel_index(margin.argmax(),margin.shape)
    return dict(mm=round(float(margin[a,b]),5),deg=float(angles[a]),height_mm=round(float(heights[b]-mid),5),
                over_angles=int((margin.max(axis=1)>1.e-5).sum()))


def assess(g,plan):
    """실제 두 눈이 가동하는 사람형에만 적용한다. 비구면의 외접구 경보는 별도 판독 대상이다."""
    gaze=plan['gaze']
    rig=states.inspect(g,gaze)
    names=gaze["skin"]
    info={}
    for side in ('L','R'):
        item=gaze['eyes'][side]
        need(item['part'] not in names,"안구는 기준 피부에서 분리하세요.")
        vertices=g.surface(item["part"])[0]*1000.
        center=g.matrices[rig[1][side]][:3,3]*1000.
        distances=np.linalg.norm(vertices-center,axis=1)
        need(len(vertices)>0 and np.isfinite(distances).all(),"실제 안구 단면이 비었습니다.")
        info[side]=dict(center=center.tolist(),minimum=float(distances.min()),
                        maximum=float(distances.max()),shape=item['shape'])
    centers=np.array([v['center']for v in info.values()])
    radii=np.array([v['maximum']for v in info.values()])
    levels=np.unique(np.concatenate([c+np.linspace(-r,r,2*int(np.ceil(r/.5))+1)
                                      for c,r in zip(centers[:,1],radii,strict=True)]))
    angles=face_section.FINE
    bound=limit(centers,radii,levels,angles)
    valid=np.isfinite(bound).all(axis=0)
    bound=bound[:,valid]
    levels=levels[valid]
    spec=gaze_cross.settings(g,plan,{})
    core=[(f"core{i:02}",states.controls(g,gaze,*values,rig)) for i,values in enumerate(contract.sweep(gaze))]
    more=[(s['id'],gaze_cross.combined(g,gaze,spec,s,rig)) for s in gaze_cross.phases(gaze,spec)]
    cache={}
    samples={}
    nodes=[str(g.parts[part][0].node) for part in names]
    for key,pose in [*core,*more]:
        weights=tuple(tuple(pose['weights'].get(idx,())) for idx in nodes)
        if weights not in cache:
            line=face_section.outline(g,names,pose,levels,angles)
            cache[weights]=peak(bound-line,angles,levels,centers[:,1].mean())
        samples[key]=cache[weights]
    need(core and more and len(samples)==len(core)+len(more),"안구의 기본·표정 교차 검사 누락")
    worst=max(samples,key=lambda k:samples[k]['mm'])
    return dict(asset=g.sha,eyes=info,core=len(core),cross=len(more),unique_skin=len(cache),
                yaw_count=len(angles),height_count=len(levels),worst=dict(sample=worst,**samples[worst]),
                reported=[k for k,v in samples.items()if v['over_angles']],by_pose=samples,
                scope="회전 중심을 둘러싼 구와 실제 피부 단면의 직교 지지선 차이. 양수는 확대 관찰하고 광선 노출과 삼각형 교차는 별도로 확인한다.")
