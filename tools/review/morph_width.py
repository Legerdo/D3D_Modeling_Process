"""비공개 조립 시료의 기존 WebGL 열기 단계에서 모프 배열 길이를 대조한다."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from scripts.appearance import runtime
from scripts.base import ROOT,need,sha


def compare(parts,observed):
    """한 메시를 여러 번 그렸다면 모두 확인한다. 관측하지 못한 부품은 합격으로 처리하지 않는다."""
    required={items[0].node:(key,len(items[0].targets))for key,items in parts.items() if items[0].targets}
    seen=set()
    mismatches=set()
    for node,sent,used in observed:
        need(node in required,"그린 노드와 모프 보유 부품의 대응을 확인하세요.")
        name,actual=required[node]
        seen.add(node)
        if not (actual==sent==used):
            mismatches.add((name,actual,sent,used))
    missing=[required[n][0]for n in sorted(required.keys()-seen)]
    return dict(passed=not (missing or mismatches),parts=len(required),seen=len(seen),missing=missing,
                errors=[dict(part=n,asset=a,sent=s,program=p)for n,a,s,p in sorted(mismatches)])


def measured_driver():
    """고정된 촬영 원본은 그대로 두고 이 진단 전용의 임시 실행본에 관측 코드만 합친다."""
    source=(runtime.SOURCE/"driver.mjs").read_text(encoding="utf8")
    diagnostic=Path(__file__).with_name("morph_width.js").read_text(encoding="utf8")
    before="const sc=state.gltf.scenes[state.sceneIndex];"
    result="const replay={};"
    need(source.count(before)==source.count(result)==1,"WebGL 검사기의 인터페이스 변경 확인")
    return source.replace(before,diagnostic+"\n"+before).replace(result,"const replay={widths:watch.widths.splice(0)};")


def check(asset):
    """이미 연 파생 GLB의 실제 PBR 그리기 한 장을 확인한다. 검사 사진을 프로젝트에 남기지 않는다."""
    backend=os.environ.get("D3D_RENDER_BACKEND","default")
    need(backend in ("default","d3d11","swiftshader","vulkan"),"지원하지 않는 렌더러 백엔드")
    engine,reg=runtime.selected()
    node=shutil.which("node")
    need(node and sha(asset.path)==asset.sha,"WebGL 검사 대상 또는 런타임 변경")
    with tempfile.TemporaryDirectory(prefix="morph-",dir=ROOT/"runtime/transient")as temp:
        driver=Path(temp)/"observe.mjs"
        driver.write_text(measured_driver(),encoding="utf8",newline="\n")
        shot=dict(id="rig",category="motion",state="worn",yaw=0.,elevation=0.,span_m=2.5,
                  center=[0.,.75,0.],channel="pbr",nodes=sorted(p[0].node for p in asset.parts.values()),
                  distance_m=None,vfov=35.,ibl_rotation=90.,animation=0,seconds=0.)
        args=dict(action="capture",asset=str(asset.path),hash=asset.sha,size=128,verify_accessors=[],
                  browser=runtime.browser(),backend=backend,engine=str(engine),dest=temp,shots=[shot])
        p=subprocess.run([node,str(driver)],input=json.dumps(args).encode(),capture_output=True,timeout=300,
                         env=runtime.clean_env(),cwd=ROOT)
        need(p.returncode==0,"가동 GLB 실측 실패 "+p.stderr.decode("utf8","replace")[-1400:])
        table=json.loads(p.stdout)
        need(not table.get("errors") and not table["validation"]["issues"]["numErrors"],
             "브라우저에서 가동 파일의 검증을 마치지 못했습니다.")
        result=compare(asset.parts,table["frames"][0]["widths"])
        result.update(asset=asset.sha,viewer=reg["tree"],observer=sha(driver))
        return result



def require(asset):
    """실제 목표 수와 전송·실행 길이가 맞는 경우만 승인 자료 작성으로 넘어간다."""
    report=check(asset)
    need(report["passed"],"GLB 모프와 실제 그리기 프로그램의 배열 길이 확인 "+str(report["errors"])+
         " 미관측 "+str(report["missing"]))
    return report
