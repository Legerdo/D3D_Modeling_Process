"""검사한 GLB의 바이트와 조작에 필요한 중립 행렬을 오프라인 화면에 담는다."""

from base64 import b64encode
from html import escape
import json
from pathlib import Path

import numpy as np

from ..appearance.contract import selection
from ..appearance.views import camera
from ..base import need, sha, write
from ..form.states import expressions
from .states import inspect, frame

HERE = Path(__file__).parent


def _side_cameras(glb, g, pack, pupils, distance):
    """각 눈썹 표본과 홍채를 포함하는 고정 구도. 표정마다 화면이 쫓아다니지 않게 한다."""
    result = {}
    for side, eye in g["eyes"].items():
        x, y = eye["iris_xz_m"]
        ref = np.array([x,y,pupils[eye["part"]][2]])
        extent = [ref-distance*np.array([.36,.26,.16]), ref+distance*np.array([.36,.54,.40])]
        if pack:
            item=pack["brows"][side]
            for p in glb.parts[item["part"]]:
                for key in [None]+[entry[0] for entry in item["mapping"]]:
                    pts=glb.sample(p,{key:1.} if key else None,normals=False)[0]
                    extent.extend((pts.min(axis=0),pts.max(axis=0)))
        lo,hi = np.min(extent,axis=0),np.max(extent,axis=0)
        result[side]=dict(center=((lo+hi)*.5).tolist(),size=(hi-lo).tolist())
    return result


def settings(glb, plan, cfg):
    g = plan["gaze"]
    rig = inspect(glb, g)
    center, distance = frame(glb, g, rig)
    states, _ = selection(plan, cfg)
    # 중립 스키닝 행렬은 GLB의 실제 역바인드를 반영한다. 각 안구의 본은 여기서 독립 회전한다.
    transforms, by_node = [], {}
    index = {}
    for name, items in glb.parts.items():
        node = items[0].node
        mats = glb.transform_for(node, glb.matrices).reshape(-1, 4, 4)[:, :3].astype("f4")
        idx = index.setdefault(mats.tobytes(), len(index))
        if idx == len(transforms):
            transforms.append(b64encode(mats.tobytes()).decode("ascii"))
        by_node[str(node)] = dict(name=name, matrices=idx)
    pupils = {g["eyes"][k]["part"]: glb.matrices[i][:3,3].tolist() for k, i in rig[1].items()}
    face = camera(plan, cfg, glb.report(cfg))[1] or (center, distance * 4)
    from tools.geometry.expressions import MOUTH,bind
    pack = bind(glb,plan)
    labels = pack["order"] if pack else MOUTH
    groups = {name:keys for name,keys in expressions(glb,plan).items() if name in labels}
    return dict(asset=glb.sha, name=plan["name"], config=g, pupils=pupils, nodes=by_node,
                side_cameras=_side_cameras(glb,g,pack,pupils,distance),
                facial=pack, poses=groups, matrices=transforms, base=states.get("base", states["worn"]),
                worn=states["worn"], face=face, center=center, distance=distance,
                camera_m=(cfg.get("perspective") or {}).get("distance_m") or distance * 9)


def generate(glb, plan, cfg, destination, *, mapping=None):
    data = settings(glb, plan, cfg)
    data["mouth"] = None
    if mapping and plan.get("form",{}).get("closures"):
        from tools.review.face_detail import framing
        with np.load(mapping, allow_pickle=False) as original:
            data["mouth"] = framing(glb, plan["form"]["closures"], original)
    raw = glb.path.read_bytes()
    need(sha(glb.path) == glb.sha, "시선 화면 생성 중 GLB 변경")
    content = (HERE/"viewer.html").read_text("utf8")
    code = "\n".join((HERE/f).read_text("utf8") for f in ("angles.js","viewer.js"))
    content = content.replace("%%SCRIPT%%", '"use strict";\n'+code)
    content = content.replace("%%CONFIG%%", b64encode(json.dumps(data, allow_nan=False).encode()).decode())
    content = content.replace("%%ASSET%%", b64encode(raw).decode()).replace("%%NAME%%", escape(plan["name"]))
    write(destination, content)
