"""실제 동작에서 편집본과 교환본의 표정·보정 키 강도를 함께 대조한다."""
import math


class ShapeRoutes:
    """동작 슬롯에 실제로 구운 각 키를 교환본의 같은 이름과 연결한다."""

    def __init__(self,parts,asset,label):
        self.items=[]
        for name,ob in parts.items():
            keys=ob.data.shape_keys
            if not keys or not keys.animation_data:
                continue
            anim=keys.animation_data
            clip=anim.action
            slot=anim.action_slot
            if not clip or not slot or clip.name!=label:
                continue
            bag=clip.layers[0].strips[0].channelbag(slot)
            if not bag:
                continue
            curves={c.data_path for c in bag.fcurves}
            relevant=[k for k in list(keys.key_blocks)[1:] if k.path_from_id("value")in curves]
            if relevant:
                if name not in asset.parts:
                    raise ValueError(name+"의 동작 키가 있는 교환 부품이 없습니다.")
                piece=asset.parts[name][0]
                order=list(piece.targets)
                for key in relevant:
                    if key.name not in order:
                        raise ValueError(name+"/"+key.name+" 동작 모프가 교환본에 없습니다.")
                    i=order.index(key.name)
                    self.items.append((str(piece.node),i,piece.weights[i],name,key))
        self.samples=0
        self.worst=None
        self.error=0.

    def sample(self,frame,states):
        self.samples+=1
        for node,index,fixed,part,key in self.items:
            values=states.get(node)
            glb=float(fixed if values is None else values[index])
            native=float(key.value)
            gap=abs(native-glb)
            if not math.isfinite(gap):
                raise ValueError(part+" 동작 모프 숫자 오류")
            if gap>self.error:
                self.error=gap
                self.worst=dict(frame=frame,part=part,key=key.name,native=round(native,7),glb=round(glb,7))

    def result(self):
        return dict(frames=self.samples,channels=len(self.items),maximum=round(self.error,8),
                    worst=self.worst,passed=self.error<=.001)
