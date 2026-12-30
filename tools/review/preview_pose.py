"""승인된 BLEND를 읽기만 하고 공용 리그의 상대 회전과 루트 이동을 열람판으로 보낸다."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.geometry.locomotion import Stride
from tools.geometry import strides, dynamic_pose, yoga


def sample(rig, objects, ground):
    ctx = SimpleNamespace(rig=rig, objects=objects)
    solver = Stride(ctx, {"greeting":"Hello", "arm_clear":.7}, ground)
    # 눈과 목에 별도 제약값이 필요한 심화 검사 대신 전신 자세 구간만 시연한다.
    solver.gaze = {"eyes":{}}
    solver.facial_frames = []
    start = sum(p.duration for p in yoga.PROGRAM[:next(i for i,p in enumerate(yoga.PROGRAM) if p.key=="palms")])
    clips = {}
    for name, last in [*strides.LENGTHS.items(), ("Hello",dynamic_pose.LAST)]:
        frames = []
        for i in range(start+1 if name=="Yoga" else 0, last+1):
            delta, rotations, _ = solver.sample(name,i)
            frames.append((delta,rotations))
        names = sorted(set.union(*(set(row) for _,row in frames)))
        clips[name] = dict(label=strides.LABELS.get(name,"도약 인사"), bones=names,
                           frames=[[*(round(t,6) for t in loc),
                                    *(round(q[k],6) for n in names
                                      for q in [row.get(n,(1.,0.,0.,0.))] for k in (1,2,3,0))]
                                   for loc,row in frames])
    return clips


if __name__=="__main__":
    target, cfg = sys.argv[sys.argv.index("--")+1:]
    rig, = [o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
    objects = {o.get("d3d_part",o.name):o for o in bpy.context.scene.objects if o.type=="MESH"}
    Path(target).write_text(json.dumps(sample(rig,objects,json.loads(Path(cfg).read_text("utf8"))["grounding"]),
                                        ensure_ascii=False,allow_nan=False,separators=(",",":")),encoding="utf8")
