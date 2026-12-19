"""회전 전에는 떨어져 있지만 극점에서 겹치는 시험. 기하 시편의 인계 파일은 읽기만 한다."""
from pathlib import Path
import shutil
import sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.base import MODELS,job,need,next_folder,read,safe,write
from scripts.validation import fit


def check(source):
    plan=read(source,"plan.json")
    need(plan["scope"]=="기하 시험용 조립체로 다섯 단계와 가동을 확인한다.","기하 시편 작업을 지정하세요.")
    # 정상 동작과 분리한 고의적인 과회전에서 레일이 고정 기둥을 통과한다.
    trial=next_folder(MODELS,"test-motion-")
    fit_spec=dict(id="cross",inside=["column"],shell=["railA"],bones=["tilting"],
                  why="기둥과 레일이 중립에서 떨어져 있고 과회전 시 겹친다.",path_note="선회 시험")
    plan["quality"]["fits"]=[fit_spec]
    write(trial/"plan.json",plan)
    profile=read(source,"joints.json")
    profile["joints"]["tilting"]["axes"]=[dict(id="overturn",vector=[0,1,0],
                                               limit=[-160,0],sample=[0,-16,-160])]
    write(trial/"joints.json",profile)
    d=trial/"trial"
    (d/"exchange").mkdir(parents=True)
    for file,name in (("candidate.blend",".blend"),("exchange/asset.glb",".glb")):
        shutil.copyfile(safe(source,plan["name"]+name,file=True),d/file)
    fit.run(trial,d)
    results=fit.results(trial,plan,d)
    for mode in ("native","glb"):
        rows=read(d,"checks/"+mode+"_fit.json")["items"]["cross"]
        hits=[r["intersections"]["column/railA"] for r in rows]
        need(not results[mode+"_fit_cross"] and hits[:2]==[0,0] and hits[2]>0,
             mode+" 극점 간섭 검출 실패 "+str(hits))
        print(mode,hits)


if __name__=="__main__":
    check(job(sys.argv[1]))
