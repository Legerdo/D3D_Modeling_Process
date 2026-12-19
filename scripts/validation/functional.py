"""각 작업에서 필요한 검사만 실행하고 동일한 증거로 재판정한다."""
from ..base import need,safe,read
from ..model_pipeline import rig_review
from ..environment import blender


def profiles(job,plan):
    joint=safe(job,"joints.json",file=True) if plan["rig"] else None
    cloth=safe(job,"clothing.json",file=True) if plan["wardrobe"] else None
    return joint,cloth


def run(job,plan,d):
    joint,cloth=profiles(job,plan)
    if joint or cloth:
        rig_review.run(blender(),d/"candidate.blend",d/"exchange/asset.glb",joint,cloth,d/"checks")


def results(job,plan,d):
    joint,cloth=profiles(job,plan)
    out={}
    if joint or cloth:
        report=read(d,"checks/result.json")
        report.pop("created")
        actual=rig_review.assess(d/"candidate.blend",d/"exchange/asset.glb",joint,cloth,d/"checks")
        need(report==actual,"관절·의상 재검사 결과 불일치")
        for mode in ("native","glb"):
            for name,info in actual[mode].items():
                out[mode+"_"+name]=info["passed"]
    return out
