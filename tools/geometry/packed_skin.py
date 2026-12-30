"""한 점을 하나의 본에 전부 붙여 둔 GLB 그리기 단위만 무손실로 줄인다."""
from copy import copy
import numpy as np


def rigid_bytes(payload,count):
    """혼합 하중이 하나라도 있으면 묶음 전체를 원래 표현으로 둔다."""
    if type(count)!=int or count<=0 or len(payload)!=16*count:
        return None
    values=np.frombuffer(payload,dtype="<f4").reshape(-1,4)
    if not np.all((values==0.)|(values==1.)) or not np.all(values.sum(1)==1.):
        return None
    return (values*255.).astype("u1").tobytes()


def pack_rigid(mesh):
    """Blender glTF 내보내기에서 원본 키·법선과 스킨을 유지하고 0과 1의 표현만 변경한다."""
    total=0
    for p in mesh.primitives:
        a=p.attributes.get("WEIGHTS_0")
        if (a is None or a.component_type!=5126 or a.type!="VEC4" or a.normalized or
                a.byte_offset or a.sparse or a.min or a.max or "WEIGHTS_1" in p.attributes):
            continue
        data=a.buffer_view
        payload=getattr(data,"data",None)
        if not isinstance(payload,bytes):
            continue
        packed=rigid_bytes(payload,a.count)
        if packed is None:
            continue
        target=copy(a)
        target.buffer_view=type(data)(packed,data.bufferViewTarget)
        target.component_type=5121
        target.normalized=True
        p.attributes["WEIGHTS_0"]=target
        total+=a.count
    return total
