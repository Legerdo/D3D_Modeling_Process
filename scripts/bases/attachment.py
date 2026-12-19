"""카메라나 작업 소스 실행 없이 촬영된 소체의 위상을 다시 읽는다."""
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.base import job, safe, read, write, need, sha
from scripts.bases.library import SELECTED
from scripts.bases.fit import check


def inspect(folder, directory):
    selected = read(folder, SELECTED)
    path = safe(directory, "candidate.blend", file=True)
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    part = selected["part"]
    body = bpy.context.scene.objects.get(part)
    need(body is not None and body.type == "MESH", "선정한 소체의 본체 누락")
    rigs = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    required = read(folder, "reference_manifest.json")["rig"]
    need(len(rigs) == int(required), "소체의 리그 계획 불일치")
    check(body, selected, rigs[0] if rigs else None)
    write(directory / "attachment.json",
          {"candidate": sha(path), "id": selected["model"]["id"], "part": part,
           "topology": selected["model"]["topology"], "height_m": float(body.dimensions.z)})


if __name__ == "__main__":
    name, rel = sys.argv[sys.argv.index("--") + 1:]
    folder = job(name)
    inspect(folder, safe(folder, rel))
