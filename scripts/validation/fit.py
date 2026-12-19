"""장착물 검사에 필요한 모든 부품쌍과 회전 표본을 형식별로 대조한다."""
from ..base import need, read, safe, sha
from ..environment import call_blender
from ..quality import fit_samples


def run(job,d):
    safe(d,"checks").mkdir(exist_ok=True)
    call_blender("fit_native",job,d,blend=d/"candidate.blend")
    call_blender("fit_glb",job,d)


def results(job,plan,d):
    profile=read(job,"joints.json") if plan["rig"] else {}
    fits=plan["quality"]["fits"]
    output={}
    for mode,file in (("native","candidate.blend"),("glb","exchange/asset.glb")):
        data=read(d,"checks/"+mode+"_fit.json")
        need(data["mode"]==mode and data["asset"]==sha(safe(d,file,file=True)),mode+" 결합 검사 원본 불일치")
        need(set(data["items"])=={r["id"] for r in fits},mode+" 결합 검사 범위 불일치")
        for item in fits:
            key=item["id"]
            rows=data["items"][key]
            need([r["pose"] for r in rows]==list(fit_samples(item,profile)),key+" 결합 자세 누락")
            expected={a+"/"+b for a in item["inside"] for b in item["shell"]}
            passed=True
            for r in rows:
                hits=r["intersections"]
                need(set(hits)==expected and all(type(v) is int and v>=0 for v in hits.values()),
                     key+" 결합쌍 또는 교차 수 오류")
                passed &= all(v==0 for v in hits.values())
            if item.get("path_m"):
                path=rows[0]["path"]
                passed &= path["blocked_segments"]==[] and path["missing_directions"]==[]
            output[mode+"_fit_"+key]=passed
    return output
