"""가동 시험에서 실제 이륙과 양손·좌우 신전이 전달됐는지 확인한다."""
from itertools import groupby
import math
import numpy as np

from scripts.base import need
from tools.geometry import yoga


class Landmarks:
    def __init__(self,g,role,plan,hello):
        self.hello=hello
        self.head=plan["gaze"]["head"]
        self.hands=role["activity"]["hands"]
        names=[self.head,"pelvis","neck_01","foot_l","foot_r",*self.hands]
        nodes={key:[i for i,n in enumerate(g.nodes) if n.get("name")==key]for key in names}
        need(len(set(self.hands))==2 and all(len(idx)==1 for idx in nodes.values()),"양손·머리·다리 지지 본 누락")
        self.nodes={key:ids[0]for key,ids in nodes.items()}
        pose=g.matrices[self.nodes[self.head]]
        high=g.surface(role['face_skin'])[0][:,1].max()
        # 머리 본의 로컬 위쪽, 두피 꼭대기와 같은 높이. 머리 장식은 포함하지 않는다.
        self.top=np.linalg.solve(pose[:3,:3],[0.,high-pose[1,3],0.])

    def sample(self,matrices):
        def origin(name):
            return matrices[self.nodes[name]][:3,3]
        torso=origin('neck_01')-origin("pelvis")
        apex=origin(self.head)+(matrices[self.nodes[self.head]][:3,:3]@self.top)
        return dict(lean_deg=round(math.degrees(math.atan2(torso[0],torso[1])),4),
                    bow_deg=round(math.degrees(math.atan2(torso[2],torso[1])),4),
                    fingers_mm=[round(float(origin(b)[1]-apex[1])*1000.,3)for b in self.hands],
                    ankles_mm=(np.stack([origin("foot_"+s)for s in ("l","r")])*1000.).round(4).tolist())


def verify(rows,config,*,greeting):
    """범위는 해당 작업의 동작 연출 목표다. 인체의 보편적인 관절 한계로 쓰지 않는다."""
    need(rows and all(r['frame']==i+1 and 'landmarks' in r for i,r in enumerate(rows)),
         "가동 시험은 건너뛴 프레임 없이 대조하세요.")
    if greeting:
        flights=[]
        for airborne,batch in groupby(rows,lambda x:min(x['floor_mm'])>config['stance_mm']):
            if not airborne:continue
            items=list(batch)
            peak=max(items,key=lambda x:min(x['floor_mm']))
            start=items[0]['frame']-1
            end=items[-1]['frame']
            push=rows[max(0,start-9):start]
            land=rows[end:end+9]
            cushion=min(max((min(r['bend'])for r in block),default=0.)for block in (push,land))
            grounded=bool(push and land and max(push[-1]['floor_mm']+land[0]['floor_mm'])<=config["stance_mm"])
            heights=peak["landmarks"]["fingers_mm"]
            ok=(grounded and len(items)>=config["min_air_frames"] and min(heights)>0 and
                cushion>=config['cushion_deg'] and min(peak['floor_mm'])>=config['lift_mm'])
            flights.append(dict(start=start+1,end=end,peak=peak["frame"],foot_mm=peak["floor_mm"],
                                fingers_mm=heights,cushion_deg=cushion,passed=ok))
        return dict(hops=flights,passed=len(flights)==config['hops'] and all(v['passed'] for v in flights))
    marks={v['id']:v['frame'] for v in yoga.marks()}
    out={}
    for side,sign,support in (("side_l",1,0),("side_r",-1,1)):
        at=marks[side]-1
        group=rows[at:at+config['balance_sample_span']+1]
        need(len(group)==config['balance_sample_span']+1,"옆구리 신전의 유지 자세가 없습니다.")
        ankles=np.array([v['landmarks']['ankles_mm']for v in group])
        slide=float(np.max(np.linalg.norm(ankles-ankles[0],axis=2)))
        bend=rows[at]['bend']
        lean=rows[at]['landmarks']['lean_deg']
        lift=rows[at]['landmarks']['fingers_mm'][1-support]
        down=bool(np.abs([v['floor_mm']for v in group]).max()<=config['stance_mm'])
        ok=(down and slide<=config['stance_mm'] and bend[support]>=config['knee_deg'] and
            bend[1-support]<=config['extended_deg'] and sign*lean>=config['lean_deg'] and lift>0.)
        out[side]=dict(frame=at+1,bend=bend,lean_deg=lean,reach_mm=lift,slide_mm=round(slide,4),passed=ok)
    return dict(stretch=out,passed=all(p['passed']for p in out.values()))
