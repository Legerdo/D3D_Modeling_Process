"""실제 Blender 시험. 원래 통과한 기하 검증 작업은 읽기 전용으로 다룬다."""
import sys,subprocess,json
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.base import read,write,safe,need,next_folder,job,sha
from scripts.environment import blender
from scripts.model_pipeline.rig_review import run


def test(source):
    delivery=read(source,"delivery.json")
    blend=safe(source,next(k for k in delivery["files"] if k.endswith(".blend")),file=True)
    old=sha(blend)
    out=next_folder(safe(ROOT,"projects/_checks/faults"),"trial-")
    assets=out/"assets"
    assets.mkdir()
    with (out/"mutations.log").open("xb") as log:
        subprocess.run([blender(),"-b","--factory-startup","--disable-autoexec",str(blend),
                "--python-exit-code","1","-P",str(ROOT/"tests/fault_scene.py"),"--",str(assets)],
                cwd=out,check=True,stdout=log,stderr=subprocess.STDOUT)
    need(sha(blend)==old,"입력 파일 변경")
    p=read(source,"joints.json")
    part=p["joints"]["tilting"]
    part.update(mode="skin",bands=["lower"])
    part["axes"][0].update(limit=[-20,120],sample=[-16,0,60,120],images=[0,120])
    p["monitor"]={"limit":dict(type="twist",bone="tilting",axis=[0.,1.,0.],limit=[-20.,100.])}
    write(out/"joints.json",p)
    cloth=safe(source,"clothing.json",file=True)
    r=run(blender(),assets/"trial.blend",assets/"trial.glb",out/"joints.json",cloth,out/"evidence")
    need(not r["passed"],"의도한 결함이 통과했습니다.")
    values={}
    for mode in ("native","glb"):
        q=read(out,"evidence/"+mode+".json")
        axis=next(j for j in q["axes"] if j["bone"]=="tilting")
        last=axis["samples"][-1]
        need("limit" in last["flags"],"분절 각도 초과 누락")
        need(("volume" in last["flags"])==(mode=="glb"),"수축과 부피 보존을 잘못 구별했습니다.")
        c=r[mode]["clothing"]
        need(not c["passed"] and c["min_coverage"]<.1 and c["open_rays"]>0,"가려진 절개를 검출하지 못했습니다.")
        values[mode]={"area":last["bands"]["lower"]["area_min"],"volume":last["bands"]["lower"]["volume_ratio"],
                      "angle":last["observed"],"flags":last["flags"],"cover":c["min_coverage"],"open":c["open_rays"]}
    write(out/"detected.json",values)
    print(out.relative_to(ROOT),json.dumps(values))
    return values


if __name__=="__main__":test(job(sys.argv[1]))
