"""손가락 화면의 구성과 실제 교환본에서 재생한 양손의 검증."""
import base64
import gzip
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.base import ROOT,need,sha
from scripts import environment
environment.use_library()
from tools.review.standard_motion import build
from scripts.appearance import runtime


def check_room(room):
    path=Path(room).resolve(strict=True)
    engine,_=runtime.selected()
    result=subprocess.run([shutil.which("node"),str(ROOT/"tests/hand_preview_smoke.cjs"),
                           str(engine),runtime.browser(),str(path)],
                          check=True,timeout=180,capture_output=True,env=runtime.clean_env())
    report=json.loads(result.stdout)
    need(report["poses"],"손가락 표본 없음")
    home=path.parents[2]
    asset=home/(home.name+".glb")
    if asset.exists():
        need(sha(asset)==report["asset"],"모델 폴더와 손가락 화면의 교환본이 다릅니다.")
    for key,row in report["poses"].items():
        need(row["samples"]==25 and not row["unresolved"],key+" 누락 또는 미해결 교차")
        need(row["return_error"]<1.e-6 and row["gpu_error_m"]<1.e-6,key+" 복귀·버퍼 오차")
        if key.endswith("_Pinch"):
            need(.1<=row["gap_mm"]<=1.,key+" 집기 간격")
        if "prop" in row:
            need(not row["object_crossings"],key+" 피부와 물체 관통")
            required={"Guard":["index"],"Card":["index","thumb"],"Pen":["index","thumb"],
                      "Ball":["index","middle","thumb"]}.get(row["prop"],["index","middle","ring","pinky","thumb"])
            need(all(row["nearest_mm"][k]<=2. for k in required),key+" 목표 부위가 물체에 도달하지 않았습니다.")
    return report


def check_model(name):
    from scripts.base import MODELS,job,safe,read
    from scripts.motion_preview import hand_data
    from tools.review.standard_motion import describe
    folder=job(name)
    plan=read(folder,"plan.json")
    need(plan["name"]==name,"현재 인계한 모델 폴더 이름을 지정하세요.")
    asset=safe(MODELS,Path(name)/(name+".glb"),file=True)
    info=describe(asset,plan,read(folder,"appearance.json"))
    need(info and info["supports_hands"] and info["native"],"전용 동작판과 손가락을 갖춘 리그가 필요합니다.")
    need(info["asset"]==read(folder,"delivery.json")["files"][asset.name],"원래 인계한 GLB를 확인하세요.")
    temp=safe(ROOT,"runtime/transient")
    temp.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=temp,prefix="hands-") as path:
        room=Path(path)/"Showroom.html"
        hands,held=hand_data(asset,info,path)
        build(room,asset,info,None,hands)
        result=check_room(room)
        need(result["asset"]==info["asset"]==sha(asset),"검사 중 모델의 GLB 변경")
        need(result["held"]==held,"손가락 보류 정보가 화면과 다릅니다.")
        return result


class FingerFitTest(unittest.TestCase):
    def test_fingertip_planes_and_center(self):
        import numpy as np
        from tools.geometry.finger_fit import separation
        a=np.array([[0.,0.,0.],[0.,1.,0.],[-.3,.5,1.]])
        d,n,c=separation(a,a+[1.3,0.,0.])
        # x + 0.3 z = 0 위의 삼각면을 x축으로 1.3 mm 옮긴 평행면이다.
        self.assertAlmostEqual(d,1.3/np.sqrt(1.+.3**2),places=5)
        self.assertAlmostEqual(float(c@n),float((a@n).max())+d/2)

    def test_palm_and_ball_share_one_size(self):
        import numpy as np
        from tools.geometry.finger_fit import palm_support
        p=np.array([[-20.,-12.,0.],[0.,15.,0.],[50.,0.,3.]])
        c=palm_support(p,np.array(["hand","index","thumb"]),60.,120.)
        self.assertIsNotNone(c)
        gap=np.linalg.norm(c-p,axis=1)-120.
        self.assertGreater(float(gap.min()),0.)
        self.assertLess(float(gap[0]),2.)
        self.assertIsNone(palm_support(p,np.array(["index"]*3),60.,120.))

    def test_ring_axis_is_symmetric(self):
        import numpy as np
        from tools.geometry.finger_fit import ring_frame
        for side in (-1,1):
            index=np.array([[0.,0.,0.],[0.,20.,0.],[0.,32.,0.]])
            tip=index[-1]
            c,r=ring_frame(index,index+[side*18.,0.,0.],tip,14.5)
            self.assertLess(np.linalg.norm(tip-c),14.5)
            self.assertLess(side*c[0],0.)
            self.assertAlmostEqual(np.linalg.det(r),1.)


class PreviewTest(unittest.TestCase):
    def page(self, hands):
        root=ROOT/"runtime/transient"
        root.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=root) as scratch:
            folder=Path(scratch)
            source=folder/"original.glb"
            source.write_bytes(b"test UI packaging only")
            digest=sha(source)
            info=dict(name="Hand",face=[0,0,1.6],asset=digest)
            bank=folder/"data.json"
            bank.write_bytes(hands)
            page=folder/"room.html"
            build(page,source,info,None,bank if hands else None)
            self.assertEqual(sha(source),digest)
            text=page.read_text("utf8")
            data=re.search('id="hands">([^<]*)</script>',text)[1]
            return text,gzip.decompress(base64.b64decode(data)) if data else b""

    def test_embeds_hand_data_without_external_file(self):
        data=b'{"test":"</script>"}'
        html,actual=self.page(data)
        self.assertEqual(actual,data)
        self.assertNotIn(data.decode(),html)
        self.assertIn('if(hand.active)applyHand(nodes)',html)
        self.assertIn('if(!showPiece(p,view))continue;',html)
        self.assertIn('else pose();\n    syncSkin();',html)

    def test_old_body_only_still_available(self):
        html,data=self.page(b"")
        self.assertEqual(data,b"")
        self.assertIn('<nav id="tabs" hidden>',html)
        self.assertIn('function prepareClip(name)',html)

    def test_generated_javascript(self):
        if not shutil.which("node"):self.skipTest("Node 없음")
        html,_=self.page(b"{}")
        script=html.split("<script>")[-1].split("</script>")[0]
        subprocess.run(["node","--check"],input=script.encode(),check=True)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--room":
        print(json.dumps(check_room(sys.argv[2]),ensure_ascii=False,indent=2))
    elif len(sys.argv)==3 and sys.argv[1]=="--model":
        print(json.dumps(check_model(sys.argv[2]),ensure_ascii=False,indent=2))
    else:
        unittest.main()
