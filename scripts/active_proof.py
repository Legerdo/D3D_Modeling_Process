"""봉인할 가동본에서 일반 소체와 이식형의 같은 7종 저장 동작을 확인한다."""
import math

import numpy as np

from .base import need, read, sha
from .handoff import FPS, OPTICS, durations

# 렌더용 카메라, 소품, 입이나 홍채만 움직이는 클립은 전신 동작이 아니다.
LIMBS = {stem+"_"+side for side in ("l","r") for stem in
         ("upperarm","lowerarm","thigh","calf","foot")}


def changes(values, rotation):
    v = np.asarray(values, dtype=float)
    need(v.ndim == 2 and len(v) and np.isfinite(v).all(), "동작의 수치 또는 표본 형태가 잘못됐습니다.")
    if rotation:
        lengths = np.linalg.norm(v, axis=1)
        need(v.shape[1] == 4 and (lengths > 1.e-8).all(), "잘못된 회전 키입니다.")
        v = v / lengths[:, None]
        # q와 -q는 같은 회전이다. 부호만 뒤집힌 정지 클립을 배제한다.
        v = np.where((v @ v[0])[:, None] < 0, -v, v)
    return bool(np.max(np.linalg.norm(v-v[0], axis=1)) > 1.e-5)


def native(scene, rig, hello):
    """블렌더가 실제 리그에 연결한 슬롯만 본다. 사용하지 않는 액션은 근거가 아니다."""
    need(rig is not None and rig.animation_data, "리그에 저장 동작이 없습니다.")
    need(abs(scene.render.fps / scene.render.fps_base - FPS) < 1.e-6, "편집본은 24 fps로 저장하세요.")
    ad = rig.animation_data
    attached = [(s.action, s.action_slot) for track in ad.nla_tracks for s in track.strips if s.action]
    if ad.action:
        attached.append((ad.action, ad.action_slot))
    out = {}
    for name, count in durations(hello).items():
        slots = [(a, s) for a, s in attached if a.name == name]
        need(len(slots) == 1 and slots[0][1] and slots[0][1].target_id_type == "OBJECT",
             f"편집본의 {name} 리그 슬롯이 없거나 중복됩니다.")
        action, slot = slots[0]
        lo, hi = action.frame_range
        need(abs(hi-lo-(count-1)) < 1.e-5, f"편집본 {name} 길이가 다릅니다.")
        paths = {}
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(slot)
                if not bag:
                    continue
                for fc in bag.fcurves:
                    if not fc.mute:
                        paths.setdefault(fc.data_path, {})[fc.array_index] = fc
        moving = set()
        for label in sorted(LIMBS):
            bone = rig.pose.bones.get(label)
            if bone is None:
                continue
            for prop, width in (("location",3), ("rotation_quaternion",4), ("rotation_euler",3)):
                curves = paths.get(bone.path_from_id(prop))
                if not curves:
                    continue
                if prop.startswith("rotation") and ((prop == "rotation_quaternion") !=
                                                     (bone.rotation_mode == "QUATERNION")):
                    continue
                samples = np.zeros((count, width))
                if width == 4:
                    samples[:,0] = 1.
                for index, fc in curves.items():
                    need(0 <= index < width, "관절 채널 번호 오류")
                    samples[:,index] = [fc.evaluate(lo+i) for i in range(count)]
                if changes(samples, width == 4):
                    moving.add(label)
        need(moving, f"편집본 {name}의 팔·다리 본이 움직이지 않습니다.")
        out[name] = dict(frames=count, moving=sorted(moving))
    return out


def exchange(g, hello):
    """시간이 있는 채널과 실제 스킨 관절의 변화를 독립적으로 읽는다."""
    clips = g.doc.get("animations", [])
    names = [a.get("name") for a in clips]
    need(all(isinstance(x, str) and x for x in names) and len(names)==len(set(names)),
         "교환본 저장 동작의 이름이 비었거나 중복됐습니다.")
    joints = {i for skin in g.doc.get("skins", []) for i in skin["joints"]}
    out = {}
    for name, count in durations(hello).items():
        need(name in names, f"GLB 저장 동작 누락 · {name}")
        clip = clips[names.index(name)]
        moving, seen = set(), set()
        lo, hi = math.inf, -math.inf
        for row in clip["channels"]:
            target = row["target"]
            index, path = target["node"], target["path"]
            need((index, path) not in seen, "동일한 동작 채널이 중복됐습니다.")
            seen.add((index,path))
            sample = clip["samplers"][row["sampler"]]
            time = g.array(sample["input"]).ravel()
            need(len(time) and np.isfinite(time).all() and time[0]>=0 and (np.diff(time)>0).all(),
                 name+" 동작 시간 오류")
            lo, hi = min(lo, float(time[0])), max(hi, float(time[-1]))
            label = g.nodes[index].get("name")
            if index not in joints or label not in LIMBS or path not in ("rotation","translation"):
                continue
            cubic = sample.get("interpolation") == "CUBICSPLINE"
            data = g.array(sample["output"])
            if cubic:
                data = data[1::3]
            need(len(data)==len(time), name+" 동작 시간과 값 개수 불일치")
            if changes(data, path == "rotation"):
                moving.add(label)
        need(abs((hi-lo)*FPS-(count-1)) < .003, f"GLB {name} 기간 오류 · {count}프레임 필요")
        need(moving, f"GLB {name}의 팔·다리 본이 움직이지 않습니다.")
        out[name] = dict(frames=count, moving=sorted(moving))
    return out


def compare(native_clips, glb_clips, hello):
    expected = durations(hello)
    for name, count in expected.items():
        a = native_clips.get(name, {})
        b = glb_clips.get(name, {})
        need(a.get("frames") == b.get("frames") == count and
             set(a.get("moving", [])) & set(b.get("moving", [])) & LIMBS,
             name+" 편집본·교환본의 관절 동작이 일치하지 않습니다.")
    return expected


def pair(folder, g, native_file, proof):
    hello = read(folder, OPTICS)["clip"]
    need(proof["native"] == sha(native_file), "가동을 확인한 편집본이 다릅니다.")
    glb_clips = exchange(g, hello)
    schedule = compare(proof["actions"], glb_clips, hello)
    return dict(asset=g.sha, native=proof["native"], fps=FPS, actions=glb_clips, schedule=schedule)
