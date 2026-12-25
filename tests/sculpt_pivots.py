"""동봉 기준망의 스킨 원점을 독립 Blender의 편집본과 대조한다. 열기만 하고 저장하지 않는다."""

from pathlib import Path
import json
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment
from scripts.base import ROOT, need, safe, sha
environment.use_library()
from scripts.appearance.glb import GLB
from scripts.bases.library import catalog
from scripts.form.movement import pivots


EXTRACT = """import bpy, json
rig, = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
print("D3D_PIVOTS=" + json.dumps({b.name:list(rig.matrix_world @ b.head_local) for b in rig.data.bones}))
"""


def verify(base):
    native = safe(base, "base.blend", file=True)
    asset = safe(base, "base.glb", file=True)
    before = sha(native), sha(asset)
    result = subprocess.run(
        [environment.blender(), "-b", "--factory-startup", "--disable-autoexec", "-t", "4", str(native),
         "--python-exit-code", "3", "--python-expr", EXTRACT],
        capture_output=True, encoding="utf8", errors="replace", timeout=120,
    )
    need(result.returncode == 0, "편집본 대조 실패 " + result.stderr[-600:])
    markers = [s for s in result.stdout.splitlines() if s.startswith("D3D_PIVOTS=")]
    need(len(markers) == 1, "관절 원점 추출 실패")
    origins = json.loads(markers[0].split("=", 1)[1])
    glb = GLB(asset)
    names = {glb.nodes[i]["name"] for skin in glb.doc["skins"] for i in skin["joints"]}
    need(origins and names == set(origins), "GLB와 편집본 스킨 관절 목록이 다릅니다.")
    # 이 대응 허용치는 동봉된 파일쌍을 재확인하는 시험 조건일 뿐 다른 리그에 전파하지 않는다.
    rules = [dict(id=name, bone=name, origin_m=xyz, max_mm=.01) for name, xyz in origins.items()]
    records = pivots(glb, rules)
    need(all(r["passed"] for r in records), "동봉 스킨 관절 기준점 불일치")
    wrong = dict(rules[0], origin_m=list(rules[0]["origin_m"]))
    wrong["origin_m"][0] += .002
    need(not pivots(glb, [wrong])[0]["passed"], "잘못된 기준점 2mm를 검출하지 못했습니다.")
    need(before == (sha(native), sha(asset)), "원본 변경 감지")
    return dict(count=len(records), max_mm=max(r["error_mm"] for r in records))


if __name__ == "__main__":
    print(json.dumps({r["id"]: verify(safe(ROOT, "bases/" + r["id"])) for r in catalog()}, indent=2))
