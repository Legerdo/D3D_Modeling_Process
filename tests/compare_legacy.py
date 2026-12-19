"""원본 루트를 명시했을 때만 구형 자료의 계산 결과를 비교한다. 원본 스크립트는 실행하지 않는다."""
import json
from pathlib import Path
import sys
import argparse
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.environment import use_library
from scripts.base import sha, load, need
use_library()
from scripts.model_pipeline.check_dual import check
from scripts.model_pipeline.check_views import evaluate

def compare(origin):
    same={}
    for path in sorted((ROOT/"standards").glob("*.md")):
        same[path.relative_to(ROOT).as_posix()]=sha(origin/path.name)==sha(path)
    for n in ("check_dual","check_views","review_form"):
        path=Path("scripts/model_pipeline")/(n+".py")
        same[path.as_posix()]=sha(origin/path)==sha(ROOT/path)
    same["templates/views.legacy.json"]=sha(origin/"docs/model_pipeline/views.template.json")==sha(ROOT/"templates/views.legacy.json")
    need(len(same)==8 and all(same.values()),"원본 문서 또는 호환 검사기와 다릅니다.")
    shared={}
    for n in ("rig_review","joint_probe","joint_math","clothing_probe","bake_volume"):
        path=Path("scripts/model_pipeline")/(n+".py")
        shared[path.as_posix()]=sha(origin/path)==sha(ROOT/path)
    need(all(shared.values()),"관절·의상 검사 도구가 다릅니다.")
    runs=[]
    for d in sorted((origin/"models").iterdir()):
        views=d/"views.json"
        old=d/"validation/after/scores.json"
        if not (views.is_file() and old.is_file()):
            continue
        actual=evaluate(d,load(views))
        prior=load(old)
        need(set(prior)==set(actual["results"]),"구도 누락")
        distance=max(abs(v[k]-prior[key][k]) for key,v in actual["results"].items() for k in ("iou","dice"))
        need(distance<1.e-12,"기존 점수와 다릅니다.")
        row={"case":len(runs)+1,"views":len(prior),"max_score_delta":distance,"passed":actual["passed"]}
        summary=d/"validation/pipeline.json"
        if summary.exists():
            need(actual==load(summary),"외곽 보고서 불일치")
            row["same_view_report"]=True
        audit=d/"validation/dual_review.json"
        if audit.exists():
            data=check(d)
            need(data==load(audit),"검토 기록과 불일치")
            row.update(same_dual_report=True,stages=len(data["stages"]),landmarks=len(data["stages"]["assembly"]["landmarks"]))
        runs.append(row)
    need(runs,"비교할 기존 자료가 없습니다.")
    return {"file_identity":same,"shared_checks":shared,"runs":runs}

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("original_root",type=Path)
    print(json.dumps(compare(cli.parse_args().original_root.resolve(strict=True)),ensure_ascii=False,indent=2))
