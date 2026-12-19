"""막힌 합성 시편의 form 사본만 검사한다. 보류한 모델을 조립·승인하지 않는다."""
from pathlib import Path
import shutil
import subprocess
import sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.base import job, need, next_folder, read, safe, sha
from scripts.environment import blender
from scripts.validation import fit


def check(folder):
    plan=read(folder,"plan.json")
    need(plan["scope"]=="한 장의 정면도. 고리 외벽과 가려진 축 결합부 확인" and
         plan["quality"]["fits"][0]["shell"]==["collar","cap"],"막힌 시험용 고리만 지정하세요.")
    src=safe(folder,"validation/stages/form/r0001/candidate.blend",file=True)
    signature=sha(src)
    d=next_folder(safe(folder,"validation/probes"),"blocked-")
    copy=d/"candidate.blend"
    shutil.copyfile(src,copy)
    (d/"exchange").mkdir()
    command="import bpy; bpy.ops.export_scene.gltf(filepath='exchange/asset.glb',export_format='GLB',export_extras=True,export_cameras=False,export_lights=False)"
    with (d/"export.log").open("xb") as log:
        subprocess.run([blender(),"-b","--factory-startup","--disable-autoexec",str(copy),
                        "--python-exit-code","1","--python-expr",command],
                       cwd=d,stdout=log,stderr=subprocess.STDOUT,check=True)
    fit.run(folder,d)
    results=fit.results(folder,plan,d)
    need(sha(src)==signature,"원본 변경")
    for mode in ("native","glb"):
        row=read(d,"checks/"+mode+"_fit.json")["items"]["guide"][0]
        need(not results[mode+"_fit_guide"] and not any(row["intersections"].values())
             and row["path"]==dict(blocked_segments=[0],missing_directions=[]),
             mode+" 표면 교차 없이 막힌 부분을 확인하지 못했습니다.")
    print("양 형식 모두 교차 0, 통로 막힘 검출",d.relative_to(folder))


if __name__=="__main__":
    check(job(sys.argv[1]))
